"""
=============================================================================
migrate_v8.py — 三表平级 + 方言记录多态化
=============================================================================
1. dialect_record 重建表：
   entry_id → target_id（多态，指向 entry/phrase_raw/sentence_raw 任一表）
   新增 category 列（single_char/phrase/sentence，旧数据全部置 single_char）
2. entry 表删除 category 列（现全部是单字）
3. phrase_raw：phrase 列改名 word
4. sentence_raw：sentence 列改名 word

运行前自动备份。运行：python migrate_v8.py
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

    bak = DB + ".bak_v8_" + datetime.now().strftime("%Y%m%d%H%M%S")
    shutil.copy2(DB, bak)
    print(f"[1/5] 已备份 -> {os.path.basename(bak)}")

    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    conn.execute("PRAGMA foreign_keys = OFF")  # 重建表期间关闭外键检查

    # ---- 1. dialect_record 重建（entry_id → target_id + category）----
    cur.execute("PRAGMA table_info(dialect_record)")
    cols = {r[1] for r in cur.fetchall()}
    if "target_id" not in cols:
        cur.execute(
            """CREATE TABLE dialect_record_new (
                id INTEGER PRIMARY KEY,
                target_id INTEGER NOT NULL,
                category VARCHAR(20) DEFAULT 'single_char',
                dialect_region VARCHAR(128) NOT NULL,
                ipa VARCHAR(128) DEFAULT '',
                audio_file VARCHAR(256) DEFAULT '',
                contributor_id INTEGER,
                created_at DATETIME
            )"""
        )
        cur.execute(
            """INSERT INTO dialect_record_new
               (id, target_id, category, dialect_region, ipa, audio_file, contributor_id, created_at)
               SELECT id, entry_id, 'single_char', dialect_region, ipa, audio_file, contributor_id, created_at
               FROM dialect_record"""
        )
        cur.execute("DROP TABLE dialect_record")
        cur.execute("ALTER TABLE dialect_record_new RENAME TO dialect_record")
        print("[2/5] dialect_record 重建：entry_id → target_id，新增 category=single_char")

    # ---- 2. entry 删 category 列 ----
    cur.execute("PRAGMA table_info(entry)")
    cols = {r[1] for r in cur.fetchall()}
    if "category" in cols:
        # 校验无异常类型数据
        cur.execute("SELECT COUNT(*) FROM entry")
        total = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM entry WHERE category != 'single_char'")
        other = cur.fetchone()[0]
        if other:
            print(f"!! 警告：entry 有 {other} 条非单字数据，不删除 category 列")
        else:
            cur.execute("ALTER TABLE entry DROP COLUMN category")
            print(f"[3/5] entry 删除 category 列（{total} 条全为单字）")

    # ---- 3. phrase_raw 列改名 ----
    cur.execute("PRAGMA table_info(phrase_raw)")
    cols = {r[1] for r in cur.fetchall()}
    if "phrase" in cols and "word" not in cols:
        cur.execute("ALTER TABLE phrase_raw RENAME COLUMN phrase TO word")
        print("[4/5] phrase_raw: phrase → word")

    # ---- 4. sentence_raw 列改名 ----
    cur.execute("PRAGMA table_info(sentence_raw)")
    cols = {r[1] for r in cur.fetchall()}
    if "sentence" in cols and "word" not in cols:
        cur.execute("ALTER TABLE sentence_raw RENAME COLUMN sentence TO word")
        print("[5/5] sentence_raw: sentence → word")

    conn.commit()
    conn.close()
    print("迁移完成。")


if __name__ == "__main__":
    main()
