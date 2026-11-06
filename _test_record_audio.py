# -*- coding: utf-8 -*-
"""
录音功能回归验证（2026-11-01 修复）：
  A. 录音上传能真正落库：audio_record 落盘 + region_code + word + entry_code
  B. 挂上编号后，派生索引 entry_index 的 audio_file / audio_count 同步
  C. 音频能播：/audio/<file> 与 /index/audio/<file> 都 200
  D. 脏数据挡住：0 字节、非音频文件都返回 400，不写库
  E. 点位解析：全称 / 简称 / 「方言类型-行政区」 / 地区码 都能对上
  F. 匿名不能调 /api/records
测试产生的记录与音频用后即删，不污染数据。
"""
import io
import os
import shutil
import sqlite3
import sys
import tempfile
import wave

sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from app import app  # noqa: E402
from models import Entry  # noqa: E402

app.config["TESTING"] = True
# 测试音频放到临时目录：既不污染 static/uploads，也方便清场
_TMP_UPLOAD = tempfile.mkdtemp(prefix="dialect_rec_test_")
app.config["UPLOAD_FOLDER"] = _TMP_UPLOAD
ok = True
created = []          # [(record_id, audio_file)]
DB = "dialect_index.db"


def check(name, cond, detail=""):
    global ok
    print("[%s] %-40s %s" % ("PASS" if cond else "FAIL", name, detail))
    if not cond:
        ok = False
    return cond


def tiny_wav(seconds=0.6, rate=8000):
    buf = io.BytesIO()
    w = wave.open(buf, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(b"\x00\x00" * int(rate * seconds))
    w.close()
    buf.seek(0)
    return buf


def q(sql, args=()):
    con = sqlite3.connect(DB)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


client = app.test_client()
with client.session_transaction() as s:
    s["_user_id"] = "1"
    s["_fresh"] = True

with app.app_context():
    entry = Entry.query.filter(Entry.word == "我").first()
    entry_id, entry_word = entry.id, entry.word


def submit(region, region_code="", fileobj=None, filename="recording.wav"):
    data = {
        "entry_id": str(entry_id),
        "dialect_region": region,
        "region_code": region_code,
        "ipa_sheng": "ø",
        "ipa_yun": "uo",
        "ipa_diao": "31",
        "ipa": "",
    }
    if fileobj is not None:
        data["audio_file"] = (fileobj, filename)
    return client.post("/api/records", data=data,
                       content_type="multipart/form-data")


print("===== A. 上传录音 → 落库 + 挂编号 =====")
r = submit("湖南省常德市", fileobj=tiny_wav())
j = r.get_json() or {}
check("POST /api/records 200", r.status_code == 200, "HTTP %s" % r.status_code)
rid = j.get("record_id")
if rid:
    created.append((rid, j.get("audio_file")))
check("返回 record_id", bool(rid), str(rid))
check("点位编码解析为 430700", j.get("region_code") == "430700", str(j.get("region_code")))
check("已挂条目编号", bool(j.get("entry_code")), str(j.get("entry_code")))
check("提示里说明了编号", "编号" in (j.get("message") or ""), (j.get("message") or "")[:60])

row = q("select region_code, word, entry_code, map_method, audio_file, target_id "
        "from audio_record where id=?", (rid,))
row = row[0] if row else None
check("audio_record 有 region_code", bool(row and row[0]), str(row and row[0]))
check("audio_record 有 word", bool(row and row[1] == entry_word), str(row and row[1]))
check("audio_record 有 entry_code", bool(row and row[2]), str(row and row[2]))
check("audio_record 有 map_method", bool(row and row[3]), str(row and row[3]))
check("audio_record 指向该词条", bool(row and row[4] != "" and row[5] == entry_id),
      str(row and row[5]))

filename = row[4] if row else ""
abspath = os.path.join(app.config["UPLOAD_FOLDER"], filename) if filename else ""
check("音频文件真的落盘", bool(abspath) and os.path.exists(abspath),
      "%s (%s bytes)" % (filename[:12], os.path.getsize(abspath) if os.path.exists(abspath) else 0))

print("===== B. 派生索引同步 =====")
code = row[2] if row else ""
agg = q("select audio_file, audio_count from entry_index where code=?", (code,))
agg = agg[0] if agg else None
cnt = q("select count(*) from audio_record where entry_code=?", (code,))[0][0]
check("entry_index 有该编号", bool(agg))
check("audio_count = 挂该编号的录音数", bool(agg) and agg[1] == cnt,
      "%s vs %s" % (agg[1] if agg else None, cnt))
check("audio_file 已回填", bool(agg) and filename in (agg[0] or ""), str(agg[0] if agg else None))

print("===== C. 音频播放 =====")
r1 = client.get("/audio/" + filename)
r2 = client.get("/index/audio/" + filename)
check("/audio/<file> 200", r1.status_code == 200, "HTTP %s" % r1.status_code)
check("/index/audio/<file> 200（用户录音也能放）", r2.status_code == 200,
      "HTTP %s" % r2.status_code)
check("/index/audio 拒绝路径穿越", client.get("/index/audio/../config.py").status_code == 404)

print("===== D. 脏数据挡住 =====")
before = q("select count(*) from audio_record")[0][0]
r = submit("湖南省常德市", fileobj=io.BytesIO(b""), filename="empty.webm")
check("0 字节 → 400", r.status_code == 400, "HTTP %s" % r.status_code)
r = submit("湖南省常德市", fileobj=io.BytesIO(b"this is not audio"), filename="fake.webm")
check("非音频内容 → 400", r.status_code == 400, "HTTP %s" % r.status_code)
r = submit("湖南省常德市", fileobj=tiny_wav(), filename="evil.txt")
check("扩展名不符 → 400", r.status_code == 400, "HTTP %s" % r.status_code)
after = q("select count(*) from audio_record")[0][0]
check("被挡住的请求没有写库", before == after, "%s → %s" % (before, after))

print("===== E. 点位解析 =====")
for text, expect in [("湖南省常德市", "430700"), ("常德", "430700"),
                     ("西南官话-湖南省常德市", "430700"), ("430700", "430700")]:
    j = submit(text).get_json() or {}
    if j.get("record_id"):
        created.append((j["record_id"], ""))
    check("解析「%s」→ %s" % (text, expect), j.get("region_code") == expect,
          str(j.get("region_code")))

j = submit("火星基地").get_json() or {}
if j.get("record_id"):
    created.append((j["record_id"], ""))
check("未知点位：仍入库但不挂编号",
      bool(j.get("success")) and not j.get("entry_code"), str(j.get("message"))[:50])
check("未知点位有提示", "点位" in (j.get("message") or ""))

print("===== F. 未登录不能提交 =====")
anon = app.test_client()
r = anon.post("/api/records", data={"entry_id": str(entry_id),
                                    "dialect_region": "湖南省常德市"},
              content_type="multipart/form-data")
check("匿名 POST /api/records 被拦", r.status_code in (302, 401), "HTTP %s" % r.status_code)

print("===== G. 采集页带出点位候选与录音控件 =====")
html = client.get("/collect").get_data(as_text=True)
for token in ("regionOptions", "湖南省常德市", "record-area", "record-level",
              "record-status", "record-holder", "最长 2 分钟"):
    check("采集页含 %s" % token, token in html)

print("===== 清理 =====")
con = sqlite3.connect(DB)
touched = set()
for rid, fn in created:
    r0 = con.execute("select entry_code, audio_file from audio_record where id=?",
                     (rid,)).fetchone()
    if r0 and r0[0]:
        touched.add(r0[0])
    con.execute("delete from audio_record where id=?", (rid,))
    if fn:
        p = os.path.join(app.config["UPLOAD_FOLDER"], fn)
        try:
            if os.path.exists(p):
                os.remove(p)
        except Exception as exc:
            print("  (文件删除失败，请手动清)", p, exc)
for code in touched:
    n = con.execute("select count(*) from audio_record where entry_code=?",
                    (code,)).fetchone()[0]
    f = con.execute("select min(audio_file) from audio_record where entry_code=? "
                    "and audio_file is not null and audio_file != ''",
                    (code,)).fetchone()[0]
    con.execute("update entry_index set audio_count=?, audio_file=? where code=?",
                (n, f or "", code))
con.commit()
con.close()
shutil.rmtree(_TMP_UPLOAD, ignore_errors=True)
print("  已删除 %d 条测试录音，索引计数已还原，临时音频目录已清理" % len(created))

print("\n===== 结果：%s =====" % ("全部通过" if ok else "有失败项"))
sys.exit(0 if ok else 1)
