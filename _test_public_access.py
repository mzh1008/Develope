# -*- coding: utf-8 -*-
"""
公开访问验证（2026-10-19 用户要求）：
  A. 匿名访客：/ 直接出首页（不再跳登录页），内容展示 + 检索全链路免登录
  B. 匿名访客：贡献/管理入口仍受保护（跳登录页）
  C. 短信功能：登录/注册页的短信按钮改为"建设中"提示（不再请求 /api/send_sms_code）
  D. 注册不再要短信验证码；登录写 remember cookie（下次免重复登录）+ last_login_at
测试用户用后即删，不污染数据。
"""
import os
import sqlite3
import sys
import time

sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from app import app, db  # noqa: E402
from models import User  # noqa: E402

ok = True
TEST_ACCOUNT = "_pubtest_%d" % int(time.time())


def check(name, resp, expect=200, contains=None, absent=None, binary=False):
    global ok
    passed = resp.status_code == expect
    detail = "HTTP %s" % resp.status_code
    if passed and not binary and (contains or absent):
        body = resp.get_data(as_text=True)
        if passed and contains:
            for c in contains:
                if c not in body:
                    passed = False
                    detail += " | 缺少: %s" % c
                    break
        if passed and absent:
            for a in absent:
                if a in body:
                    passed = False
                    detail += " | 不应出现: %s" % a
                    break
    print("[%s] %-34s %s" % ("PASS" if passed else "FAIL", name, detail))
    if not passed:
        ok = False
        if not binary:
            print("      片段:", resp.get_data(as_text=True)[:200].replace("\n", " "))
    return passed


print("===== A. 匿名访客：首页即内容展示（不再跳登录） =====")
anon = app.test_client()
r = anon.get("/")
check("匿名首页 /", r, 200,
      contains=["点击气泡查看方言点数据", "汉语方言采录展示平台", "home-map-spot",
                "home-map-module", "dialect-point"])
# 确认不是登录页：登录页有「登录」标题和账号输入框
if "au-title" in r.get_data(as_text=True) and "登录" in r.get_data(as_text=True):
    print("[FAIL] 匿名首页竟然渲染出了登录卡片")
    ok = False
else:
    print("[PASS] 匿名首页不是登录页")

check("匿名首页 /index", anon.get("/index"), 200, contains=["点击气泡查看方言点数据"])

print("\n===== A2. 匿名检索全链路 =====")
check("搜索页(词条)", anon.get("/search"), 200, contains=["同音字表"])
check("搜索页(IPA)", anon.get("/search?mode=ipa"), 200)
check("搜索页(拼音)", anon.get("/search?mode=pinyin"), 200)
check("同音字表(原仅贡献人)", anon.get("/search/homophone"), 200, contains=["同音字表"])
check("选择方言区页", anon.get("/search/select-region"), 200)
check("清除方言区", anon.get("/search/clear-region"), expect=302)
check("词条检索(带关键词直接出结果)", anon.get("/search/entry?category=single_char&keyword=%E5%A4%9A"),
      expect=200, contains=["多"])
check("词条检索(无关键词跳搜索页)", anon.get("/search/entry"), expect=302)
check("拼音检索(结果页快速查询)", anon.get("/search/pinyin?pinyin=duo"),
      expect=200, contains=["按拼音查询结果"])
check("IPA检索(规范化跳转)", anon.get("/search/ipa?q=duo"), expect=302)
check("词条详情 /entry/5", anon.get("/entry/5"), 200)
check("方言区列表API", anon.get("/api/regions"), 200)
check("古今声母对比", anon.get("/mid-compare/430700"), 200)
check("索引总览(新编号体系)", anon.get("/index/"), 200, contains=["汉语方言索引库"])
check("索引检索", anon.get("/index/search?q=%E5%A4%9A"), 200)
check("索引详情", anon.get("/index/entry/ZI-130400-000702"), 200,
      contains=["ZI-130400-000702"])

print("\n===== A3. 匿名播放首页选介音频 =====")
con = sqlite3.connect("dialect_index.db")
audio_path = con.execute(
    "select audio_file from audio_record where category='single_char' "
    "and audio_file!='' and entry_code!='' order by id limit 1").fetchone()[0]
con.close()
import urllib.parse  # noqa: E402
r = anon.get("/audio/" + urllib.parse.quote(audio_path))
check("匿名播放录音 %s" % audio_path, r, 200, binary=True)

print("\n===== B. 贡献/管理入口仍要登录（匿名 → 跳登录页） =====")
for path in ["/collect", "/profile", "/contributor/apply", "/review",
             "/correction", "/import", "/admin/resync"]:
    r = anon.get(path)
    loc = r.headers.get("Location", "")
    good = r.status_code == 302 and "/login" in loc
    print("[%s] %-24s → %s %s" % ("PASS" if good else "FAIL", path,
                                   r.status_code, loc))
    if not good:
        ok = False

print("\n===== C. 短信功能 = 建设中提示 =====")
r = anon.get("/login")
check("登录页", r, 200,
      contains=["smsFeatureBuilding", "此功能目前正在建设中"],
      absent=["fetch('/api/send_sms_code'", "fetch(\"/api/send_sms_code\""])
r = anon.get("/register")
check("注册页", r, 200,
      contains=["此功能目前正在建设中"],
      absent=["/api/send_sms_code"])

print("\n===== D. 注册免验证码 + 登录持久化 + last_login_at =====")
# 先清理可能因上次中断残留的测试用户
with app.app_context():
    for u in User.query.filter(User.account.like("_pubtest_%")).all():
        db.session.delete(u)
    db.session.commit()

# D1 注册（不填验证码）
r = anon.post("/register", data={
    "username": "公开访问测试", "account": TEST_ACCOUNT,
    "phone": "13800000000", "password": "TestPub#2026",
    "real_name": "", "email": "",
}, follow_redirects=False)
good = r.status_code == 302 and "/register/profile" in r.headers.get("Location", "")
print("[%s] 注册(无短信验证码) → %s %s" % ("PASS" if good else "FAIL",
                                           r.status_code,
                                           r.headers.get("Location", "")))
if not good:
    ok = False

with app.app_context():
    u = User.query.filter_by(account=TEST_ACCOUNT).first()
    if not u:
        print("[FAIL] 测试用户未创建")
        ok = False
    else:
        print("[PASS] 测试用户已创建 id=%d" % u.id)

        # D2 新会话登录 → 应写 remember cookie
        c2 = app.test_client()
        r = c2.post("/login", data={"account": TEST_ACCOUNT,
                                    "password": "TestPub#2026"},
                    follow_redirects=False)
        cookies = r.headers.getlist("Set-Cookie")
        has_remember = any("remember_token" in c for c in cookies)
        good = r.status_code == 302 and has_remember
        print("[%s] 登录成功且写 remember_token → %s" % ("PASS" if good else "FAIL",
                                                         cookies))
        if not good:
            ok = False

        # D3 只带 remember_token（丢掉 session cookie）仍算登录 → "下次不用重复操作"
        remember_cookie = [c.split(";")[0] for c in cookies if "remember_token" in c][0]
        c3 = app.test_client()
        c3.set_cookie(remember_cookie.split("=")[0],
                      remember_cookie.split("=", 1)[1])
        r = c3.get("/profile")
        good = r.status_code == 200
        print("[%s] 仅凭 remember_token 访问 /profile → %s（免重复登录）"
              % ("PASS" if good else "FAIL", r.status_code))
        if not good:
            ok = False

        # D4 last_login_at 已写库
        db.session.refresh(u)
        good = u.last_login_at is not None
        print("[%s] last_login_at = %s" % ("PASS" if good else "FAIL", u.last_login_at))
        if not good:
            ok = False

        # D5 首页右上角「退出登录」按钮：仅登录态显示（2026-10-29 用户要求）
        # 注意：匿名侧不能在这里测——外层 with app.app_context() 会被请求复用，
        # Flask-Login 的 current_user 缓存在 g 上，新 client 也会看到已登录用户。
        h_auth = c2.get("/").get_data(as_text=True)
        good = "退出登录" in h_auth and "home-logout" in h_auth
        print("[%s] 登录态首页显示「退出登录」按钮" % ("PASS" if good else "FAIL"))
        if not good:
            ok = False

        # 清理测试用户
        db.session.delete(u)
        db.session.commit()
        print("[PASS] 测试用户已删除")

# D5b 未登录首页不显示按钮（必须在 app_context 之外，保证 current_user 不被缓存污染）
h_anon = app.test_client().get("/").get_data(as_text=True)
good = "退出登录" not in h_anon and "home-logout" not in h_anon
print("[%s] 未登录首页不显示「退出登录」按钮" % ("PASS" if good else "FAIL"))
if not good:
    ok = False

# 确认无残留
with app.app_context():
    left = User.query.filter_by(account=TEST_ACCOUNT).count()
print("[%s] 无残留测试用户（%d）" % ("PASS" if left == 0 else "FAIL", left))
if left:
    ok = False

print("\n===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
sys.exit(0 if ok else 1)
