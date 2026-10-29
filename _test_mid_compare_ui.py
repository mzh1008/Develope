# -*- coding: utf-8 -*-
"""声母对比表完整跳转链路测试：入口 → 行政区 → 表格 → 数字明细 → 单字。"""
import os
import re
import sys
from html import unescape
from urllib.parse import urlparse

sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from app import app  # noqa: E402

client = app.test_client()
ok = True


def check(name, condition, detail=""):
    global ok
    print("[%s] %-42s %s" % ("PASS" if condition else "FAIL", name, detail))
    if not condition:
        ok = False


search_body = client.get("/search").get_data(as_text=True)
tab_count = len(re.findall(r'class="search-tab(?: |")', search_body))
check("查询页五个页签", tab_count == 5, "%d 个" % tab_count)
check("查询页含声母对比表入口", 'href="/mid-compare"' in search_body
      and "声母对比表" in search_body)

redirect = client.get("/search?mode=compare")
check("旧 compare 模式自动跳转", redirect.status_code == 302
      and redirect.headers.get("Location", "").endswith("/mid-compare"))

selection_resp = client.get("/mid-compare")
selection = selection_resp.get_data(as_text=True)
buttons = re.findall(r'class="mc-region-btn (is-on|is-off)"', selection)
check("行政区选择页可访问", selection_resp.status_code == 200)
check("完整行政区按钮", len(buttons) >= 94, "%d 个" % len(buttons))
check("有/无 IPA 两种状态", "is-on" in buttons and "is-off" in buttons)
check("IPA-only 行政区已进入选择框",
      re.search(r'class="mc-region-btn is-on"[^>]*title="四川省内江市资中县', selection)
      is not None)

province_positions = [
    selection.find("湖南省"),
    selection.find("湖北省"),
    selection.find("重庆市"),
    selection.find("内蒙古自治区"),
]
check("湘鄂渝置顶且按省分组",
      all(pos >= 0 for pos in province_positions)
      and province_positions == sorted(province_positions),
      str(province_positions))

table_resp = client.get("/mid-compare/河北省邯郸市")
table = table_resp.get_data(as_text=True)
check("邯郸对比表可访问", table_resp.status_code == 200)
check("单一滚动表格框", 'class="mc-table-frame"' in table)
check("只保留表格、不含旧分析区", "逐组解析" not in table)
check("含帮组表头", "幫組" in table)

detail_match = re.search(r'href="(/mid-compare/[^"]+/detail\?[^"]+)"', table)
check("表格数字可下钻", detail_match is not None)
if detail_match:
    detail_url = detail_match.group(1).replace("&amp;", "&")
    detail_resp = client.get(detail_url)
    detail = detail_resp.get_data(as_text=True)
    check("数字明细页可访问", detail_resp.status_code == 200)
    check("明细页使用滚动表格框", 'class="mc-detail-frame"' in detail)
    check("明细页含查看词条", "查看词条" in detail and 'class="mc-word-link"' in detail)

    entry_match = re.search(r'href="(/entry/\d+)"', detail)
    check("明细可进入单字详情", entry_match is not None)
    if entry_match:
        detail_referer = "http://localhost" + detail_url
        entry_resp = client.get(
            entry_match.group(1),
            headers={"Referer": detail_referer},
        )
        entry = entry_resp.get_data(as_text=True)
        check("单字详情沿用既有设计", entry_resp.status_code == 200
              and 'class="sr-word-card"' in entry and "单 字" in entry)
        back_match = re.search(
            r'<a href="([^"]+)" class="header-btn header-btn--light">返回搜索</a>',
            entry,
        )
        back_url = unescape(back_match.group(1)) if back_match else ""
        back_parts = urlparse(back_url)
        detail_parts = urlparse(detail_referer)
        check("单字返回搜索回到数字明细",
              back_match is not None
              and back_parts.path == detail_parts.path
              and back_parts.query == detail_parts.query,
              back_url)

empty_resp = client.get("/mid-compare/内蒙古自治区赤峰市")
empty = empty_resp.get_data(as_text=True)
check("无 IPA 行政区进入空表页", empty_resp.status_code == 200
      and "暂无声母记音数据" in empty and 'class="mc-table-frame"' not in empty)

print("\n===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
sys.exit(0 if ok else 1)
