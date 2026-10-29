# -*- coding: utf-8 -*-
"""IPA / 拼音结果页：卡片结构、去重、详情跳转与返回来源回归测试。"""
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
    print("[%s] %-40s %s" % ("PASS" if condition else "FAIL", name, detail))
    if not condition:
        ok = False


def back_target(body):
    match = re.search(
        r'<a href="([^"]+)" class="header-btn header-btn--light">返回搜索</a>',
        body,
    )
    return unescape(match.group(1)) if match else ""


ipa_url = "/search/ipa?ipa=p&match_mode=fuzzy&scope=cross"
ipa_resp = client.get(ipa_url)
ipa_body = ipa_resp.get_data(as_text=True)
check("IPA 结果页可访问", ipa_resp.status_code == 200)
check("IPA 使用卡片网格", 'class="ipa-grid"' in ipa_body
      and 'class="lr-frame"' in ipa_body and 'class="data-table"' not in ipa_body)
check("IPA 顶部重新搜索行", 'class="lr-search"' in ipa_body
      and 'placeholder="重新搜索"' in ipa_body and "IPA键盘" in ipa_body)
check("IPA 词条列表标题", "词条列表（供搜索到" in ipa_body)
cards = re.findall(
    r'<span class="ipa-card-word">(.*?)</span>\s*'
    r'<span class="ipa-card-region"[^>]*>(.*?)</span>\s*'
    r'<span class="ipa-card-value">(.*?)</span>',
    ipa_body,
)
check("卡片含字、方言区、IPA", bool(cards), "%d 张" % len(cards))
check("IPA 卡片按显示内容去重", len(cards) == len(set(cards)),
      "%d/%d" % (len(set(cards)), len(cards)))
body_start = ipa_body.find('class="lr-list-body"')
check("分页位于滚动内容底部",
      'class="lr-pager"' in ipa_body
      and ipa_body.find('class="lr-pager"') > ipa_body.find('class="ipa-grid"'))
check("列表外不再放分页",
      body_start >= 0 and "下一页" not in ipa_body[:body_start])
ipa_entry = re.search(r'href="(/entry/\d+)"', ipa_body)
check("IPA 卡片可进入单字", ipa_entry is not None)
if ipa_entry:
    ipa_referer = "http://localhost" + ipa_url
    entry_resp = client.get(ipa_entry.group(1), headers={"Referer": ipa_referer})
    entry_body = entry_resp.get_data(as_text=True)
    expected = urlparse(ipa_referer)
    actual = urlparse(back_target(entry_body))
    check("单字返回 IPA 结果页",
          entry_resp.status_code == 200
          and actual.path == expected.path and actual.query == expected.query,
          back_target(entry_body))

scoped = client.get(
    "/search/ipa?ipa=p&match_mode=fuzzy&scope=same_region&regions=%E6%B2%B3%E5%8C%97%E7%9C%81%E9%82%AF%E9%83%B8%E5%B8%82"
).get_data(as_text=True)
check("IPA 分页保留方言区筛选",
      "下一页" not in scoped or "regions=" in scoped)

pinyin_url = "/search/pinyin?shengmu=w&yunmu=o"
pinyin_resp = client.get(pinyin_url)
pinyin_body = pinyin_resp.get_data(as_text=True)
check("拼音结果页可访问", pinyin_resp.status_code == 200)
check("拼音顶部重新搜索行", 'class="lr-search"' in pinyin_body
      and 'placeholder="重新搜索"' in pinyin_body)
check("拼音使用统一词条框", "词条列表（供搜索到" in pinyin_body
      and 'class="lr-list-body"' in pinyin_body)
check("拼音四个声调筛选", 'class="lr-tone-row"' in pinyin_body
      and pinyin_body.count('class="lr-tone"') == 4
      and all(label in pinyin_body for label in ("阴平", "阳平", "上声", "去声")))
check("拼音使用四列字卡网格", 'class="py-grid"' in pinyin_body
      and 'class="lr-card py-card"' in pinyin_body)
pinyin_entry = re.search(r'href="(/entry/\d+)"', pinyin_body)
check("拼音卡片可进入单字", pinyin_entry is not None)
if pinyin_entry:
    pinyin_referer = "http://localhost" + pinyin_url
    entry_resp = client.get(pinyin_entry.group(1), headers={"Referer": pinyin_referer})
    entry_body = entry_resp.get_data(as_text=True)
    expected = urlparse(pinyin_referer)
    actual = urlparse(back_target(entry_body))
    check("单字返回拼音结果页",
          entry_resp.status_code == 200
          and actual.path == expected.path and actual.query == expected.query,
          back_target(entry_body))

print("\n===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
sys.exit(0 if ok else 1)
