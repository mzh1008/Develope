# -*- coding: utf-8 -*-
"""模拟实验：把默认库（dialect.db）换成一个空文件，看网站各路还能不能跑。
不触碰真实 dialect.db，只在同目录建一个空的 _empty_test.db 做靶子。
"""
import os
import sys

TEST_DB = "D:/projects/dialect_develop/Develope/_empty_test.db"
if os.path.exists(TEST_DB):
    os.remove(TEST_DB)

os.environ["DATABASE_URL"] = "sqlite:///" + TEST_DB   # Config 支持环境变量覆盖
sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from app import app  # noqa: E402  (import 时 init_db 会在空文件里建表)

client = app.test_client()

ROUTES = [
    ("GET", "/login", "登录页"),
    ("GET", "/", "首页(未登录→跳登录)"),
    ("GET", "/index/", "【新】索引总览"),
    ("GET", "/index/region/422827", "【新】点位页"),
    ("GET", "/index/search?q=%E4%B8%80&type=word", "【新】检索"),
    ("GET", "/index/entry/ZI-422827-000002", "【新】编号详情"),
    ("GET", "/index/corpus/passage", "【新】长篇语料"),
    ("GET", "/search", "旧-查询页"),
    ("GET", "/search/entry?keyword=%E4%B8%80", "旧-条目搜索"),
    ("GET", "/search/pinyin", "旧-拼音检索"),
    ("GET", "/search/ipa", "旧-IPA检索"),
    ("GET", "/entry/102", "旧-词条详情"),
    ("GET", "/collect", "旧-采集页"),
    ("GET", "/review", "旧-审核后台"),
    ("GET", "/api/regions", "旧-地区API"),
    ("GET", "/mid-compare/%E6%B9%96%E5%8C%97%E7%9C%81%E5%B8%B8%E5%BE%B7%E5%B8%82", "旧-声母对比表"),
    ("GET", "/correction", "旧-数据修正"),
]

print("%-28s %-8s %s" % ("路由", "状态", "判断"))
print("-" * 72)
broken = []
for method, path, label in ROUTES:
    try:
        resp = client.get(path)
        code = resp.status_code
        if code >= 500:
            verdict = "❌ 500 崩"
            broken.append(label)
        elif code in (301, 302):
            verdict = "↩️ 跳转(需登录/空数据)"
        elif code == 200:
            verdict = "✅ 200"
        else:
            verdict = "HTTP %d" % code
    except Exception as e:
        code = "异常"
        verdict = "❌ %s" % type(e).__name__
        broken.append(label)
    print("%-28s %-8s %s" % (label, code, verdict))

print()
print("结论：%d 个旧路由直接依赖 dialect.db 数据" % len(broken))

# 登录模拟：旧库用户还能不能登入
resp = client.post("/login", data={"account": "mzh", "password": "x"}, follow_redirects=False)
print("旧库账号登录(空库模拟): HTTP %s（真实库中 mzh 可登，空库必失败）" % resp.status_code)

os.path.exists(TEST_DB) and os.remove(TEST_DB)
print("（靶子空库已清理，真实 dialect.db 未动）")
