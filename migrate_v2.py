"""
=============================================================================
migrate_v2.py — 展示库结构升级脚本（第一步）
=============================================================================
把旧版 dialect.db 迁移到新版"纯展示"结构：
  entry          去掉 status / reject_reason；上古音六项(摄等呼调韵纽)
                 → 精简为 纽(声纽) / 韵(韵部) 两项；中古音六项保留
  dialect_record 去掉 status / reject_reason
  user           不变

运行前会自动把旧库备份为 dialect.db.bak_时间戳，安全可回滚。
运行方式：python migrate_v2.py
=============================================================================
"""

import os
import shutil
import sqlite3
from datetime import datetime

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dialect.db")


def backup(db_path):
    """备份数据库文件，返回备份路径。"""
    bak = db_path + ".bak_" + datetime.now().strftime("%Y%m%d%H%M%S")
    shutil.copy2(db_path, bak)
    print(f"[1/4] 已备份旧库 -> {bak}")
    return bak


def has_table(cur, name):
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)
    )
    return cur.fetchone() is not None


def table_columns(cur, name):
    cur.execute(f"PRAGMA table_info({name})")
    return [r[1] for r in cur.fetchall()]


def rebuild(cur, table, new_sql, keep_cols, move_sql):
    """通用重建：建新表 -> 拷数据 -> 删旧表 -> 改名。"""
    cur.execute(new_sql)
    cur.execute(move_sql)
    cur.execute(f"DROP TABLE {table}")
    cur.execute(f"ALTER TABLE {table}_new RENAME TO {table}")
    print(f"[*] {table} 已重建，保留列: {', '.join(keep_cols)}")


def migrate_entry(cur):
    if not has_table(cur, "entry"):
        print("[2/4] 无 entry 表，跳过")
        return
    cols = table_columns(cur, "entry")
    if "status" not in cols and "old_she" not in cols:
        print("[2/4] entry 已是新结构，跳过")
        return
    rebuild(
        cur,
        "entry",
        """
        CREATE TABLE entry_new (
            id             INTEGER PRIMARY KEY,
            word           VARCHAR(512) NOT NULL,
            category       VARCHAR(20)  NOT NULL,
            old_niu        VARCHAR(32)  DEFAULT '',
            old_yun        VARCHAR(32)  DEFAULT '',
            mid_she        VARCHAR(32)  DEFAULT '',
            mid_deng       VARCHAR(16)  DEFAULT '',
            mid_hu         VARCHAR(16)  DEFAULT '',
            mid_diao       VARCHAR(16)  DEFAULT '',
            mid_yun        VARCHAR(32)  DEFAULT '',
            mid_niu        VARCHAR(32)  DEFAULT '',
            fanqie_shang   VARCHAR(16)  DEFAULT '',
            fanqie_xia     VARCHAR(16)  DEFAULT '',
            shengmu        VARCHAR(32)  DEFAULT '',
            yunmu          VARCHAR(32)  DEFAULT '',
            shengdiao      VARCHAR(8)   DEFAULT '',
            contributor_id INTEGER,
            created_at     DATETIME
        )
        """,
        ["id", "word", "category", "old_niu", "old_yun", "mid_she", "mid_deng",
         "mid_hu", "mid_diao", "mid_yun", "mid_niu", "fanqie_shang", "fanqie_xia",
         "shengmu", "yunmu", "shengdiao", "contributor_id", "created_at"],
        """
        INSERT INTO entry_new
            (id, word, category, old_niu, old_yun, mid_she, mid_deng, mid_hu,
             mid_diao, mid_yun, mid_niu, fanqie_shang, fanqie_xia, shengmu,
             yunmu, shengdiao, contributor_id, created_at)
        SELECT
            id, word, category, old_niu, old_yun, mid_she, mid_deng, mid_hu,
            mid_diao, mid_yun, mid_niu, fanqie_shang, fanqie_xia, shengmu,
            yunmu, shengdiao, contributor_id, created_at
        FROM entry
        """,
    )
    print("    上古音六项 -> 纽/韵两项；去掉 status / reject_reason")


def migrate_record(cur):
    if not has_table(cur, "dialect_record"):
        print("[3/4] 无 dialect_record 表，跳过")
        return
    cols = table_columns(cur, "dialect_record")
    if "status" not in cols:
        print("[3/4] dialect_record 已是新结构，跳过")
        return
    rebuild(
        cur,
        "dialect_record",
        """
        CREATE TABLE dialect_record_new (
            id             INTEGER PRIMARY KEY,
            entry_id       INTEGER NOT NULL,
            dialect_region VARCHAR(128) NOT NULL,
            ipa            VARCHAR(128) DEFAULT '',
            audio_file     VARCHAR(256) DEFAULT '',
            contributor_id INTEGER,
            created_at     DATETIME
        )
        """,
        ["id", "entry_id", "dialect_region", "ipa", "audio_file",
         "contributor_id", "created_at"],
        """
        INSERT INTO dialect_record_new
            (id, entry_id, dialect_region, ipa, audio_file,
             contributor_id, created_at)
        SELECT
            id, entry_id, dialect_region, ipa, audio_file,
            contributor_id, created_at
        FROM dialect_record
        """,
    )
    print("    去掉 status / reject_reason")


def main():
    if not os.path.exists(DB):
        print(f"未找到数据库文件: {DB}")
        return
    backup(DB)
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    try:
        migrate_entry(cur)
        migrate_record(cur)
        if has_table(cur, "user"):
            print("[4/4] user 表保持不变")
        else:
            print("[4/4] 无 user 表，跳过")
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"\n迁移失败，已回滚: {e}")
        print("原库备份仍在，可手工恢复。")
        raise
    finally:
        conn.close()
    print("\n迁移完成。新结构可直接被 models.py 使用。")


if __name__ == "__main__":
    main()
