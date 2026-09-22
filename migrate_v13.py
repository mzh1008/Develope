# -*- coding: utf-8 -*-
"""
migrate_v13.py — 为 dialect_record 表新增 IPA 拆分字段。

新增三列（配合 ipa 使用，来自 ipas/ 记音表的 声 / 韵 / 调 三列）：
  ipa_sheng  IPA-声母（零声母记 ø）
  ipa_yun    IPA-韵母
  ipa_diao   IPA-声调（调值，如 55）

零声母约定：ipa_sheng = 'ø' 表示没有声母；完整 ipa 字段不写 ø。
"""
import os
import shutil
import sqlite3
import sys
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE_DIR, "dialect.db")

bak = f"dialect.db.bak_v13_{datetime.now().strftime('%Y%m%d%H%M%S')}"
shutil.copy(DB, os.path.join(BASE_DIR, bak))
print(f"已备份: {bak}")

conn = sqlite3.connect(DB)
cur = conn.cursor()
cur.execute("PRAGMA table_info(dialect_record)")
existing = {r[1] for r in cur.fetchall()}
print("现有列:", sorted(existing))

new_cols = [
    ("ipa_sheng", "VARCHAR(32) DEFAULT ''"),
    ("ipa_yun", "VARCHAR(32) DEFAULT ''"),
    ("ipa_diao", "VARCHAR(16) DEFAULT ''"),
]
for name, decl in new_cols:
    if name in existing:
        print(f"  跳过（已存在）: {name}")
        continue
    cur.execute(f"ALTER TABLE dialect_record ADD COLUMN {name} {decl}")
    print(f"  已新增: {name} {decl}")

conn.commit()
cur.execute("PRAGMA table_info(dialect_record)")
cols = [r[1] for r in cur.fetchall()]
print("\n迁移后列:", cols)
for c in ["ipa", "ipa_sheng", "ipa_yun", "ipa_diao"]:
    print(f"  {c} 存在: {c in cols}")
conn.close()
