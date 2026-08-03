"""
=============================================================================
migrate_v4.py — 三个库新增"完整拼音"字段（pinyin）
=============================================================================
用户需求：除了声母/韵母/声调三字段外，单独一列存完整拼音（如 wǒ）。

改动表：
  dialect.db        entry          + pinyin VARCHAR(128)
  dialect_apply.db  add_request    + pinyin VARCHAR(128)
  dialect_modify.db modify_request + pinyin VARCHAR(128)

运行前自动备份三个库，安全可回滚。运行：python migrate_v4.py
=============================================================================
"""

import os
import shutil
import sqlite3
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))

# (数据库文件名, 表名)
TARGETS = [
    ("dialect.db", "entry"),
    ("dialect_apply.db", "add_request"),
    ("dialect_modify.db", "modify_request"),
]


def main():
    for db_name, table in TARGETS:
        path = os.path.join(BASE, db_name)
        if not os.path.exists(path):
            print(f"跳过 {db_name}（不存在）")
            continue

        bak = path + ".bak_v4_" + datetime.now().strftime("%Y%m%d%H%M%S")
        shutil.copy2(path, bak)
        print(f"[备份] {db_name} -> {os.path.basename(bak)}")

        conn = sqlite3.connect(path)
        cur = conn.cursor()
        cur.execute(f"PRAGMA table_info({table})")
        cols = [r[1] for r in cur.fetchall()]

        if "pinyin" not in cols:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN pinyin VARCHAR(128) DEFAULT ''")
            print(f"  {db_name}.{table} 新增列 pinyin")
        else:
            print(f"  {db_name}.{table} 已有 pinyin，跳过")

        conn.commit()
        conn.close()

    print("迁移完成。三个库均已支持完整拼音字段。")


if __name__ == "__main__":
    main()
