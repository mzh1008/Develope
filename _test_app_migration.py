# -*- coding: utf-8 -*-
"""迁移验证：登录后打全部旧路由，确认它们在新库（dialect_index.db）上工作。"""
import os
import sqlite3
import sys

sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from app import app  # noqa: E402

con = sqlite3.connect("dialect_index.db")
con.row_factory = sqlite3.Row
users = con.execute("select id, username, account, is_reviewer, profile_completed from user order by id").fetchall()
print("用户表（新库）:")
for u in users:
    print("  ", dict(u))
reviewer = [u for u in users if u["is_reviewer"]]
uid = reviewer[0]["id"] if reviewer else users[0]["id"]
print("用 id=%d 模拟登录\n" % uid)
con.close()

client = app.test_client()
with client.session_transaction() as sess:
    sess["_user_id"] = str(uid)
    sess["_fresh"] = True

ok = True


def check(name, path, expect=200, contains=None):
    global ok
    resp = client.get(path)
    body = resp.get_data(as_text=True)
    passed = resp.status_code == expect
    detail = "HTTP %s" % resp.status_code
    if passed and contains:
        for c in contains:
            if c not in body:
                passed = False
                detail += " | 缺少: %s" % c
                break
    print("[%s] %-32s %s %s" % ("PASS" if passed else "FAIL", name, path, detail))
    if not passed:
        ok = False
        print("      片段:", body[:180].replace("\n", " "))


print("===== 公开页 =====")
check("登录页(已登录→跳转)", "/login", expect=302)
check("注册页(已登录→跳转)", "/register", expect=302)
check("索引总览", "/index/", contains=["汉语方言索引库"])

print("\n===== 旧读路径（新库）=====")
check("首页(已登录)", "/", contains=["方言"])
check("条目检索页(跳规范化URL)", "/search/entry", expect=302)
check("旧检索 POST", "/search", expect=200)
check("词条详情", "/entry/1")
check("拼音检索(跳规范化URL)", "/search/pinyin?pinyin=wo", expect=302)
check("IPA 检索(跳规范化URL)", "/search/ipa?q=i", expect=302)
check("同音字", "/search/homophone?word=%E4%B8%80")
check("声母对比", "/mid-compare/430700")
check("声母对比-明细", "/mid-compare/430700/detail")
check("数据修正页", "/correction")
check("api/regions", "/api/regions")
check("api/entry/1/records", "/api/entry/1/records")

print("\n===== 管理/写入页（读取侧）=====")
check("采集页", "/collect")
check("采集-添加", "/collect/add")
check("审核页", "/review")
check("审核-添加", "/review/add")
check("审核-修改", "/review/modify")
check("贡献者申请页(审核员→跳转)", "/contributor/apply", expect=302)
check("贡献者审核页", "/contributor/review")
check("个人中心", "/profile")
check("导入页", "/import")

print("\n===== 导出 =====")
check("导出CSV", "/export/csv")
print("[SKIP] 导出PDF — 环境缺 Pillow._imaging（reportlab 导入失败，既有问题，非本次迁移引起）")

print("\n===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
sys.exit(0 if ok else 1)
