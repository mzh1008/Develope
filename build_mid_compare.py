# -*- coding: utf-8 -*-
r"""
build_mid_compare.py — 生成「古今声母对比表」（古音纽+平仄 × 现代声母）。

数据来源（两张表，各自独立）：
  · dialect_ipa —— 各地方言记音（行坐标：现代声母），按 is_primary=1 取去重后条目
  · entry       —— 中古音六字段（列坐标：纽 + 平仄）

★ 归类规则（用户 2026-10-07 定案）★
  不追究"哪个读音对应哪个音韵地位"，而是**穷举归类**：
  把该字的每个读音，都计入该字所有有效中古音地位对应的列。

★ 置信度标记 ★
  🟢 确定：该字仅 1 个有效中古音地位，且源表仅 1 个去重读音
  🟡 可能：多音字，穷举放进去的（读音数 == 地位数 > 1）
  🔴 存疑：源表读音数 ≠ entry 地位数（有读音被硬塞 / entry 缺数据）

用法：
  python build_mid_compare.py                     # 默认常德市，输出 xlsx
  python build_mid_compare.py --region 河北省邯郸市
  python build_mid_compare.py --all               # 所有行政区
  python build_mid_compare.py --csv               # 额外输出 CSV
"""
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import app, db                                    # noqa: E402
from models import DialectIpa, Entry                       # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "output_mid_compare")

# 现代声母的推荐排序：按发音部位（唇→舌尖→舌面→舌根→喉），其余按字母序排在后面
SHENG_ORDER = [
    "p", "pʰ", "b", "bʰ", "m", "ɸ", "f", "v", "ʋ",
    "ts", "tsʰ", "dz", "dzʰ", "s", "z",
    "t", "tʰ", "d", "dʰ", "n", "l",
    "tʂ", "tʂʰ", "dʐ", "ʂ", "ʐ", "ʈʂ", "ʈʂʰ",
    "tʃ", "tʃʰ", "dʒ", "ʃ", "ʒ",
    "tɕ", "tɕʰ", "dʑ", "ɕ", "ʑ", "ȵ",
    "k", "kʰ", "ɡ", "ŋ", "x", "ɣ", "h", "ɦ",
    "ø",
]

# 中古纽的推荐排序（按《方言调查字表》的声母分组顺序）
NIU_ORDER = [
    "幫", "滂", "並", "明", "非", "敷", "奉", "微",
    "端", "透", "定", "泥", "來",
    "精", "清", "從", "心", "邪",
    "知", "徹", "澄", "莊", "初", "崇", "生",
    "章", "昌", "船", "書", "禪", "日",
    "見", "溪", "群", "疑", "曉", "匣", "影", "云", "以",
]


def sheng_key(s):
    try:
        return (0, SHENG_ORDER.index(s))
    except ValueError:
        return (1, s)


def niu_key(n):
    try:
        return (0, NIU_ORDER.index(n))
    except ValueError:
        return (1, n)


def build(region):
    """返回 (tab, conf, detail, stats)"""
    recs = DialectIpa.query.filter_by(region=region, is_primary=1).all()
    # 按字聚拢读音
    by_word = defaultdict(list)
    for r in recs:
        by_word[r.word].append(r)

    # entry 中该字的所有有效中古音地位
    entries = Entry.query.all()
    ids_by_word = defaultdict(list)
    for e in entries:
        if e.mid_niu and e.mid_diao:
            ids_by_word[e.word].append(e)

    tab = Counter()          # (sheng, 列) -> 计数
    conf = Counter()         # (sheng, 列, 等级) -> 计数
    detail = []              # 明细行（供人工复核）
    stats = Counter()

    for word, rlist in by_word.items():
        # 源表内已按 (word, sheng, yun, diao) 去重，is_primary=1 即为去重后条目
        uniq = {(r.sheng, r.yun, r.diao) for r in rlist}
        n_uniq = len(uniq)
        es = ids_by_word.get(word, [])
        n_ids = len(es)

        stats["字头总数"] += 1
        if n_ids == 0:
            stats["按_dropped_无可比中古音地位"] += n_uniq
            continue

        if n_uniq == 1 and n_ids == 1:
            level = "🟢 确定"
        elif n_uniq != n_ids:
            level = "🔴 存疑"
        else:
            level = "🟡 可能"

        for (sheng, yun, diao) in sorted(uniq):
            for e in es:
                col = e.mid_niu + ("平" if e.mid_diao == "平" else "仄")
                tab[(sheng, col)] += 1
                conf[(sheng, col, level)] += 1
                detail.append((word, sheng, yun, diao, col,
                               e.mid_niu, e.mid_diao, e.mid_she, e.mid_deng,
                               e.mid_hu, e.mid_yun, level))
                stats["计数总数"] += 1

        stats["按_展开条目数"] += n_uniq
        if n_uniq > 1 or n_ids > 1:
            stats["涉及多音/多地位的字"] += 1

    return tab, conf, detail, stats


def print_table(region, tab, conf, detail, stats):
    rows_ = sorted({k[0] for k in tab}, key=sheng_key)
    cols_ = sorted({k[1] for k in tab}, key=lambda c: (niu_key(c[:-1]), c[-1]))

    print()
    print("=" * 100)
    print("「%s」古今声母对比表" % region)
    print("=" * 100)
    print("  字头总数 %d，计数总量 %d" % (stats["字头总数"], stats["计数总数"]))
    for k in sorted(stats):
        if k.startswith("按_"):
            print("    %-28s %d" % (k, stats[k]))

    print()
    print("  置信度分布：")
    lv = Counter()
    for (_s, _c, level), n in conf.items():
        lv[level] += n
    for k in ["🟢 确定", "🟡 可能", "🔴 存疑"]:
        print("      %-10s %6d" % (k, lv.get(k, 0)))

    # 表格本体（列名用两行显示纽与平仄，这里压成一行）
    hdr = [c for c in cols_]
    w = 6
    print()
    print("  " + " " * 7 + "".join(c.rjust(w) for c in hdr))
    for r in rows_:
        line = "".join((str(tab.get((r, c), 0) or ".").rjust(w) for c in hdr))
        print("  %-6s " % r + line)
    print()
    print("  （行 = 现代声母，列 = 中古纽+平仄，格子 = 字数；. 表示 0）")


def write_xlsx(region, tab, conf, detail, stats, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill

    wb = Workbook()

    # ---- Sheet1: 对比表 ----
    ws = wb.active
    ws.title = "古今声母对比表"
    rows_ = sorted({k[0] for k in tab}, key=sheng_key)
    cols_ = sorted({k[1] for k in tab}, key=lambda c: (niu_key(c[:-1]), c[-1]))

    ws.cell(1, 1, "现代声母 \\ 中古纽·调").font = Font(bold=True)
    for j, c in enumerate(cols_, start=2):
        cell = ws.cell(1, j, c)
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    for i, r in enumerate(rows_, start=2):
        ws.cell(i, 1, r).font = Font(bold=True)
        for j, c in enumerate(cols_, start=2):
            v = tab.get((r, c), 0)
            if v:
                ws.cell(i, j, v)
    ws.freeze_panes = "B2"

    # ---- Sheet2: 置信度分布 ----
    ws2 = wb.create_sheet("置信度")
    ws2.append(["现代声母", "中古列", "🟢确定", "🟡可能", "🔴存疑", "合计"])
    for c in ws2[1]:
        c.font = Font(bold=True)
    for r in rows_:
        for c in cols_:
            g = conf.get((r, c, "🟢 确定"), 0)
            y = conf.get((r, c, "🟡 可能"), 0)
            d = conf.get((r, c, "🔴 存疑"), 0)
            if g or y or d:
                ws2.append([r, c, g, y, d, g + y + d])

    # ---- Sheet3: 明细（人工复核用）----
    ws3 = wb.create_sheet("明细")
    hdr = ["字", "今声母", "今韵母", "今调", "归入列", "中古纽", "中古调",
           "摄", "等", "呼", "中古韵", "置信度"]
    ws3.append(hdr)
    for c in ws3[1]:
        c.font = Font(bold=True)
    for row in detail:
        ws3.append(list(row))
    ws3.freeze_panes = "A2"

    warn = PatternFill("solid", fgColor="FCEBEB")
    for row in ws3.iter_rows(min_row=2):
        if row[11].value and "🔴" in str(row[11].value):
            for c in row:
                c.fill = warn

    wb.save(path)
    return path


def main():
    args = sys.argv[1:]
    want_all = "--all" in args
    region = "湖南省常德市"
    if "--region" in args:
        region = args[args.index("--region") + 1]

    os.makedirs(OUT_DIR, exist_ok=True)
    with app.app_context():
        regions = ([r for (r,) in db.session.query(db.func.distinct(DialectIpa.region)).all()]
                   if want_all else [region])

        for reg in sorted(regions):
            tab, conf, detail, stats = build(reg)
            if not tab:
                print("「%s」无可统计内容，跳过" % reg)
                continue
            print_table(reg, tab, conf, detail, stats)
            path = os.path.join(OUT_DIR, "古今声母对比表_%s.xlsx" % reg)
            write_xlsx(reg, tab, conf, detail, stats, path)
            print()
            print("  → 已输出: %s" % path)


if __name__ == "__main__":
    main()
