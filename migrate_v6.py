"""
=============================================================================
migrate_v6.py — user 表新增注册详细资料字段
=============================================================================
新增字段（全部 ALTER TABLE ADD COLUMN，可重复执行）：
  email / real_name / birth_month / native_place / native_place_detail /
  occupation / education / childhood_language / childhood_caregiver /
  lived_places / languages_spoken / profile_completed

运行前自动备份。运行：python migrate_v6.py
=============================================================================
"""

import os
import shutil
import sqlite3
from datetime import datetime

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dialect.db")

COLUMNS = [
    ("email", "VARCHAR(128) DEFAULT ''"),
    ("real_name", "VARCHAR(64) DEFAULT ''"),
    ("birth_month", "VARCHAR(16) DEFAULT ''"),
    ("native_place", "VARCHAR(128) DEFAULT ''"),
    ("native_place_detail", "VARCHAR(128) DEFAULT ''"),
    ("occupation", "VARCHAR(128) DEFAULT ''"),
    ("education", "VARCHAR(32) DEFAULT ''"),
    ("childhood_language", "VARCHAR(255) DEFAULT ''"),
    ("childhood_caregiver", "VARCHAR(128) DEFAULT ''"),
    ("lived_places", "TEXT DEFAULT ''"),
    ("languages_spoken", "TEXT DEFAULT ''"),
    ("profile_completed", "BOOLEAN DEFAULT 0"),
]


def main():
    if not os.path.exists(DB):
        print(f"未找到数据库文件: {DB}")
        return

    bak = DB + ".bak_v6_" + datetime.now().strftime("%Y%m%d%H%M%S")
    shutil.copy2(DB, bak)
    print(f"[1/2] 已备份 -> {os.path.basename(bak)}")

    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(user)")
    cols = {r[1] for r in cur.fetchall()}

    added = 0
    for name, ddl in COLUMNS:
        if name not in cols:
            cur.execute(f"ALTER TABLE user ADD COLUMN {name} {ddl}")
            print(f"    新增列 {name}")
            added += 1
        else:
            print(f"    {name} 已存在，跳过")

    conn.commit()
    conn.close()
    print(f"[2/2] 迁移完成，新增 {added} 列（共 {len(COLUMNS)} 项）。")


if __name__ == "__main__":
    main()
