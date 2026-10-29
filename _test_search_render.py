"""
新版搜索页模板自检
==================
用独立的 Jinja2 环境把 search.html / search_homophone.html 渲染一遍
（不依赖 Flask / Flask-Login，本机没装 flask_login 时也能跑），确认：
  · 模板语法没写错
  · 四个页签、各模式面板都渲染出预期内容
  · 顶层 {% set mode %} 在 content 与 extra_scripts 两个区块里都生效
    （IPA 页的键盘脚本必须出现在页面里）

用法：python _test_search_render.py
"""
import json
import os
import sys

from jinja2 import Environment, FileSystemLoader  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(BASE, "templates")


class FakeUser:
    """替代 Flask-Login 的 current_user，用于分别验证两种权限分支。"""

    def __init__(self, reviewer):
        self.is_reviewer = reviewer
        self.is_authenticated = True
        self.username = "测试用户"
        self.account = "test001"
        self.phone = "13800000000"
        self.points = 120


def fake_url_for(endpoint, **kwargs):
    """够用的 url_for 替身：static 走 /static/，其余拼成 /endpoint?参数。"""
    if endpoint == "static":
        return "/static/" + str(kwargs.get("filename", ""))
    if not kwargs:
        return "/" + endpoint
    query = "&".join("%s=%s" % (k, v) for k, v in kwargs.items())
    return "/%s?%s" % (endpoint, query)


def make_env(reviewer):
    env = Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(
        url_for=fake_url_for,
        get_flashed_messages=lambda **kw: [],
        current_user=FakeUser(reviewer),
    )
    return env


def load_region_map():
    path = os.path.join(BASE, "static", "js", "dialect_region_map.json")
    with open(path, encoding="utf-8") as fp:
        return json.load(fp)


def render(path, expected, reviewer, **extra):
    ctx = {
        "region_map": load_region_map(),
        "region_info": None,
        "ipa_regions": set(),
        "prev_region": "",
        "prev_keyword": "",
        "prev_category": "",
    }
    ctx.update(extra)
    html = make_env(reviewer).get_template(path).render(**ctx)

    missing = [token for token in expected if token not in html]
    print("%s %-28s %6d bytes  reviewer=%s" % (
        "OK  " if not missing else "FAIL", path, len(html), reviewer))
    for token in missing:
        print("      缺少：%s" % token)
    return not missing


def main():
    tabs = ["词条搜索", "国际音标搜索", "拼音搜索", "同音字表",
            "声母对比表", "方言数据查询"]
    results = []

    # 词条页：两种权限都要能渲染；无权限时同音字表页签置灰
    for reviewer in (True, False):
        results.append(render(
            "search.html",
            tabs + ["词条类型", "输入搜索内容", "按方言区筛选", "选择行政区（可选）"],
            reviewer, search_mode="entry"))

    # 2026-10-19 起同音字表公开：无论是否语料贡献人，页签都是可点链接
    # （原"仅贡献人可见、其余置灰"规则按用户要求取消）
    html_public = make_env(False).get_template("search.html").render(
        search_mode="entry", region_map=[], ipa_regions=set(),
        prev_region="", prev_keyword="", prev_category="")
    public_ok = ('href="/search_homophone"' in html_public
                 and 'search-tab is-locked' not in html_public)
    print("%s 同音字表页签对所有人可点" % ("OK  " if public_ok else "FAIL"))
    results.append(public_ok)

    # IPA 页：键盘脚本必须在（验证顶层 set 在 extra_scripts 区块可见）
    results.append(render(
        "search.html",
        tabs + ["匹配模式", "搜索范围", "点击搜索同音字",
                "ipa_keyboard.js", "toggleIpaRegionBox", "regionSelect"],
        True, search_mode="ipa"))

    # 拼音页
    results.append(render(
        "search.html",
        tabs + ["输入声母", "输入韵母", "开始检索", "三拼音节的介母"],
        True, search_mode="pinyin"))

    # 已选行政区：气泡高亮 + 清除入口（旧版该功能由「清除所选行政区」链接提供）
    results.append(render(
        "search.html",
        tabs + ["is-on", "清除「", "/search/clear-region"],
        True, search_mode="entry", prev_region="安徽省安庆市"))

    # 同音字表页：空态 + 有数据态
    results.append(render(
        "search_homophone.html",
        tabs + ["s-frame", "yunmu-nav"],
        True, nav=[], current_yunmu=None, rows=[], total_words=0, total_yunmu=0))

    # 搜索结果页：词条卡片（大字卡 + 声韵调 + 四片 + 方言点分组 + 播放器）
    results.append(render(
        "search_results.html",
        ["方言数据查询结果", "返回搜索", "sr-frame", "sr-word-card", "单 字",
         "数据有问题", "上古音：", "反切上字：", "中古音：", "反切下字：",
         "北京官话-朝峰片2条", "sr-player", "sr-caret", "导出 CSV", "下一页"],
        True,
        results=[{
            "type": "entry",
            "entry": {"id": 1, "word": "好", "pinyin": "hào", "shengmu": "h", "yunmu": "ao",
                      "shengdiao": "51", "old_niu": "曉", "old_yun": "幽", "mid_she": "效",
                      "mid_deng": "一", "mid_hu": "開", "mid_diao": "去", "mid_yun": "号",
                      "mid_niu": "曉", "fanqie_shang": "呼", "fanqie_xia": "到"},
            "records_by_region": {
                "内蒙古自治区赤峰市": [
                    {"ipa_sheng": "x", "ipa_yun": "au", "ipa_diao": "51",
                     "ipa": "xau⁵¹", "audio_file": "a.wav"}],
            },
        }],
        keyword="好", category="", region_info=None,
        region_dialect_map={"内蒙古自治区赤峰市": "北京官话-朝峰片"},
        total=8, page=1, pages=2, has_prev=False, has_next=True))

    # 短语 / 句子：横向长条标题 + 方言点分组（与单字共用分组片段）
    results.append(render(
        "search_results.html",
        ["方言数据查询结果", "sr-wide-card", "sr-wide-word", "短 语", "句 子",
         "这是短语", "这里一个句子", "北京官话-朝峰片2条", "sr-player"],
        True,
        results=[
            {
                "type": "phrase",
                "phrase": {"id": 1, "word": "这是短语", "pinyin": "zhè shì duǎn yǔ",
                           "pinyin_trans": "zhè shì duǎn yu"},
                "records_by_region": {
                    "内蒙古自治区赤峰市": [
                        {"ipa_sheng": "—", "ipa_yun": "—", "ipa_diao": "—",
                         "ipa": "—", "audio_file": "phrase.wav"}],
                },
            },
            {
                "type": "sentence",
                "sentence": {"id": 1, "word": "这里一个句子"},
                "records_by_region": {
                    "北京官话-朝峰片": [
                        {"ipa_sheng": "—", "ipa_yun": "—", "ipa_diao": "—",
                         "ipa": "—", "audio_file": "sentence.wav"}],
                },
            },
        ],
        keyword="这是", category="", region_info=None,
        region_dialect_map={"内蒙古自治区赤峰市": "北京官话-朝峰片"},
        total=2, page=1, pages=1, has_prev=False, has_next=False))

    # 长篇语料：大阅读面板 + 面板内滚动 + 方言点分组
    results.append(render(
        "search_results.html",
        ["方言数据查询结果", "sr-passage-card", "sr-passage-scroll",
         "sr-passage-topic", "sr-passage-content", "牛郎织女",
         "北京官话-朝峰片2条", "sr-player"],
        True,
        results=[{
            "type": "passage",
            "passage": {"id": 3, "topic": "牛郎织女",
                        "content": "牛郎和织女的故事，从这里开始。"},
            "records_by_region": {
                "内蒙古自治区赤峰市": [
                    {"ipa_sheng": "—", "ipa_yun": "—", "ipa_diao": "—",
                     "ipa": "—", "audio_file": "passage.wav"}],
            },
        }],
        keyword="牛郎", category="long_text", region_info=None,
        region_dialect_map={"内蒙古自治区赤峰市": "北京官话-朝峰片"},
        total=1, page=1, pages=1, has_prev=False, has_next=False))

    # 搜索结果的空态
    results.append(render(
        "search_results.html",
        ["方言数据查询结果", "未找到与", "去添加这个词条"],
        True, results=[], keyword="xyz", category="", region_info=None,
        region_dialect_map={}, total=0, page=1, pages=1,
        has_prev=False, has_next=False))

    # 采集页：8 行控件 + 批量导入跳转 + 主按钮
    results.append(render(
        "collect.html",
        ["方言数据采集", "返回首页", "选择词条类型", "输入词条内容", "方言区/方言点",
         "声母", "韵母", "声调", "国际音标（IPA可选）", "录音或上传音频",
         "开始录音", "批量导入数据", "查看文件格式说明", "开始检索",
         "import_data", "record-btn", "audio_file",
         # 录入区默认锁住 + 主按钮可切换文案
         "cf-recordblock is-off", 'id="cfRecordBlock"', 'id="cfSubmit"',
         "setRecordEnabled", "保存方言读音"],
        True, keyword=""))

    # 文件格式说明页：列说明表 + 示例数据 + 返回采集
    results.append(render(
        "import.html",
        ["文件格式说明", "返回采集", "列名（中文）", "列名（英文）", "是否必填", "说明",
         "word", "category", "dialect_region", "fanqie_shang", "mid_niu",
         "示例数据", "北京官话", "tʰiɛn⁵⁵", "选择文件", "import_data"],
        True))

    # 个人中心：三张卡片 + 详细信息字段（含后端必读的受教育程度）
    results.append(render(
        "profile.html",
        ["个人中心", "返回首页", "基本信息", "修改密码", "用户姓名", "账号", "手机号",
         "旧密码", "新密码", "保存修改", "我的贡献", "贡献词条数", "提交记录数",
         "总积分", "积分规则", "详细信息", "出生年月", "籍贯", "职业", "受教育程度",
         "幼年语言环境", "幼年和谁长大", "居住超三年", "能说的方言",
         'id="profileForm"', 'name="form_type" value="detail"',
         # compact 模式：多条目行交给脚本按胶囊渲染
         "PROFILE_COMPACT = true", "pf-entry"],
        True,
        my_entries=12, my_records=34,
        pf={"birth_month": "1995-06", "native_place": "湖北省 武汉市 武昌区",
            "native_place_detail": "中南路", "occupation": "学生", "education": "大学本科",
            "childhood_language": "家中长辈说武汉话", "childhood_caregiver": "爷爷奶奶",
            "lived_places": [], "languages_spoken": []}))

    # 审核后台：左右两栏 + 三种状态的操作按钮
    class Req:
        def __init__(self, rid, status, reason=""):
            from datetime import datetime
            self.id, self.status, self.reject_reason = rid, status, reason
            self.word, self.category = "教", "single_char"
            self.pinyin, self.shengmu, self.yunmu, self.shengdiao = "jiào", "j", "iào", "51"
            self.old_niu = self.old_yun = self.mid_she = self.mid_deng = ""
            self.mid_hu = self.mid_diao = self.mid_yun = self.mid_niu = ""
            self.fanqie_shang, self.fanqie_xia = "古", "孝"
            self.entry_id = 3769
            self.created_at = datetime(2026, 8, 6, 8, 36)

    def rv_item(rid, status):
        return {"req": Req(rid, status), "applicant": "小马",
                "status_label": {"pending": "待审核", "approved": "已通过",
                                 "rejected": "已拒绝"}[status],
                "entry": type("E", (), {"id": 3769, "word": "教"})()}

    results.append(render(
        "review_dashboard.html",
        ["审核后台", "前往数据修正", "返回首页", "添加申请审核", "修改申请审核",
         "待审核", "已通过", "已拒绝", "目标词条", "申请人", "拼音：", "反切：",
         "重审拒绝", "重审通过", "通过", "拒绝", "rv-card", "rv-item"],
        True,
        add_items=[rv_item(1, "approved"), rv_item(2, "rejected"), rv_item(3, "pending")],
        modify_items=[rv_item(4, "pending")],
        add_status="", modify_status="",
        add_pending=1, add_approved=1, add_rejected=1,
        modify_pending=1, modify_approved=0, modify_rejected=0))

    # 数据修正 + 编辑词条
    class CrEntry:
        id, word, category, pinyin = 1, "洽", "single_char", "qià"
        shengmu, yunmu, shengdiao = "q", "ia", "51"
        old_niu, old_yun = "匣", "緝"
        mid_she, mid_deng, mid_hu = "咸", "二", "開"
        mid_diao, mid_yun, mid_niu = "入", "洽", "匣"
        fanqie_shang, fanqie_xia = "侯", "夾"
        audio_file = None

    results.append(render(
        "correction.html",
        ["数据修正", "返回首页", "词条类型", "全部", "单字", "短语", "句子", "长篇语料",
         "输入搜索内容", "搜索", "随机词条", "cr-card", "（单字）"],
        True, random_entries=[CrEntry() for _ in range(10)]))

    results.append(render(
        "edit_entry.html",
        ["数据修正", "返回修正", "编辑词条", "词条内容", "类型", "拼音", "声母", "韵母",
         "声调", "中古音音韵地位", "摄", "等", "呼", "调", "韵", "纽",
         "反切上字", "反切下字",
         # 设计稿没画「上古纽/上古韵」，改为随表单提交的隐藏字段
         'name="old_niu"', 'name="old_yun"',
         "方言记录（0条）", "保存修改", "er-input"],
        True, entry=CrEntry(), records=[]))

    results.append(render(
        "search_homophone.html",
        tabs + ["s-frame", "韵母 u", "零声母", "一声"],
        True,
        nav=[{"yunmu": "u", "count": 3}],
        current_yunmu="u",
        rows=[{"shengmu": "零声母", "is_null": True,
               "words": [{"word": "都", "tone": "55", "tone_label": "一声"}]}],
        total_words=1,
        total_yunmu=1))

    print()
    if all(results):
        print("全部通过：%d/%d" % (len(results), len(results)))
        return 0
    print("存在失败项")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
