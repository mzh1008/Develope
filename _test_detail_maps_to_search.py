# -*- coding: utf-8 -*-
r"""
_test_detail_maps_to_search.py — 详情页映射成搜索结果那套（且搜索结果页不许乱改）

用户 2026-10-16 要求：
  ① 词条详情页直接映射成搜索结果那套展示（image#1 → image#2 的样子）；
  ② 搜索结果页本身不许改（上一轮我顺手改了搜索页，被明确驳回）。
  ③ 2026-10-17 用户又明确要求改搜索结果页的长篇语料行为（空关键词列出全部、
     点篇名看内容）——所以护栏从「整个文件不许动」精确为
     「单字结果渲染不许动」，长篇语料块允许按用户需求改。

本测试三条主线：
  A.【护栏】search_results.html 的「单字（词条）结果块」必须与 git HEAD 一致；
     内联脚本 / 内联卡片不许被抽走；长篇语料块按 10-17 需求允许改动。
  B.【映射】详情页与搜索结果页的共用部分（大字卡 / 声韵调 / 音韵地位 chips /
     方言点分组网格）必须一致；详情页可另带审核员入口。
  C.【长篇语料】空关键词列出全部、点篇名展开内容（10-17 新需求）。
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from app import app  # noqa: E402

client = app.test_client()
with client.session_transaction() as s:
    s["_user_id"] = "1"
    s["_fresh"] = True

ok = True
BASE = "D:/projects/dialect_develop/Develope"


def check(name, cond, detail=""):
    global ok
    print("  [%s] %s%s" % ("PASS" if cond else "FAIL", name, (" — " + detail) if detail else ""))
    if not cond:
        ok = False


def norm(html):
    return re.sub(r"\s+", " ", html).strip()


def unlink_word(html):
    """把搜索结果卡片里的「大字链接」还原成纯文本，便于与详情页逐字比对。

    详情页不该链到自己（detail_page=true → <span>），这是唯一有意保留的差异。
    """
    return re.sub(r'<a class="sr-word" href="/entry/\d+" title="查看词条详情">(.*?)</a>',
                  r'<span class="sr-word">\1</span>', html)


def block(body, cls):
    m = re.search(r'<div class="%s">.*?</div>' % cls, body, re.S)
    return norm(m.group(0)) if m else ""


def groups_of(body):
    gs = re.findall(r'<div class="sr-group">.*?</button>\s*<div class="sr-group-body".*?</div>\s*</div>',
                    body, re.S)
    return [norm(g) for g in gs]


def entry_block(html):
    """抽取模板里「词条（单字等）」结果块（{% else %} 分支）"""
    m = re.search(r'<!-- =+ 词条（单字等） =+ -->.*?{% endif %}', html, re.S)
    return norm(m.group(0)) if m else ""


print("===== A. 护栏：单字结果渲染不许被改（长篇语料块允许按 10-17 需求改）=====")
head_src = subprocess.run(["git", "show", "HEAD:templates/search_results.html"],
                          cwd=BASE, capture_output=True, text=True).stdout
cur_src = open("templates/search_results.html", encoding="utf-8").read()
check("HEAD 版本可取到", bool(head_src), "%d 字节" % len(head_src))
check("单字结果块与 git HEAD 逐字一致", entry_block(head_src) == entry_block(cur_src),
      "HEAD %d 字 / 当前 %d 字" % (len(entry_block(head_src)), len(entry_block(cur_src))))
check("搜索页仍用内联脚本（未被换成外部文件）",
      "js/sr_common.js" not in cur_src)
check("搜索页单字卡片仍是内联 markup（未改成 include）",
      "_sr_entry_card" not in cur_src)
# 长篇语料块按用户需求可以改，但改动必须限于 long_text 相关（不含审核员入口等）
check("长篇语料块未掺入审核员入口",
      "编辑<br>词条" not in cur_src and "删除<br>词条" not in cur_src)

print("\n===== B. 取同一个字（一）的两条路径 =====")
sr_body = client.get("/search/entry?keyword=%E4%B8%80&category=single_char").get_data(as_text=True)
m = re.search(r'href="/entry/(\d+)"', sr_body)
eid = m.group(1) if m else None
check("能取到 entry_id", bool(eid), "entry_id=%s" % eid)
dt_body = client.get("/entry/%s" % eid).get_data(as_text=True)

print("\n===== B1. 共用部分：大字卡 / 声韵调 / 音韵地位 chips =====")
sr_card, dt_card = block(sr_body, "sr-word-card"), block(dt_body, "sr-word-card")
sr_phon, dt_phon = block(sr_body, "sr-phon"), block(dt_body, "sr-phon")
sr_chips, dt_chips = block(sr_body, "sr-chips"), block(dt_body, "sr-chips")
# 详情页不该链到自己：把搜索页的大字链接还原成纯文本再比
sr_card_cmp = re.sub(r'<a class="sr-word" href="/entry/\d+" title="查看词条详情">(.*?)</a>',
                     r'<span class="sr-word">\1</span>', sr_card)
print("     大字卡：搜索 %d 字 / 详情 %d 字" % (len(sr_card_cmp), len(dt_card)))
check("大字卡一致（大字链接按设计还原）", sr_card_cmp == dt_card)
print("     声韵调：搜索 %d 字 / 详情 %d 字" % (len(sr_phon), len(dt_phon)))
check("声母/韵母/声调一致", sr_phon == dt_phon)
print("     chips ：搜索 %d 字 / 详情 %d 字" % (len(sr_chips), len(dt_chips)))
check("上古音/反切/中古音 chips 一致", sr_chips == dt_chips)

print("\n===== B2. 方言点分组网格一致 =====")
sr_g, dt_g = groups_of(sr_body), groups_of(dt_body)
print("     搜索 %d 组 / 详情 %d 组" % (len(sr_g), len(dt_g)))
check("分组条数量一致", len(sr_g) == len(dt_g))
check("分组条内容逐字一致", sr_g == dt_g)

print("\n===== B3. 详情页外壳长成搜索结果那样 =====")
for token in ['<h1 class="search-title">方言数据查询结果</h1>',
              '<div class="sr-frame">', '<div class="sr-topbar">',
              'class="sr-summary"', '导出 CSV', '导出 PDF', '返回搜索']:
    check("含 %s" % token, token in dt_body)

print("\n===== B4. 格式一致性：卡片里不许有详情页特有的东西 =====")
# 用户要求"格式改成跟搜索页几乎一样"→ 卡片必须一字不差，
# 审核员入口（编辑/删除/古音/最后修改）只能放在网格最底部那一行，不能掺进卡片。
for token in ["编辑<br>词条", "删除<br>词条", "最后修改", "古音：声母"]:
    check("卡片不含「%s」" % token, token not in dt_card)
check("卡片与搜索页卡片逐字一致（大字链接按设计还原）", unlink_word(sr_card) == dt_card)

print("\n===== B5. 详情页保留审核员入口（放在网格最底部，不影响卡片格式）=====")
for token in ["编辑词条", "删除词条", "最后修改："]:
    check("详情页含「%s」" % token, token in dt_body)
check("审核员入口在网格之后（底部）", dt_body.find("最后修改：") > dt_body.rfind('class="sr-group-body"'))
for token in ["编辑词条", "删除词条", "最后修改：", "古音：声母"]:
    check("搜索页不含「%s」（保持原样）" % token, token not in sr_body)

print("\n===== C. 长篇语料：空关键词列出全部 + 可滚动阅读面板 =====")
pg_body = client.get("/search/entry?category=long_text&keyword=").get_data(as_text=True)
check("空关键词 → HTTP 200（不再拦截）", "全部长篇语料" in pg_body)
check("摘要行显示「全部长篇语料」", '全部长篇语料' in pg_body)
check("列出全部 5 篇", '共 <strong>5</strong> 条' in pg_body)
for topic in ["北风与太阳", "人为财死鸟为食亡", "牛郎织女", "水调歌头", "一万年台词"]:
    check("含篇名「%s」" % topic, topic in pg_body)
check("使用长篇语料阅读面板", pg_body.count('class="sr-passage-card"') == 5)
check("篇名和正文直接显示", pg_body.count('class="sr-passage-content"') == 5)
check("旧版展开按钮已移除", "togglePassage" not in pg_body)
check("关键词仍可过滤（牛郎 → 1 条）",
      '共 <strong>1</strong> 条' in client.get(
          "/search/entry?category=long_text&keyword=%E7%89%9B%E9%83%8E").get_data(as_text=True))
for cat in ["", "single_char", "phrase", "sentence"]:
    r = client.get("/search/entry?category=%s&keyword=" % cat)
    check("其它类别空关键词仍拦截（category=%s）" % repr(cat), r.status_code == 302)

print("\n===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
sys.exit(0 if ok else 1)
