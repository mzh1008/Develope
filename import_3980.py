"""
=============================================================================
import_3980.py — 批量导入 3980 字表（仅导入用户指定的两个文件）
=============================================================================
数据来源（只导入这两个文件，其他文件不碰）：
  1. D:\\projects\\dialect_develop\\20260715：参考数据\\20260721：3980字表处理后（1-1947）.xlsx
  2. D:\\projects\\dialect_develop\\20260715：参考数据\\20260802：3980字表处理后（1948-3914）.xlsx

Excel 结构（17 列，前几列为合并单元格标题）：
  序号 | 例字 | 现代汉语拼音 | 声母 | 韵母 | 声调 | （中古音6列，空）
  | （反切2列，空）| （上古音2列，空）| （方言1列，空）

导入规则：
  - 只导入「例字 + 现代汉语拼音 + 声母/韵母/声调」→ 写入展示库 entry（category=single_char）
  - 中古音/反切/上古音/方言列当前为空，不导入
  - 唯一原则：(word, pinyin) 组合唯一 —— 多音字（同一字多个拼音）全部保留，每个拼音一条
  - 库中已存在同 (word, pinyin) 的记录：跳过
  - 库中该字只有一条且拼音为空（早期手动录入）：用表里的拼音/声韵调补全
  - "#1"~"#4" 等占位符行、空行：跳过并在报告中列出
  - 导入前自动备份 dialect.db，安全可回滚

运行：python import_3980.py          # 正式导入
      python import_3980.py --dry-run  # 只预览统计，不写数据库
=============================================================================
"""

import os
import shutil
import sys
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

DRY_RUN = "--dry-run" in sys.argv

# 用户明确指定：只导入这两个文件
FILES = [
    r"D:\projects\dialect_develop\20260715：参考数据\20260721：3980字表处理后（1-1947）.xlsx",
    r"D:\projects\dialect_develop\20260715：参考数据\20260802：3980字表处理后（1948-3914）.xlsx",
]

DB = os.path.join(BASE, "dialect.db")


def safe_str(v):
    """pandas 值安全转字符串：NaN 转空，数字型声调 55.0 -> 55"""
    if v is None:
        return ""
    if hasattr(v, "item"):  # numpy 标量
        v = v.item()
    if isinstance(v, float) and v != v:  # NaN
        return ""
    s = str(v).strip()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s


def main():
    # ------------------------------------------------------------------
    # 1. 检查依赖与文件
    # ------------------------------------------------------------------
    try:
        import pandas as pd
    except ImportError:
        print("缺少 pandas / openpyxl，请先执行：pip install pandas openpyxl")
        return

    for f in FILES:
        if not os.path.exists(f):
            print(f"找不到文件：{f}")
            return

    # ------------------------------------------------------------------
    # 2. 读取并解析两个 Excel
    # ------------------------------------------------------------------
    parsed = []        # 有效行
    skipped_placeholder = []  # 占位符行
    seen = set()       # 本批次已出现的 (word, pinyin)，用于去重

    for f in FILES:
        print(f"正在读取：{os.path.basename(f)} ...")
        df = pd.read_excel(f, sheet_name=0)
        for i, row in df.iterrows():
            word = safe_str(row.iloc[1])       # 例字
            pinyin = safe_str(row.iloc[2])     # 现代汉语拼音
            shengmu = safe_str(row.iloc[3])    # 声母
            yunmu = safe_str(row.iloc[4])      # 韵母
            shengdiao = safe_str(row.iloc[5])  # 声调（调值，如 55/35/214/51）

            if not word:
                continue
            if "#" in word:  # #1~#4 占位符（生僻字无法显示，可能带不可见前缀字符）
                skipped_placeholder.append((safe_str(row.iloc[0]), word, pinyin))
                continue

            key = (word, pinyin)  # (word, pinyin) 唯一：多音字按拼音区分保留
            if key in seen:
                continue
            seen.add(key)

            parsed.append({
                "word": word,
                "pinyin": pinyin,
                "shengmu": shengmu,
                "yunmu": yunmu,
                "shengdiao": shengdiao,
            })

    print(f"解析完成：有效 {len(parsed)} 条(word,拼音)，占位符 {len(skipped_placeholder)} 行")

    # ------------------------------------------------------------------
    # 3. 备份数据库（dry-run 不备份）
    # ------------------------------------------------------------------
    if not DRY_RUN:
        bak = DB + ".bak_import3980_" + datetime.now().strftime("%Y%m%d%H%M%S")
        shutil.copy2(DB, bak)
        print(f"已备份展示库 -> {os.path.basename(bak)}")
    else:
        print("[dry-run] 跳过备份与写入")

    # ------------------------------------------------------------------
    # 4. 写入展示库（只导入不存在的字，不覆盖现有数据）
    # ------------------------------------------------------------------
    try:
        from app import app, db
        from models import Entry
    except ImportError as e:
        print(f"无法导入项目模块（{e}），请确认已在项目目录且依赖安装完整（pip install -r requirements.txt）")
        return

    imported = 0
    updated = 0
    skipped_existing = []
    with app.app_context():
        # 现有词条索引：(word, pinyin) -> [Entry,...]
        existing = {}
        for e in Entry.query.all():
            existing.setdefault((e.word, e.pinyin), []).append(e)

        for item in parsed:
            key = (item["word"], item["pinyin"])

            if key in existing:  # 完全相同的 (word, pinyin) 已存在
                skipped_existing.append(item["word"])
                continue

            # 库中该字只有一条且拼音为空（早期手动录入）→ 用表数据补全
            entries_of_word = [e for k, es in existing.items() if k[0] == item["word"] for e in es]
            if len(entries_of_word) == 1 and entries_of_word[0].pinyin == "":
                if not DRY_RUN:
                    e = entries_of_word[0]
                    e.pinyin = item["pinyin"]
                    e.shengmu = item["shengmu"]
                    e.yunmu = item["yunmu"]
                    e.shengdiao = item["shengdiao"]
                existing.setdefault(key, []).append(entries_of_word[0])
                updated += 1
                continue

            if DRY_RUN:
                imported += 1
                continue

            # 多音字的新读音或全新字 → 插入
            entry = Entry(
                word=item["word"],
                category="single_char",
                pinyin=item["pinyin"],
                shengmu=item["shengmu"],
                yunmu=item["yunmu"],
                shengdiao=item["shengdiao"],
                contributor_id=1,          # mzh（数据提供/管理员）
                updated_by=1,
                updated_at=datetime.utcnow(),
            )
            db.session.add(entry)
            existing.setdefault(key, []).append(entry)
            imported += 1
        if not DRY_RUN:
            db.session.commit()

    if DRY_RUN:
        print(f"[dry-run] 将新增：{imported} 条，补全拼音：{updated} 条，已存在跳过：{len(skipped_existing)} 条")
        return

    print(f"导入完成：新增 {imported} 条，补全拼音 {updated} 条，已存在跳过 {len(skipped_existing)} 条")

    # ------------------------------------------------------------------
    # 5. 写报告
    # ------------------------------------------------------------------
    report = os.path.join(
        BASE,
        "import_3980_report_" + datetime.now().strftime("%Y%m%d%H%M%S") + ".txt",
    )
    with open(report, "w", encoding="utf-8") as f:
        f.write("3980 字表导入报告\n")
        f.write(f"新增：{imported} 条（多音字按 (word,pinyin) 全部保留）\n")
        f.write(f"补全拼音：{updated} 条（库中空拼音旧数据）\n")
        f.write(f"跳过（(word,pinyin) 已在库）：{len(skipped_existing)} 条\n")
        f.write(f"占位符行（#1~#4，未导入）：{len(skipped_placeholder)} 行\n\n")
        f.write("== 已在库被跳过的 (word,pinyin) ==\n")
        f.write("、".join(sorted(set(skipped_existing))) + "\n\n")
        f.write("== 占位符行（序号, 占��, 拼音）==\n")
        for no, w, py in skipped_placeholder:
            f.write(f"{no}\t{w}\t{py}\n")
    print(f"报告已写入：{os.path.basename(report)}")


if __name__ == "__main__":
    main()
