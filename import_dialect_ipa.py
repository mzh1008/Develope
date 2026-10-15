# -*- coding: utf-8 -*-
r"""
import_dialect_ipa.py — 把 ipas/ 目录下的方言记音 Excel 导入 dialect_ipa 表。

★ 这张表与音频（dialect_record）**完全独立** ★
  用途：为「古今声母对比表」提供干净的行坐标（现代方言声母）。
  粒度：**一行 = 调查字表里的一个条目**（不是"一个字一行"）。

源表结构：ipas/<行政区名>.xls，Sheet「记音数据」
  列 = 编号1 | 编号2 | 简化字字头 | 声 | 韵 | 调

导入时做的四件事：
  1. 声母**送气符归一化**：' (U+0027) / ʼ (U+02BC) / ’ (U+2019)  →  ʰ (U+02B0)
     并保留原始写法到 sheng_raw 字段，便于审计回溯。
  2. 零声母归一化：ø/Ø/∅/Φ/\ → ø（沿用 update_ipa.py 的约定）。
  3. 跳过无效行：字头为空、或 声/韵 为 '/'、'///'、'0'、'-' 等占位符。
  4. **去重标记**：同一个 (region, word, sheng, yun, diao) 组合，
     首次出现记 is_primary=1，后续完全相同的行记 0。
     → 原始行**全部保留**（可追溯），统计时按 is_primary=1 过滤即可。

幂等：重跑时先清空 dialect_ipa 再全量导入（本表是纯派生数据，可随时重建）。

用法：
  python import_dialect_ipa.py                # 正式导入（自动备份）
  python import_dialect_ipa.py --dry-run      # 只预览，不写库
  python import_dialect_ipa.py --no-backup    # 跳过自动备份
  python import_dialect_ipa.py --report       # 只打印各行政区现状，不导入
"""
import os
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime

import xlrd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import app, db                                    # noqa: E402
from models import DialectIpa                              # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IPA_DIR = os.path.join(BASE_DIR, "ipas")
DB_PATH = os.path.join(BASE_DIR, "dialect.db")

# ---------------------------------------------------------------------------
# 清洗规则
# ---------------------------------------------------------------------------
# 数据缺失占位符 —— 整条记音跳过
PLACEHOLDER = {"", "/", "//", "///", "////", "0", "00", "000", "-", "--", ".", "—"}

# ① 零声母符号（各地记音习惯不同，都表示"没有声母"）→ 统一记 ø
#   实测 7 种写法：ø / ∅ / Ø / Ǿ / Φ / '\' / '∅︀'(带变体选择符，由 _INVISIBLE 剥离)
#   注意：ɸ (U+0278 LATIN SMALL LETTER PHI) 是**真音标**（双唇擦音），不能当零声母！
ZERO_ONSET = {"ø", "Ø", "Ǿ", "∅", "Φ", "\\"}
ZERO_ONSET_NORM = "ø"

# ② 送气符的多种写法 → 统一为 ʰ (U+02B0 MODIFIER LETTER SMALL H)
#   实测 6 种：' ʼ ’ ‘ ʻ ʰ
PNEUMATIC_MAP = {
    "\u0027": "\u02b0",   # '  APOSTROPHE
    "\u2019": "\u02b0",   # ’  RIGHT SINGLE QUOTATION MARK
    "\u2018": "\u02b0",   # ‘  LEFT SINGLE QUOTATION MARK
    "\u02bb": "\u02b0",   # ʻ  MODIFIER LETTER TURNED COMMA
    "\u02bc": "\u02b0",   # ʼ  MODIFIER LETTER APOSTROPHE
}
PNEUMATIC_NORM = "\u02b0"

# ③ 合体字母（ligature）→ 拆成常规写法（同一个音，朝鲜/旧式 IPA 写法）
LIGATURE_MAP = {
    "\u02a6": "ts",        # ʦ  TS DIGRAPH
    "\u02a8": "t\u0255",   # ʨ  TC DIGRAPH WITH CURL      → tɕ
    "\u02a7": "t\u0283",   # ʧ  TESH DIGRAPH              → tʃ
    "\u02a3": "dz",        # ʣ  DZ DIGRAPH
    "\u01f3": "dz",        # ǳ  LATIN SMALL LETTER DZ
    "\u02a5": "d\u0291",   # ʥ  DZ DIGRAPH WITH CURL      → dʑ
}

# ④ ASCII h 作送气符（如 th / ph / tsh / kh）→ ʰ
#    仅在"长度>1 且以 h 结尾"时替换；单独的 h 是真正的喉擦音声母，必须保留。
ASCII_H_TONE = True

# 需要剥离的不可见字符（变体选择符、零宽字符）
_INVISIBLE = re.compile(r"[\uFE00-\uFE0F\u200B-\u200D\uFEFF]")

# 表头列位置
COL_SEQ, COL_RECID, COL_WORD, COL_SHENG, COL_YUN, COL_DIAO = 0, 1, 2, 3, 4, 5


def clean(s):
    """去掉不可见字符并 strip。"""
    return _INVISIBLE.sub("", str(s if s is not None else "")).strip()


def normalize_sheng(raw, log=None):
    """
    规范化声母。返回 (归一化值, 原始值)。

    步骤（顺序不能换）：
      1) 剥离不可见字符
      2) 零声母符号 / 空 → ø
      3) 合体字母拆分（ʨ→tɕ 等）
      4) 送气符归一化（' ’ ‘ ʻ ʼ → ʰ）
      5) ASCII h 送气（尾部 h → ʰ，单独 h 保留）
    log 传入 dict 时会记录命中次数，便于审计。
    """
    orig = clean(raw)
    s = orig

    if s in PLACEHOLDER or s in ZERO_ONSET:
        if log is not None and s != ZERO_ONSET_NORM:
            log["① 零声母归一化"] = log.get("① 零声母归一化", 0) + 1
        return ZERO_ONSET_NORM, orig

    # ③ 合体字母
    for k, v in LIGATURE_MAP.items():
        if k in s:
            s = s.replace(k, v)
            if log is not None:
                log["③ 合体字母拆分"] = log.get("③ 合体字母拆分", 0) + 1

    # ④ 送气符
    for k, v in PNEUMATIC_MAP.items():
        if k in s:
            s = s.replace(k, v)
            if log is not None:
                log["④ 送气符归一化"] = log.get("④ 送气符归一化", 0) + 1

    # ⑤ ASCII h 送气符
    if ASCII_H_TONE and len(s) > 1 and s.endswith("h") and not s.endswith(PNEUMATIC_NORM):
        s = s[:-1] + PNEUMATIC_NORM
        if log is not None:
            log["⑤ ASCII-h 归一化"] = log.get("⑤ ASCII-h 归一化", 0) + 1

    return s, orig


def read_one_xls(path):
    """
    读取一个行政区的记音表。
    返回 (region, rows, stats)
      rows  = [dict(seq, rec_id, word, sheng, sheng_raw, yun, diao), ...]
    """
    region = os.path.splitext(os.path.basename(path))[0]
    wb = xlrd.open_workbook(path)
    sh = wb.sheet_by_name("记音数据") if "记音数据" in wb.sheet_names() \
        else wb.sheet_by_index(0)

    rows, stats = [], Counter()
    for i in range(1, sh.nrows):                     # 跳过表头
        vals = [sh.cell_value(i, j) for j in range(max(sh.ncols, 6))]

        word = clean(vals[COL_WORD])
        if not word:
            stats["跳过_字头为空"] += 1
            continue

        sheng_raw = clean(vals[COL_SHENG])
        yun = clean(vals[COL_YUN])
        diao = clean(vals[COL_DIAO])

        # 数据缺失：声/韵 为占位符 → 整条跳过
        if sheng_raw in PLACEHOLDER or yun in PLACEHOLDER:
            stats["跳过_声韵缺失"] += 1
            continue

        sheng, sheng_raw_kept = normalize_sheng(sheng_raw, log=stats)
        if sheng != sheng_raw_kept and sheng != ZERO_ONSET_NORM:
            stats["声母被改写"] += 1

        rows.append({
            "seq": clean(vals[COL_SEQ]),
            "rec_id": clean(vals[COL_RECID]),
            "word": word,
            "sheng": sheng,
            "sheng_raw": sheng_raw_kept,
            "yun": yun,
            "diao": diao,
        })
    return region, rows, stats


def mark_primary(rows):
    """
    标记去重：同 (word, sheng, yun, diao) 首次出现 is_primary=1，其余 0。
    返回本区内被标记为重复的行数。
    """
    seen = set()
    dup = 0
    for r in rows:
        key = (r["word"], r["sheng"], r["yun"], r["diao"])
        if key in seen:
            r["is_primary"] = 0
            dup += 1
        else:
            seen.add(key)
            r["is_primary"] = 1
    return dup


def backup_db():
    """备份 dialect.db 到 backups/ 目录。"""
    bak_dir = os.path.join(BASE_DIR, "backups")
    os.makedirs(bak_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dst = os.path.join(bak_dir, "dialect_%s.db" % stamp)
    shutil.copy2(DB_PATH, dst)
    return dst


def main():
    dry_run = "--dry-run" in sys.argv
    no_backup = "--no-backup" in sys.argv
    only_report = "--report" in sys.argv

    with app.app_context():
        if only_report:
            total = db.session.query(db.func.count(DialectIpa.id)).scalar()
            print("dialect_ipa 现有记录数:", total)
            for region, n in (db.session.query(DialectIpa.region,
                                                db.func.count(DialectIpa.id))
                              .group_by(DialectIpa.region)
                              .order_by(db.func.count(DialectIpa.id).desc()).all()):
                print("   %-40s %6d" % (region, n))
            return

        files = sorted(f for f in os.listdir(IPA_DIR) if f.lower().endswith(".xls"))
        print("=" * 78)
        print("开始导入：%s 下共 %d 个 xls" % (IPA_DIR, len(files)))
        print("=" * 78)

        all_rows = []
        per_region = []
        gstats = Counter()

        for f in files:
            try:
                region, rows, stats = read_one_xls(os.path.join(IPA_DIR, f))
            except Exception as e:
                print("  !! 读取失败 %-28s %s" % (f, e))
                gstats["读取失败"] += 1
                continue
            dup = mark_primary(rows)
            all_rows.extend((region, r) for r in rows)
            per_region.append((region, len(rows), dup, stats))
            gstats.update(stats)
            gstats["导入行数"] += len(rows)
            gstats["重复行(is_primary=0)"] += dup

        print()
        print("=== 各行政区明细 ===")
        print("  %-34s %7s %7s %8s" % ("行政区", "导入行", "重复行", "声母改写"))
        for region, n, dup, st in per_region:
            print("  %-34s %7d %7d %8d" % (region, n, dup, st.get("声母被改写", 0)))

        print()
        print("=== 汇总 ===")
        for k, v in sorted(gstats.items()):
            print("  %-22s %d" % (k, v))

        # ---- 审计：原始写法 → 归一化写法的映射汇总 ----
        mapping = Counter()
        for _, r in all_rows:
            if r["sheng"] != r["sheng_raw"]:
                mapping["%s  ->  %s" % (r["sheng_raw"], r["sheng"])] += 1
        if mapping:
            print()
            print("=== 声母写法归一化映射（审计，取前 25）===")
            for k, v in mapping.most_common(25):
                print("  %-22s %6d 次" % (k, v))
            print("  ...（共 %d 种映射）" % len(mapping))

        # ---- 提醒：仍需人工确认的可疑写法（本脚本不会自动改）----
        suspect = Counter()
        for _, r in all_rows:
            if "\u00e7" in r["sheng"]:          # ç
                suspect[r["sheng"]] += 1
        if suspect:
            print()
            print("  ⚠️ 需人工确认（未自动处理）：ç (U+00E7) 疑似与 ɕ (U+0255) 混用")
            for k, v in suspect.most_common():
                print("       %r  %d 次" % (k, v))

        # ---- 归一化后各声母取值（聚类检查：应无重复写法）----
        all_sheng = Counter()
        for _, r in all_rows:
            all_sheng[r["sheng"]] += 1
        print()
        print("  归一化后声母取值共 %d 种（归一化前 %d 种）"
              % (len(all_sheng), len({r["sheng_raw"] for _, r in all_rows})))

        # 待写入的去重后行数
        uniq_total = sum(1 for _, r in all_rows if r["is_primary"] == 1)
        print()
        print("  总行数              : %d" % len(all_rows))
        print("  其中 is_primary=1   : %d  ← 统计时用这个" % uniq_total)
        print("  is_primary=0（重复）: %d" % (len(all_rows) - uniq_total))

        if dry_run:
            print()
            print("【--dry-run】未写库，未备份。")
            return

        if not no_backup:
            dst = backup_db()
            print()
            print("已备份数据库 -> %s" % dst)

        # 幂等：清空后全量写入
        old = db.session.query(db.func.count(DialectIpa.id)).scalar()
        db.session.query(DialectIpa).delete()
        db.session.commit()
        print("已清空 dialect_ipa 旧数据 %d 条" % old)

        BATCH = 2000
        buf = []
        for region, r in all_rows:
            buf.append(DialectIpa(
                region=region, seq=r["seq"], rec_id=r["rec_id"], word=r["word"],
                sheng=r["sheng"], sheng_raw=r["sheng_raw"],
                yun=r["yun"], diao=r["diao"], is_primary=r["is_primary"],
            ))
            if len(buf) >= BATCH:
                db.session.bulk_save_objects(buf)
                db.session.commit()
                buf = []
        if buf:
            db.session.bulk_save_objects(buf)
            db.session.commit()

        n_new = db.session.query(db.func.count(DialectIpa.id)).scalar()
        n_reg = db.session.query(db.func.count(db.func.distinct(DialectIpa.region))).scalar()
        n_pri = db.session.query(db.func.count(DialectIpa.id))\
            .filter(DialectIpa.is_primary == 1).scalar()
        print()
        print("=" * 78)
        print("导入完成：%d 条 / %d 个行政区" % (n_new, n_reg))
        print("           其中 is_primary=1 计 %d 条" % n_pri)
        print("=" * 78)


if __name__ == "__main__":
    main()
