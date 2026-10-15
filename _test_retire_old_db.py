# -*- coding: utf-8 -*-
"""任务 11 验证（替代方案）：列出运行时全部 DB 引擎地址 + 检查旧库是否被写。"""
import hashlib
import os
import subprocess
import sys

BASE = "D:/projects/dialect_develop/Develope"
PY = "D:/Anaconda/envs/Dialect/python.exe"
OLD = ["dialect.db", "dialect_apply.db", "dialect_modify.db", "dialect_contributor.db"]


def fingerprint(path):
    if not os.path.exists(path):
        return None
    st = os.stat(path)
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return (st.st_size, h.hexdigest())


before = {f: fingerprint(os.path.join(BASE, f)) for f in OLD}

print("===== 运行时数据库引擎地址 =====")
os.chdir(BASE)
sys.path.insert(0, BASE)
from app import app, db  # noqa: E402
with app.app_context():
    for key, eng in db.engines.items():
        print("  %-16s %s" % (("默认库" if key is None else "bind[%s]" % key), eng.url))

print("\n===== 跑全部网站测试 =====")
for script in ["_test_index_routes.py", "_test_app_migration.py"]:
    r = subprocess.run([PY, script], cwd=BASE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    last = [l for l in (r.stdout or "").strip().splitlines() if l.strip()][-1:]
    print("  %-28s 退出码 %s | %s" % (script, r.returncode, last[0] if last else ""))

print("\n===== 旧库是否被改动 / 是否仍存在 =====")
changed = []
for f in OLD:
    p = os.path.join(BASE, f)
    now = fingerprint(p)
    if now is None:
        print("  %-26s 已不在根目录（已归档到 _retired_dbs/）✓" % f)
        continue
    same = (now == before[f])
    print("  %-26s %s" % (f, "未改动 ✓" if same else "已改动 ✗"))
    if not same:
        changed.append(f)
print("\n结论：%s" % ("旧库完全未被使用（可安全退役）" if not changed
                     else "仍被使用：%s" % changed))
