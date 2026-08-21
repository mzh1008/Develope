# -*- coding: utf-8 -*-
"""
import_passage.py — 导入语篇材料到 passage_raw 表。

数据源：20260821：语篇导入材料整理.xlsx 的 Sheet1
列：序号 | 词条名 | 内容
映射：词条名 -> topic，内容 -> content

幂等：content 唯一约束，已存在的跳过。
"""
import os
import sys
import openpyxl

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from app import app, db
from models import Passage_Raw

XLSX = r"D:/projects/dialect_develop/20260715：参考数据/20260821：语篇导入材料整理.xlsx"


def main():
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb["Sheet1"]

    with app.app_context():
        # 已存在内容集合（幂等判断）
        existing = {p.content for p in Passage_Raw.query.all()}

        inserted = skipped = 0
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i == 0:          # 表头：序号 | 词条名 | 内容
                continue
            if row is None or len(row) < 3:
                continue
            seq, topic, content = row[0], row[1], row[2]
            topic = (topic or "").strip()
            content = (content or "").strip()
            if not topic or not content:
                continue
            if content in existing:
                skipped += 1
                continue
            db.session.add(Passage_Raw(
                topic=topic,
                content=content,
                contributor_id=1,
            ))
            existing.add(content)
            inserted += 1

        db.session.commit()
        print(f"本次插入: {inserted}, 跳过(已存在): {skipped}")
        print(f"passage_raw 当前行数: {Passage_Raw.query.count()}")
        for p in Passage_Raw.query.order_by(Passage_Raw.id).all():
            preview = p.content[:30].replace("\n", " ")
            print(f"  id={p.id} topic={p.topic!r} 内容预览: {preview}...")


if __name__ == "__main__":
    main()
