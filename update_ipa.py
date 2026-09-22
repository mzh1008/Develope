# -*- coding: utf-8 -*-
"""
update_ipa.py — 把 ipas/ 目录下 Excel 里的方言记音，写入 dialect_record 的 IPA 字段。

★ 核心原则（用户明确要求）★
  1. **只更新，绝不新建行**：只修改已存在的 dialect_record 记录，绝不 INSERT。
     因此不会出现"某行只有 IPA 而没有对应音频"的情况。
  2. **只碰有音频的记录**：仅更新 audio_file 非空的记录；没有音频的记录一律不动。
  3. 可重复运行：有新数据（新增/更新 ipas/*.xls）时重跑本脚本即可。

写入的四个字段（源表三列 → 四个字段）：
  ┌────────────┬─────────────────────────────────────────────┐
  │ 源表列     │ 目标字段                                     │
  ├────────────┼─────────────────────────────────────────────┤
  │ 声         │ ipa_sheng   （零声母统一记 ø，表示"没有"）    │
  │ 韵         │ ipa_yun                                     │
  │ 调         │ ipa_diao    （原始调值，如 55 / 213）         │
  │ （组装）   │ ipa         （完整 IPA：声+韵+上标调）         │
  └────────────┴─────────────────────────────────────────────┘

★ 零声母约定 ★
  ipa_sheng 用 ø 表示"没有声母"；而完整 ipa 字段**不写 ø**，只写"韵母+声调"。
  例："我" → ipa_sheng=ø, ipa_yun=uo, ipa_diao=31, ipa=uo³¹
      "多" → ipa_sheng=t,  ipa_yun=o,  ipa_diao=45, ipa=to⁴⁵

★ 数据缺失 ★
  源表中 声/韵 为 '/'、'///'、'0' 或空 → 视为数据缺失，整条记音跳过，不写入。

用法：
  python update_ipa.py                 # 正式更新（自动备份）
  python update_ipa.py --dry-run       # 只预览，不写库
  python update_ipa.py --skip-multi    # 跳过"同字多读音"（不猜读音）
  python update_ipa.py --keep-existing # 四个字段已有值的记录不覆盖
  python update_ipa.py --clear         # 只清空所有 IPA 字段（回滚用），不导入
  python update_ipa.py --no-backup     # 跳过自动备份
"""
import os
import re
import shutil
import sys
from collections import defaultdict
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import xlrd

from app import app, db
from models import Entry, DialectRecord

IPAS_DIR = os.path.join(BASE_DIR, "ipas")
EXCEL_EXTS = (".xls", ".xlsx")

# 数字 -> 上标（完整 ipa 用，如 uo³¹ / to⁴⁵）
_SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")

# 数据缺失的占位符（'///' 等）——整条记音跳过
PLACEHOLDER = {"", "/", "//", "///", "////", "0", "00", "000", "-", "--", ".", "—"}

# 零声母符号（各行政区记音习惯不同，都表示"没有声母"），
# 统一规范化为 'ø' 存入 ipa_sheng；完整 ipa 字段则不写这些符号。
#   ø/Ø  拉丁字母 o with stroke
#   ∅    空集符号
#   Φ    大写希腊字母 Phi（天津等地用）
#   \    反斜杠（常德等地用）
ZERO_ONSET = {"ø", "Ø", "∅", "Φ", "\\"}
ZERO_ONSET_NORM = "ø"

# 需要剥离的不可见字符（变体选择符、零宽字符），如 '∅︀' 中的 U+FE00
_INVISIBLE = re.compile(r"[\uFE00-\uFE0F\u200B-\u200D\uFEFF]")


def clean(s):
    """去掉不可见字符并 strip。"""
    return _INVISIBLE.sub("", str(s or "")).strip()

# 有效 IPA 必须含字母或音标字符（拉丁字母 / IPA 扩展）
_IPA_CHAR = re.compile(r"[A-Za-z\u00C0-\u024F\u0250-\u02FF\u1D00-\u1DBF\uA700-\uA71F]")


def to_superscript(tone):
    """调值转上标：'45' -> '⁴⁵'；非纯数字则原样返回。"""
    tone = clean(tone)
    if not tone:
        return ""
    if tone.isdigit():
        return tone.translate(_SUP)
    return tone


def is_missing(sheng, yun):
    """声母与韵母都是占位符（'/'、'0'、空）→ 数据缺失。"""
    return clean(sheng) in PLACEHOLDER and clean(yun) in PLACEHOLDER


def normalize_onset(sheng):
    """规范化声母：零声母符号/空 → 'ø'；其余原样返回。"""
    s = clean(sheng)
    if s in PLACEHOLDER or s in ZERO_ONSET:
        return ZERO_ONSET_NORM
    return s


def build_full_ipa(sheng, yun, diao):
    """组装完整 IPA。零声母时不含声母，只写"韵母+上标调"。"""
    s = normalize_onset(sheng)
    y = clean(yun)
    tone = to_superscript(diao)
    if s == ZERO_ONSET_NORM:          # 没有声母 → 只写韵 + 调（不写 ø）
        return f"{y}{tone}"
    return f"{s}{y}{tone}"


def read_ipa_excel(path):
    """
    读取记音 Excel，返回 {字: [(sheng, yun, diao), ...]}（保留出现顺序）。
    自动跳过 声/韵 为占位符（'/'、'///'、'0'、空）的数据缺失行。
    """
    wb = xlrd.open_workbook(path)
    sh = wb.sheet_by_index(0)          # Sheet「记音数据」
    result = defaultdict(list)
    missing = 0
    for i in range(1, sh.nrows):       # 跳过表头
        row = [sh.cell_value(i, j) for j in range(sh.ncols)]
        if len(row) < 6:
            continue
        char = clean(row[2])
        if not char:
            continue
        sheng = clean(row[3])
        yun = clean(row[4])
        diao = clean(row[5])
        # 数据缺失（'///' 等）→ 跳过
        if is_missing(sheng, yun):
            missing += 1
            continue
        # 韵母缺失或完全没有音标字符 → 无效，跳过
        if yun in PLACEHOLDER or not _IPA_CHAR.search(sheng + yun):
            missing += 1
            continue
        reading = (sheng, yun, diao)
        if reading not in result[char]:   # 同字同记音只留一份
            result[char].append(reading)
    return result, missing


def main():
    dry_run = "--dry-run" in sys.argv
    skip_multi = "--skip-multi" in sys.argv
    keep_existing = "--keep-existing" in sys.argv
    clear_only = "--clear" in sys.argv
    no_backup = "--no-backup" in sys.argv

    files = []
    if not clear_only:
        if not os.path.isdir(IPAS_DIR):
            print(f"[错误] 找不到目录: {IPAS_DIR}")
            sys.exit(1)
        files = sorted(f for f in os.listdir(IPAS_DIR)
                       if f.lower().endswith(EXCEL_EXTS))
        if not files:
            print(f"[错误] {IPAS_DIR} 下没有 Excel 文件")
            sys.exit(1)

    # ---- 自动备份 ----
    if not dry_run and not no_backup:
        bak = f"dialect.db.bak_before_ipa_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        shutil.copy(os.path.join(BASE_DIR, "dialect.db"), os.path.join(BASE_DIR, bak))
        print(f"已备份数据库: {bak}\n")

    with app.app_context():
        # ---- --clear：只清空 IPA 字段（回滚用）----
        if clear_only:
            recs = DialectRecord.query.filter(
                db.or_(
                    DialectRecord.ipa != "", DialectRecord.ipa_sheng != "",
                    DialectRecord.ipa_yun != "", DialectRecord.ipa_diao != "",
                )
            ).all()
            for rec in recs:
                rec.ipa = rec.ipa_sheng = rec.ipa_yun = rec.ipa_diao = ""
            if not dry_run:
                db.session.commit()
            tag = "（预览，未写库）" if dry_run else ""
            print(f"已清空 IPA 相关字段的记录数: {len(recs)} {tag}")
            return

        # ---- 读取全部记音表 ----
        region_ipa = {}       # {地区: {字: [(声,韵,调),...]}}
        missing_total = 0
        for f in files:
            region = os.path.splitext(f)[0]
            region_ipa[region], mis = read_ipa_excel(os.path.join(IPAS_DIR, f))
            missing_total += mis

        print("=" * 82)
        print(f"{'行政区':<34}{'文件字数':>8}{'库中记录':>9}{'待更新':>8}{'跳过':>7}")
        print("=" * 82)

        total_updated = total_skipped = total_multi = 0
        unmatched_all = {}
        multi_all = {}
        orphan_skipped = 0
        regions_no_db = []

        for f in files:
            region = os.path.splitext(f)[0]
            ipa_map = region_ipa[region]

            records = DialectRecord.query.filter_by(
                category="single_char", dialect_region=region
            ).all()
            if not records:
                regions_no_db.append(region)
                continue

            # entry.id -> word
            id2word = {}
            tids = {r.target_id for r in records}
            for e in Entry.query.filter(Entry.id.in_(tids)).all():
                id2word[e.id] = e.word

            updated = skipped = multi_here = 0
            unmatched = set()

            for rec in records:
                # ★ 关键约束：没有音频的记录一律不动
                if not rec.audio_file:
                    orphan_skipped += 1
                    continue

                word = id2word.get(rec.target_id)
                readings = ipa_map.get(word) if word else None
                if not readings:
                    skipped += 1
                    if word:
                        unmatched.add(word)
                    continue

                if len(readings) > 1:          # 同字多读音
                    if skip_multi:
                        skipped += 1
                        continue
                    multi_here += 1
                    first = readings[0]
                    multi_all.setdefault(region, []).append(
                        (word, build_full_ipa(*first), len(readings))
                    )

                if keep_existing and (rec.ipa or rec.ipa_sheng):
                    skipped += 1
                    continue

                sheng, yun, diao = readings[0]
                if not dry_run:
                    rec.ipa_sheng = normalize_onset(sheng)    # 零声母记 ø
                    rec.ipa_yun = yun
                    rec.ipa_diao = diao
                    rec.ipa = build_full_ipa(sheng, yun, diao)  # 零声母不含 ø
                updated += 1

            if unmatched:
                unmatched_all[region] = sorted(unmatched)

            total_updated += updated
            total_skipped += skipped
            total_multi += multi_here
            print(f"{region:<34}{len(ipa_map):>8}{len(records):>9}{updated:>8}{skipped:>7}")

        if not dry_run:
            db.session.commit()

        # ---- 汇总 ----
        print("=" * 82)
        print("【预览模式 - 未写库】" if dry_run else "【已写入数据库】")
        print(f"  更新记录数          : {total_updated}  （写入 ipa_sheng/ipa_yun/ipa_diao/ipa 四字段）")
        print(f"  跳过（字不在文件中）  : {total_skipped}")
        print(f"    其中同字多读音      : {total_multi} 条（取第一个读音，见下方复核清单）")
        print(f"  未触碰的无音频记录    : {orphan_skipped} 条  ← 不产生『有IPA无音频』的行")
        print(f"  源表中数据缺失(///等) : {missing_total} 条（已跳过）")
        if regions_no_db:
            print(f"  数据库中无记录的行政区: {len(regions_no_db)} 个（已跳过，不新建行）")

        if unmatched_all:
            print(f"\n--- 文件中找不到记音的字（{len(unmatched_all)} 个行政区有此情况）---")
            for reg, words in list(unmatched_all.items())[:5]:
                print(f"  {reg}: {len(words)} 个，示例 {words[:10]}")

        if multi_all:
            print(f"\n--- 同字多读音（已取第一条，建议人工复核）---")
            shown = 0
            for reg, items in multi_all.items():
                seen = set()
                for word, used, cnt in items:
                    if word in seen:
                        continue
                    seen.add(word)
                    print(f"  {reg} | {word}: 共 {cnt} 个读音，已用「{used}」")
                    shown += 1
                    if shown >= 15:
                        break
                if shown >= 15:
                    break
            total_mw = sum(len({w for w, _, _ in v}) for v in multi_all.values())
            print(f"  （共 {total_mw} 个『字×行政区』组合待复核）")

        # ---- 终检 ----
        orphan = DialectRecord.query.filter(
            DialectRecord.ipa.isnot(None), DialectRecord.ipa != "",
            db.or_(DialectRecord.audio_file.is_(None), DialectRecord.audio_file == ""),
        ).count()
        print(f"\n{'=' * 82}")
        if orphan == 0:
            print("终检通过 ✅ 全库不存在『有 IPA 但无音频』的记录")
        else:
            print(f"终检提示 ⚠ 全库有 {orphan} 条『有 IPA 但无音频』的记录"
                  f"（本脚本不会产生此类行，若为历史遗留请单独处理）")


if __name__ == "__main__":
    main()
