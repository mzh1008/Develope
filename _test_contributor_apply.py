# -*- coding: utf-8 -*-
"""语料贡献人申请页：设计结构 + 资料保存 + 申请记录回归测试。"""
import os
import sys
import time

sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from werkzeug.security import generate_password_hash  # noqa: E402

from app import app, db  # noqa: E402
from models import ContributorApply, User  # noqa: E402

ok = True
stamp = int(time.time())
account = "_contribtest_%d" % stamp
password = "ContribTest#2026"


def check(name, condition, detail=""):
    global ok
    print("[%s] %-36s %s" % ("PASS" if condition else "FAIL", name, detail))
    if not condition:
        ok = False


def cleanup():
    with app.app_context():
        user = User.query.filter_by(account=account).first()
        if user:
            ContributorApply.query.filter_by(applicant_id=user.id).delete()
            db.session.delete(user)
            db.session.commit()


cleanup()
with app.app_context():
    user = User(
        username="贡献申请测试",
        account=account,
        phone="139%08d" % (stamp % 100000000),
        password_hash=generate_password_hash(password),
        education="大学本科",
    )
    db.session.add(user)
    db.session.commit()
    user_id = user.id

client = app.test_client()
r = client.post("/login", data={"account": account, "password": password})
check("登录测试用户", r.status_code == 302, "HTTP %s" % r.status_code)

r = client.get("/contributor/apply")
body = r.get_data(as_text=True)
required = [
    "申请成为语料贡献人",
    "请填写详细信息",
    "出生年月",
    "籍贯",
    "职业",
    "幼年语言环境",
    "居住超三年",
    "能说的方言",
    "提交申请",
    "ca-card",
]
missing = [token for token in required if token not in body]
check("申请页设计结构", r.status_code == 200 and not missing,
      "HTTP %s%s" % (r.status_code, " 缺少 " + ",".join(missing) if missing else ""))
check("新版不再显示自述输入框", 'name="reason"' not in body)

r = client.post("/contributor/apply", data={
    "form_type": "contributor_apply",
    "birth_month": "1992-06",
    "native_place": "湖北省 武汉市 武昌区",
    "native_place_detail": "中南路街道",
    "occupation": "教师",
    "education": "大学本科",
    "childhood_language": "家中长辈说武汉话、普通话",
    "childhood_caregiver": "和爷爷奶奶长大",
    "lived_region": ["湖北省 武汉市 武昌区", "广东省 深圳市 南山区"],
    "lived_detail": ["中南路街道", ""],
    "lang_region": ["湖北省 武汉市 武昌区"],
    "lang_detail": ["武汉话"],
})
check("提交申请跳回首页", r.status_code == 302,
      "HTTP %s → %s" % (r.status_code, r.headers.get("Location", "")))

with app.app_context():
    user = db.session.get(User, user_id)
    ap = ContributorApply.query.filter_by(applicant_id=user_id).first()
    check("详细资料已保存", bool(
        user and user.birth_month == "1992-06"
        and user.occupation == "教师"
        and user.childhood_caregiver == "和爷爷奶奶长大"
        and user.profile_completed
    ))
    check("居住地多条目已保存", bool(
        user and "广东省 深圳市 南山区" in (user.lived_places or "")
    ))
    check("申请记录已生成", bool(ap and ap.status == "pending"))
    check("审核说明包含资料摘要", bool(
        ap and "出生年月：1992-06" in ap.reason
        and "能说的方言：" in ap.reason
    ))

cleanup()
print("\n===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
sys.exit(0 if ok else 1)
