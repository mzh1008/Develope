# -*- coding: utf-8 -*-
r"""
index_sync.py — 索引库内部一致性同步（dialect_index.db）

背景：dialect_index.db 里同时存放两类数据
  · 写入侧源表：entry（字目·音韵地位）/ dialect_ipa（记音）/ audio_record（录音）
    / phrase_raw / sentence_raw / passage_raw
  · 派生只读索引：entry_index（编号 + 字 + 拼音 + IPA + 音韵地位内联）

凡是应用写入侧（采集/审核/导入/编辑/删除）改动源表后，调用本模块把对应范围的
entry_index 重新派生一遍，保证索引与源表一致。

用法：
    from index_sync import resync_region, resync_all, resync_corpus
    resync_region("422827")      # 只刷某点位（最常用，快）
    resync_corpus("CI")          # 只刷词/句/长篇
    resync_all()                 # 全量刷新（慢，约 1 分钟）

注意：WI 编号按「点位内 (字, sheng, yun, diao) 排序」重新发放——用户已明确
「映射编码可以随机自由编」，故点位内流水号允许变动；变动的点位其 audio_record
映射会在同一次调用内一并重算，保持自洽。
"""
import sqlite3
import os
from datetime import datetime, timezone

from build_index_db import compose_ipa, strip_tone, POS_FIELDS

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "dialect_index.db")
RANDOM_SEED = 20261014


def _connect():
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _region_rows(con, region_name, region_code, entries_by_word=None, short=None, dialect=None):
    """按 build_index_db 的同一规则派生某点位全部 ZI 行。"""
    if entries_by_word is None:
        entries_by_word = {}
        for e in con.execute("select * from entry"):
            entries_by_word.setdefault(e["word"], []).append(e)
    if short is None:
        row = con.execute("select short_name, dialect from region where code=?",
                          (region_code,)).fetchone()
        short, dialect = (row["short_name"], row["dialect"]) if row else ("", "")
    ipa_rows = con.execute(
        "select * from dialect_ipa where region=? and is_primary=1 "
        "order by word, sheng, yun, diao", (region_name,)).fetchall()
    out = []
    for i, r in enumerate(ipa_rows, start=1):
        code = "ZI-%s-%06d" % (region_code, i)
        ents = entries_by_word.get(r["word"], [])
        target, status = None, "无中古音数据"
        if len(ents) == 1:
            target = ents[0]
            status = "已映射" if (target["mid_niu"] or "") else "无中古音数据"
        elif len(ents) > 1:
            with_pos = [e for e in ents if (e["mid_niu"] or "")]
            if len(with_pos) == 1:
                target = with_pos[0]
                status = "已映射"
            else:
                status = "多音字待对齐"
        pinyin = (target["pinyin"] or "") if target is not None else ""
        pos = {f: (target[f] if target is not None else "") for f in POS_FIELDS}
        out.append((
            code, "ZI", r["word"], pinyin, strip_tone(pinyin),
            (target["shengmu"] or "") if target is not None else "",
            (target["yunmu"] or "") if target is not None else "",
            (target["shengdiao"] or "") if target is not None else "",
            compose_ipa(r["sheng"], r["yun"], r["diao"]),
            r["sheng"], r["yun"], r["diao"],
            region_code, region_name, short, dialect,
            *[pos[f] for f in POS_FIELDS],
            status, None, 0,
            target["id"] if target is not None else None,
            r["seq"], r["rec_id"], r["sheng_raw"],
            "dialect_ipa", datetime.now(timezone.utc).isoformat()))
    return out


def _apply_audio_for_region(con, region_code, rng):
    """重算某点位音频映射：audio_record.entry_code / map_method + entry_index.audio_file/count。"""
    import random
    zi = {}
    ipa2code = {}
    for r in con.execute("select code, word, ipa from entry_index "
                         "where category='ZI' and region_code=?", (region_code,)):
        zi.setdefault(r["word"], []).append(r["code"])
        ipa2code[(r["word"], r["ipa"] or "")] = r["code"]
    for w in zi:
        zi[w].sort()

    con.execute("update audio_record set entry_code=NULL, map_method=NULL "
                "where region_code=?", (region_code,))
    recs = con.execute("select id, word, ipa, audio_file from audio_record "
                       "where region_code=? order by id", (region_code,)).fetchall()
    pending = {}
    for rec in recs:
        word = rec["word"]
        if word not in zi:
            con.execute("update audio_record set map_method='无映射(纯音频点位)' where id=?",
                        (rec["id"],))
            continue
        ipa = (rec["ipa"] or "").strip()
        code = ipa2code.get((word, ipa))
        method = "精确"
        if code is None and ipa and (word, ipa.replace("'", "ʰ")) in ipa2code:
            code = ipa2code[(word, ipa.replace("'", "ʰ"))]
            method = "精确(归一化)"
        if code is not None:
            con.execute("update audio_record set entry_code=?, map_method=? where id=?",
                        (code, method, rec["id"]))
        else:
            pending.setdefault(word, []).append(rec["id"])
    for word, ids in pending.items():
        cands = zi[word]
        rng.shuffle(ids)
        M, R = len(cands), len(ids)
        for i, rid in enumerate(ids):
            if M == 1:
                code, method = cands[0], "唯一"
            elif R >= M:
                code = cands[i] if i < M else cands[rng.randrange(M)]
                method = "满射"
            else:
                code, method = cands[rng.randrange(M)], "随机"
            con.execute("update audio_record set entry_code=?, map_method=? where id=?",
                        (code, method, rid))
    # 回填 entry_index
    first, cnt = {}, {}
    for r in con.execute("select entry_code, audio_file from audio_record "
                         "where region_code=? and entry_code is not null "
                         "and audio_file is not null and audio_file != ''",
                         (region_code,)):
        c, f = r["entry_code"], r["audio_file"]
        cnt[c] = cnt.get(c, 0) + 1
        if c not in first or f < first[c]:
            first[c] = f
    con.executemany("update entry_index set audio_file=?, audio_count=? where code=?",
                    [(f, cnt[c], c) for c, f in first.items()])


def resync_region(region_code_or_name, _entries_by_word=None):
    """刷新单个点位的 entry_index（含音频映射）。参数可为地区码或 region.name。"""
    con = _connect()
    con.isolation_level = None
    try:
        con.execute("BEGIN IMMEDIATE")
        reg = con.execute("select code, name, short_name, dialect from region "
                          "where code=? or name=?",
                          (region_code_or_name, region_code_or_name)).fetchone()
        if not reg:
            raise ValueError("未知点位：%s" % region_code_or_name)
        rows = _region_rows(con, reg["name"], reg["code"], _entries_by_word,
                            reg["short_name"], reg["dialect"])
        con.execute("delete from entry_index where category='ZI' and region_code=?",
                    (reg["code"],))
        con.executemany("insert into entry_index values (%s)"
                        % ",".join(["?"] * 37), rows)
        import random
        _apply_audio_for_region(con, reg["code"], random.Random(RANDOM_SEED))
        con.execute("COMMIT")
        return len(rows)
    except Exception:
        try:
            con.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        con.close()


def _apply_passage_audio(con):
    """重挂长篇语料录音：audio_record(category='passage') 按篇名 topic → YU 编号。"""
    yu = {}
    for r in con.execute("select code, word from entry_index where category='YU'"):
        yu[r["word"]] = r["code"]
    con.execute("update audio_record set entry_code=NULL, map_method=NULL "
                "where category='passage'")
    for rec in con.execute("select id, word from audio_record where category='passage'"):
        code = yu.get(rec["word"])
        if code:
            con.execute("update audio_record set entry_code=?, map_method='按篇名' "
                        "where id=?", (code, rec["id"]))
        else:
            con.execute("update audio_record set map_method='无映射(无区域码)' where id=?",
                        (rec["id"],))
    # 回填 YU 条目的 audio_file / audio_count
    first, cnt = {}, {}
    for r in con.execute("select entry_code, audio_file from audio_record "
                         "where category='passage' and entry_code is not null "
                         "and audio_file is not null and audio_file != ''"):
        c, f = r["entry_code"], r["audio_file"]
        cnt[c] = cnt.get(c, 0) + 1
        if c not in first or f < first[c]:
            first[c] = f
    con.executemany("update entry_index set audio_file=?, audio_count=? where code=?",
                    [(f, cnt[c], c) for c, f in first.items()])


def resync_corpus(cat):
    """刷新 CI/JU/YU 中某一类（按源表顺序重新发号）。"""
    con = _connect()
    con.isolation_level = None
    mapping = {"CI": ("phrase_raw", "id, word, pinyin", lambda r: r["word"], True),
               "JU": ("sentence_raw", "id, word", lambda r: r["word"], False),
               "YU": ("passage_raw", "id, topic", lambda r: r["topic"], False)}
    table, cols, get_word, has_py = mapping[cat]
    try:
        con.execute("BEGIN IMMEDIATE")
        data = con.execute("select %s from %s order by id" % (cols, table)).fetchall()
        con.execute("delete from entry_index where category=?", (cat,))
        now = datetime.now(timezone.utc).isoformat()
        rows = []
        for i, row in enumerate(data, start=1):
            code = "%s-000000-%06d" % (cat, i)
            pinyin = (row["pinyin"] or "") if has_py else ""
            rows.append((code, cat, get_word(row), pinyin, strip_tone(pinyin),
                         "", "", "", None, "", "", "",
                         "000000", "普通话（国家通用语言）", "普通话", "普通话",
                         *["" for _ in POS_FIELDS], "待录方言读音", None, 0,
                         row["id"], "", "", "", table, now))
        con.executemany("insert into entry_index values (%s)" % ",".join(["?"] * 37), rows)
        if cat == "YU":
            _apply_passage_audio(con)          # 重建 YU 行后重挂篇章录音
        con.execute("COMMIT")
        return len(rows)
    except Exception:
        try:
            con.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        con.close()


def resync_all():
    """全量刷新（entry_index 全部重建 + 全部音频映射）。"""
    # 一次性载入 entry（字目），供各点位复用，避免 38 次重复读取
    con = _connect()
    entries_by_word = {}
    for e in con.execute("select * from entry"):
        entries_by_word.setdefault(e["word"], []).append(e)
    regions = [r["code"] for r in con.execute(
        "select code from region where in_ipa=1 order by code")]
    con.close()
    n = 0
    for rc in regions:
        n += resync_region(rc, entries_by_word)
    for cat in ("CI", "JU", "YU"):
        resync_corpus(cat)
    return n


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        target = sys.argv[1]
        if target in ("CI", "JU", "YU"):
            print("刷新 %s：%d 行" % (target, resync_corpus(target)))
        else:
            print("刷新点位 %s：%d 行" % (target, resync_region(target)))
    else:
        print("全量刷新：%d 行" % resync_all())
