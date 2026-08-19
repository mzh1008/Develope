"""
migrate_v11.py — entry 表新增古音声母/韵母两列

为导入《D3 古今字音对照手册》做准备：
  entry 新增 gu_shengmu（古音声母）、gu_yunmu（古音韵母）。

注意：本次不重建表、不删数据，只 ALTER TABLE ADD COLUMN，
风险极低；仍然先备份。

运行：/d/Anaconda/envs/Dialect/python.exe migrate_v11.py
"""
import os
import shutil
import sqlite3
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "dialect.db")


def main():
    # 1. 备份
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    bak = f"{DB}.bak_v11_{ts}"
    shutil.copy2(DB, bak)
    print(f"[1/3] 已备份 -> {os.path.basename(bak)}")

    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    # 2. 检查列是否已存在（幂等）
    cur.execute("PRAGMA table_info(entry)")
    cols = [r[1] for r in cur.fetchall()]
    added = []
    for col, ddl in [
        ("gu_shengmu", "gu_shengmu VARCHAR(32) DEFAULT ''"),
        ("gu_yunmu", "gu_yunmu VARCHAR(32) DEFAULT ''"),
    ]:
        if col not in cols:
            cur.execute(f"ALTER TABLE entry ADD COLUMN {ddl}")
            added.append(col)
        else:
            print(f"    {col} 已存在，跳过")

    conn.commit()
    print(f"[2/3] 新增列: {added}")

    # 3. 验证
    cur.execute("PRAGMA table_info(entry)")
    cols = [r[1] for r in cur.fetchall()]
    cur.execute("SELECT COUNT(*) FROM entry")
    n = cur.fetchone()[0]
    print(f"[3/3] entry 列: {cols}")
    print(f"      entry 行数: {n}")
    conn.close()
    print("完成")


if __name__ == "__main__":
    main()
