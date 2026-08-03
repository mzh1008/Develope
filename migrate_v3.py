"""
=============================================================================
migrate_v3.py — 展示库 entry 表新增"最后修改人"字段
=============================================================================
给 entry 表增加两列：
  updated_by  INTEGER   最后修改人 id（对应 user 表）
  updated_at  DATETIME  最后修改时间

运行前自动备份，安全可回滚。运行：python migrate_v3.py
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

    bak = DB + ".bak_v3_" + datetime.now().strftime("%Y%m%d%H%M%S")
    shutil.copy2(DB, bak)
    print(f"[1/2] 已备份 -> {bak}")

    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(entry)")
    cols = [r[1] for r in cur.fetchall()]

    if "updated_by" not in cols:
        cur.execute("ALTER TABLE entry ADD COLUMN updated_by INTEGER")
        print("    新增列 updated_by")
    else:
        print("    updated_by 已存在，跳过")

    if "updated_at" not in cols:
        cur.execute("ALTER TABLE entry ADD COLUMN updated_at DATETIME")
        print("    新增列 updated_at")
    else:
        print("    updated_at 已存在，跳过")

    conn.commit()
    conn.close()
    print("[2/2] 迁移完成。entry 表现在包含最后修改人/时间字段。")


if __name__ == "__main__":
    main()
