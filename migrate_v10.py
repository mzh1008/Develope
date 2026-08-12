"""
migrate_v10.py — sentence_raw 去掉 pinyin / pinyin_trans 列

背景：句子不使用拼音（与单字/短语格式不同），表结构删除两个拼音列；
      唯一约束由 (word, pinyin) 改为 word 唯一。

执行步骤：
  1. 备份 dialect.db -> dialect.db.bak_v10_<时间戳>
  2. 重建 sentence_raw 表（按新模型，仅保留 word 等字段）
  3. 数据迁移（当前 sentence_raw 为 0 行，无数据成本；有数据则逐列搬运）
  4. 校验新表结构与数据

运行：/d/Anaconda/envs/Dialect/python.exe migrate_v10.py
"""
import os
import shutil
import sqlite3
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "dialect.db")


def backup():
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    bak = f"{DB}.bak_v10_{ts}"
    shutil.copy2(DB, bak)
    print(f"[1/4] 已备份 -> {os.path.basename(bak)}")
    return bak


def migrate():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    # 记录旧数据（若有）
    cur.execute("SELECT id, word, contributor_id, updated_by, updated_at, created_at FROM sentence_raw")
    rows = cur.fetchall()
    print(f"[2/4] 旧表待迁移数据 {len(rows)} 行")

    # 重建表
    cur.execute("DROP TABLE sentence_raw")
    cur.execute(
        """
        CREATE TABLE sentence_raw (
            id INTEGER NOT NULL,
            word VARCHAR(512) NOT NULL,
            contributor_id INTEGER,
            updated_by INTEGER,
            updated_at DATETIME,
            created_at DATETIME,
            PRIMARY KEY (id),
            CONSTRAINT uq_sentence_raw_word UNIQUE (word),
            FOREIGN KEY(contributor_id) REFERENCES user (id)
        )
        """
    )

    # 插回数据
    if rows:
        cur.executemany(
            "INSERT INTO sentence_raw (id, word, contributor_id, updated_by, updated_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )

    conn.commit()

    # 校验
    cur.execute("PRAGMA table_info(sentence_raw)")
    cols = [r[1] for r in cur.fetchall()]
    cur.execute("SELECT COUNT(*) FROM sentence_raw")
    n = cur.fetchone()[0]
    cur.execute("SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name='sentence_raw'")
    print(f"[3/4] 新表列: {cols} | 数据 {n} 行")
    print(f"[4/4] 索引: {[r[0] for r in cur.fetchall()]}")
    conn.close()


if __name__ == "__main__":
    backup()
    migrate()
    print("完成")
