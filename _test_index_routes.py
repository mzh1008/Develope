# -*- coding: utf-8 -*-
"""全链路测试：索引页面路由 + 旧路由回归（默认索引库 dialect_index.db）。"""
import os
import sys

sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from app import app  # noqa: E402

client = app.test_client()
ok = True


def check(name, path, expect=200, contains=None, not_contains=None, binary=False):
    global ok
    resp = client.get(path)
    if binary:
        body = ""
        raw = resp.data
    else:
        body = resp.get_data(as_text=True)
        raw = b""
    passed = resp.status_code == expect
    detail = "HTTP %s%s" % (resp.status_code, (" (%d bytes)" % len(raw)) if binary else "")
    if passed and contains:
        for c in contains:
            if c not in body:
                passed = False
                detail += " | 缺少: %s" % c
                break
    if passed and not_contains:
        for c in not_contains:
            if c in body:
                passed = False
                detail += " | 不应含: %s" % c
                break
    print("[%s] %-34s %s %s" % ("PASS" if passed else "FAIL", name, path, detail))
    if not passed:
        ok = False
        if not binary:
            print("      body 片段:", body[:200].replace("\n", " "))


print("===== 索引新路由 =====")
check("总览", "/index/", contains=["汉语方言索引库", "ZI-422827-000002", "方言点（按省份）",
                                    "ZI 单字 / CI 短语 / JU 句子 / YU 长篇", "CI-000000-"])
check("点位页", "/index/region/422827", contains=["来凤县", "ZI-422827-000002", "yī", "i¹¹", "影"])
check("点位页-筛选", "/index/region/422827?status=%E5%A4%9A%E9%9F%B3%E5%AD%97%E5%BE%85%E5%AF%B9%E9%BD%90", contains=["多音字待对齐"])
check("点位页-坏码", "/index/region/999999", expect=302)
check("普通话点位(词句长篇)", "/index/region/000000", contains=["CI-000000-000001", "太阳", "待录方言"])
check("检索-编号", "/index/search?q=ZI-422827-000002&type=code", contains=["ZI-422827-000002", "一"])
check("检索-字", "/index/search?q=%E4%B8%80&type=word", contains=["一", "yī"])
check("检索-词语", "/index/search?q=%E5%A4%AA%E9%98%B3&type=word", contains=["CI-000000-000001", "太阳", "tàiyáng"])
check("检索-拼音", "/index/search?q=yi&type=pinyin", contains=["yī"])
check("检索-IPA", "/index/search?q=i%C2%B9%C2%B9&type=ipa", contains=["一"])
check("检索-全部", "/index/search?q=%E4%B8%81&type=all", contains=["丁"])
check("检索-空", "/index/search", contains=["输入检索词"])
check("详情页", "/index/entry/ZI-422827-000002", contains=["编号解析", "词条编号", "地区编号", "六位流水", "影", "入", "溯源"])
check("详情页-坏编号", "/index/entry/ZI-000000-999999", expect=302)
check("详情-短语CI", "/index/entry/CI-000000-000001", contains=["太阳", "tàiyáng", "变调拼音", "待录入", "phrase_raw"])
check("详情-句子JU", "/index/entry/JU-000000-000001", contains=["小张昨天钓了一条大鱼", "待录入", "sentence_raw"])
check("详情-长篇YU", "/index/entry/YU-000000-000003", contains=["牛郎织女", "篇章内容", "待录入", "passage_raw", "牛郎和织女的故事"])
check("词表", "/index/corpus/phrase", contains=["词表（短语）", "1,131", "CI-000000-000001"])
check("句表", "/index/corpus/sentence", contains=["句表", "JU-000000-"])
check("长篇语料", "/index/corpus/passage", contains=["长篇语料", "YU-000000-", "牛郎织女"])

print()
print("===== 音频迁移（IPA↔录音映射）=====")
check("详情-带录音(常德)", "/index/entry/ZI-430700-000002",
      contains=["录音（", "single_audio/湖南省常德市/", "精确", "audio"])
check("详情-带录音(邯郸)", "/index/entry/ZI-130400-000012",
      contains=["录音（", "single_audio/河北省邯郸市/"])
check("详情-多音字满射(武冈)", "/index/entry/ZI-430581-000462",
      contains=["single_audio/湖南省邵阳市武冈市/", "满射"])
check("详情-无录音条目", "/index/entry/ZI-422827-000002", contains=["该条目暂无录音"])
check("YU-带篇章录音", "/index/entry/YU-000000-000003",
      contains=["录音（", "passage_audio/", "按篇名"])
check("音频播放-合法", "/index/audio/single_audio/湖南省常德市/B2718一.wav",
      expect=200, binary=True)
check("音频播放-越权(非音频目录)", "/index/audio/app.py", expect=404)

print()
print("===== 旧路由回归（不应被改坏）=====")
check("登录页", "/login", contains=["登录"])
# 2026-10-19 起首页免登录：匿名访问 / 直接出内容展示页（200），不再跳登录页
check("首页(未登录→直接展示)", "/", expect=200, contains=["home-map-spot"])
check("静态-css", "/static/css/style.css", contains=["navbar"])

print()
print("===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
sys.exit(0 if ok else 1)
