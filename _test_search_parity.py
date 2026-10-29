# -*- coding: utf-8 -*-
r"""
_test_search_parity.py — 拼音检索 / 词条检索 点进单字后的展示一致性回归测试

用户 2026-10-16 报的 bug：通过拼音检索点进单字后，显示的样子和「按词条搜索」
搜同一个字的效果不一致。根因：entry_detail.html 把音韵地位（上古音/中古音/
反切）收在「查看音韵地位」<details> 折叠块里，而 search_results.html 的单字块
是平铺 chips。已修复为平铺 chips（字段与顺序完全一致）。

本测试守住这条：同一个字，两条路径的展示字段必须一致。
"""
import os
import re
import sys

sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from app import app  # noqa: E402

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


def chips_of(path):
    body = client.get(path).get_data(as_text=True)
    return re.findall(r'class="sr-chip"[^>]*>([^<]+)<', body)


def entry_id_of(path):
    body = client.get(path).get_data(as_text=True)
    m = re.search(r'href="/entry/(\d+)"', body)
    return m.group(1) if m else None


print("===== 1. 拼音检索结果页 → 单字链接 =====")
pid = entry_id_of("/search/pinyin?shengmu=d&yunmu=ing")
check("拼音结果页能取到单字详情链接", bool(pid), "entry_id=%s" % pid)

print("\n===== 2. 词条检索同一字 → 单字链接 =====")
eid = entry_id_of("/search/entry?keyword=%E4%B8%81")
check("词条结果页能取到单字详情链接", bool(eid), "entry_id=%s" % eid)
check("两条路径指向同一条目", pid == eid, "%s vs %s" % (pid, eid))

print("\n===== 3. 详情页 vs 词条搜索结果：音韵地位字段一致 =====")
sr = chips_of("/search/entry?keyword=%E4%B8%81")
dt = chips_of("/entry/%s" % eid)
print("     词条搜索结果:", sr)
print("     详情页      :", dt)
check("chips 字段与顺序完全一致", sr == dt, "%s vs %s" % (sr, dt))

print("\n===== 4. 详情页不得再把音韵地位藏进折叠块 =====")
body = client.get("/entry/%s" % eid).get_data(as_text=True)
check("无 <details> 折叠", "<details" not in body)
check("无「查看音韵地位」提示", "查看音韵地位" not in body)

print("\n===== 5. 详情页仍显示基本信息 =====")
# 2026-10-16 起详情页与搜索结果页共用卡片：拼音是大字上方的小字（无「拼音：」前缀），
# 声母/韵母/声调带标签，音韵地位是四片 chips。
check("含拼音小字（sr-word-pinyin）", 'class="sr-word-pinyin"' in body)
for label in ["声母：", "韵母：", "声调："]:
    check("含「%s」" % label, label in body)
for chip in ["上古音：", "反切上字：", "中古音：", "反切下字："]:
    check("含 chips「%s」" % chip, chip in body)

print("\n===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
sys.exit(0 if ok else 1)
