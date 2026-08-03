"""
=============================================================================
migrate_v5.py — entry 表加 (word, pinyin) 唯一索引
=============================================================================
多音字保留原则：同一字（word）可以有多个拼音，每个拼音一条记录，
(word, pinyin) 组合唯一。

运行前自动备份，并检查现有数据是否有重复组合。
运行：python migrate_v5.py
=============================================================================
"""

import os
import shutil
import sqlite3
from datetime import datetime

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dialect.db")


def main():
    if not os.path.exists(DB):
        print(f"未找到数据库文件: {DB}")
        return

    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    # 1. 检查现有数据是否有 (word, pinyin) 重复
    cur.execute(
        "SELECT word, pinyin, COUNT(*) FROM entry "
        "GROUP BY word, pinyin HAVING COUNT(*) > 1"
    )
    dups = cur.fetchall()
    if dups:
        print(f"发现 {len(dups)} 组 (word, pinyin) 重复，需先处理：")
        for w, p, c in dups[:20]:
            print(f"  {w!r} / {p!r} x{c}")
        conn.close()
        return

    # 2. 备份
    bak = DB + ".bak_v5_" + datetime.now().strftime("%Y%m%d%H%M%S")
    shutil.copy2(DB, bak)
    print(f"[1/3] 已备份 -> {os.path.basename(bak)}")

    # 3. 建唯一索引
    cur.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_entry_word_pinyin "
        "ON entry (word, pinyin)"
    )
    conn.commit()
    conn.close()
    print("[2/3] 已创建唯一索引 uq_entry_word_pinyin (word, pinyin)")
    print("[3/3] 迁移完成。多音字将按 (word, pinyin) 唯一保留。")


if __name__ == "__main__":
    main()
