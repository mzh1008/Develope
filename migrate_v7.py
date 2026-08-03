"""
=============================================================================
migrate_v7.py — entry 表新增 pinyin_no_tone 冗余列（按拼音检索优化）
=============================================================================
1. 新增列 pinyin_no_tone VARCHAR(128)（去声调拼音，如 wǒ -> wo）
2. 回填现有数据（遍历 entry 用 strip_tone 转换）
3. 创建索引加速"按拼音检索"

运行前自动备份。运行：python migrate_v7.py
=============================================================================
"""

import os
import shutil
import sqlite3
from datetime import datetime

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dialect.db")

TONE_MAP = {
    "ā": "a", "á": "a", "ǎ": "a", "à": "a",
    "ē": "e", "é": "e", "ě": "e", "è": "e",
    "ī": "i", "í": "i", "ǐ": "i", "ì": "i",
    "ō": "o", "ó": "o", "ǒ": "o", "ò": "o",
    "ū": "u", "ú": "u", "ǔ": "u", "ù": "u",
    "ǖ": "ü", "ǘ": "ü", "ǚ": "ü", "ǜ": "ü",
    "ń": "n", "ň": "n", "ḿ": "m",
}


def strip_tone(py):
    return "".join(TONE_MAP.get(ch, ch) for ch in (py or ""))


def main():
    if not os.path.exists(DB):
        print(f"未找到数据库文件: {DB}")
        return

    bak = DB + ".bak_v7_" + datetime.now().strftime("%Y%m%d%H%M%S")
    shutil.copy2(DB, bak)
    print(f"[1/4] 已备份 -> {os.path.basename(bak)}")

    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(entry)")
    cols = {r[1] for r in cur.fetchall()}

    if "pinyin_no_tone" not in cols:
        cur.execute("ALTER TABLE entry ADD COLUMN pinyin_no_tone VARCHAR(128) DEFAULT ''")
        print("[2/4] 新增列 pinyin_no_tone")

    # 回填
    cur.execute("SELECT id, pinyin FROM entry")
    rows = cur.fetchall()
    updated = 0
    for eid, py in rows:
        no_tone = strip_tone(py)
        if no_tone != py:
            cur.execute("UPDATE entry SET pinyin_no_tone = ? WHERE id = ?", (no_tone, eid))
            updated += 1
    print(f"[3/4] 回填完成：{updated}/{len(rows)} 条记录更新（含声调符号的拼音）")

    # 索引
    cur.execute(
        "CREATE INDEX IF NOT EXISTS ix_entry_pinyin_no_tone ON entry (pinyin_no_tone)"
    )
    conn.commit()
    conn.close()
    print("[4/4] 已创建索引 ix_entry_pinyin_no_tone，迁移完成。")


if __name__ == "__main__":
    main()
