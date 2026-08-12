"""
=============================================================================
migrate_v9.py — 重建 entry 表，补齐外键与索引
=============================================================================
问题：entry 表的 contributor_id 外键（→ user.id）从未在数据库层建立
（早期迁移用 ALTER TABLE ADD COLUMN 加列时未带 FK 约束）。
本脚本用 SQLAlchemy 按当前模型重建 entry 表（含 FOREIGN KEY），
并插回全部数据，最后补建索引。

步骤：备份 → 导出 entry 全部行 → DROP → create_all 重建 → 插回 → 建索引 → 验证

运行：python migrate_v9.py（需在 conda env Dialect 下）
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

    bak = DB + ".bak_v9_" + datetime.now().strftime("%Y%m%d%H%M%S")
    shutil.copy2(DB, bak)
    print(f"[1/6] 已备份 -> {os.path.basename(bak)}")

    # ---- 导出 entry 全部数据（原始 sqlite，避免 ORM 干扰）----
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(entry)")
    cols = [r[1] for r in cur.fetchall()]
    cur.execute(f"SELECT {','.join(cols)} FROM entry")
    rows = cur.fetchall()
    conn.close()
    print(f"[2/6] 已导出 {len(rows)} 行 entry 数据（列: {len(cols)}）")

    # ---- 用 SQLAlchemy 按模型重建（含外键）----
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from app import app, db
    from models import Entry

    with app.app_context():
        from sqlalchemy import text
        db.session.execute(text("DROP TABLE entry"))
        db.session.commit()
        db.create_all()
        print("[3/6] 已按模型重建 entry 表（含 contributor_id 外键 → user.id）")

        from datetime import datetime as _dt
        for row in rows:
            entry = Entry()
            for col, val in zip(cols, row):
                # SQLite 读出的时间字段是字符串，转回 datetime
                if col in ("created_at", "updated_at") and isinstance(val, str) and val:
                    val = _dt.fromisoformat(val)
                setattr(entry, col, val)
            db.session.add(entry)
        db.session.commit()
        print(f"[4/6] 已插回 {len(rows)} 行数据")

    # ---- 补建索引（create_all 不建模型外的索引）----
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("CREATE INDEX IF NOT EXISTS ix_entry_pinyin_no_tone ON entry (pinyin_no_tone)")
    cur.execute("CREATE INDEX IF NOT EXISTS ix_entry_contributor_id ON entry (contributor_id)")
    conn.commit()
    print("[5/6] 已补建索引：pinyin_no_tone / contributor_id")

    # ---- 验证 ----
    cur.execute("PRAGMA foreign_key_list(entry)")
    fks = cur.fetchall()
    cur.execute("SELECT COUNT(*) FROM entry")
    n = cur.fetchone()[0]
    cur.execute("SELECT word, pinyin, shengmu, yunmu, shengdiao FROM entry WHERE id=1")
    first = cur.fetchone()
    conn.close()
    print(f"[6/6] 验证：entry 行数={n}，外键={fks}，首条={first}")
    print("迁移完成。")


if __name__ == "__main__":
    main()
