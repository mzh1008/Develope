# -*- coding: utf-8 -*-
"""
migrate_v12.py — 新增 passage_raw 表（长篇语料）。

Passage_Raw 模型已在 models.py 定义，本脚本在 dialect.db 中补建该表
（db.create_all() 只创建缺失表，不影响已有数据）。
"""
import os
import shutil
import sys
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from app import app, db
from models import Passage_Raw

# 备份
bak = f"dialect.db.bak_v12_{datetime.now().strftime('%Y%m%d%H%M%S')}"
shutil.copy("dialect.db", bak)
print(f"已备份: {bak}")

with app.app_context():
    db.create_all()
    # 验证表已存在
    from sqlalchemy import inspect
    tables = inspect(db.engine).get_table_names()
    print("dialect.db 表:", tables)
    print("passage_raw 存在:", "passage_raw" in tables)
    print("passage_raw 当前行数:", Passage_Raw.query.count())
