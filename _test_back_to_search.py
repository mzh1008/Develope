# -*- coding: utf-8 -*-
r"""
_test_back_to_search.py — 「返回搜索」跳转逻辑

用户 2026-10-16 要求：在词条详情页（从拼音检索点进来）点「返回搜索」，
应回到刚才的拼音检索结果页，而不是跳到词条搜索表单。

规则（app.py: _back_to_search_url）：
  · 来路是同源、且路径以 /search 开头 → 用来路（保留 query，如 ?shengmu=w&yunmu=o）
  · 其它（无来路 / 外站 / 非搜索页如 /entry/<id>/edit）→ 回退到词条搜索表单
"""
import html
import os
import re
import sys

sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from app import app  # noqa: E402

# 测试客户端默认主机是 localhost，来路要用同主机才能过同源校验
HOST = "http://localhost"

client = app.test_client()
with client.session_transaction() as s:
    s["_user_id"] = "1"
    s["_fresh"] = True

ok = True


def check(name, cond, detail=""):
    global ok
    print("  [%s] %s%s" % ("PASS" if cond else "FAIL", name, (" — " + detail) if detail else ""))
    if not cond:
        ok = False


def back_href(referer=None):
    headers = {"Referer": referer} if referer else {}
    body = client.get("/entry/2571", headers=headers).get_data(as_text=True)
    m = re.search(r'<a href="([^"]*)" class="header-btn header-btn--light">返回搜索</a>', body)
    return html.unescape(m.group(1)) if m else None


print("===== 1. 从拼音检索结果点进来 → 回到拼音检索结果页 =====")
href = back_href("/search/pinyin?shengmu=w&yunmu=o")
print("     目标:", href)
check("回到 /search/pinyin?shengmu=w&yunmu=o", href == "/search/pinyin?shengmu=w&yunmu=o", str(href))

print("\n===== 2. 从词条检索结果点进来 → 回到那一页 =====")
href = back_href("/search/entry?keyword=%E6%88%91&category=single_char&page=2")
print("     目标:", href)
check("回到 /search/entry?...&page=2",
      href == "/search/entry?keyword=%E6%88%91&category=single_char&page=2", str(href))

print("\n===== 3. 从搜索表单点进来 → 回到搜索表单（保留 mode）=====")
href = back_href("/search?mode=pinyin")
print("     目标:", href)
check("回到 /search?mode=pinyin", href == "/search?mode=pinyin", str(href))

print("\n===== 4. 无来路（直接打开/书签）→ 回退到词条搜索表单 =====")
href = back_href(None)
print("     目标:", href)
check("回退到 /search?mode=entry&keyword=...&category=single_char",
      href.startswith("/search?mode=entry") and "keyword=" in href, str(href))

print("\n===== 5. 外站来路 → 回退（防开放重定向）=====")
href = back_href("https://evil.example.com/phish")
print("     目标:", href)
check("不用外站地址", href.startswith("/search?mode=entry"), str(href))

print("\n===== 6. 非搜索页来路（如编辑表单）→ 回退 =====")
href = back_href("/entry/2571/edit")
print("     目标:", href)
check("不回到 /entry/.../edit", href.startswith("/search?mode=entry"), str(href))

print("\n===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
sys.exit(0 if ok else 1)
