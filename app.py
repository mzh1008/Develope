"""
=============================================================================
app.py — Flask Web 应用主程序
=============================================================================
这是整个项目的"大脑"，所有用户请求都由这个文件处理。

对于中文系同学，你需要理解的核心概念 — "路由"（Route）：
  当你在浏览器地址栏输入网址，比如：
    http://xxx.com/login
  服务器收到这个请求后，需要一个"接线员"来决定该让谁处理。
  这个"接线员"就是 Flask 的 route（路由）。

  代码中的 @app.route('/login') 就是在说：
  "如果有人访问 /login 这个地址，请用下面这个函数来处理。"

  这是 Web 开发中最基础的概念，就像图书馆的索书号系统：
  索书号 → 对应的书架位置
  URL → 对应的处理函数

第二个核心概念 — "模板"（Template）：
  我们不会在 Python 代码里直接拼 HTML（那样会非常乱）。
  而是用 Jinja2 模板引擎，把 HTML 写在单独的 .html 文件里，
  Python 代码只负责把数据传给模板。类似于"填空题"：
  模板是印好的试卷，Python 数据是你要填的答案。
=============================================================================
"""

# ---------------------------------------------------------------------------
# 导入标准库
# ---------------------------------------------------------------------------
import os                           # 操作系统接口（处理文件路径等）
import re                           # 正则表达式（行政区简称提取等）
import random                       # 随机数（首页选介区随机选点用）
import uuid                         # 生成唯一标识符（UUID，用于防止文件名冲突）
import json                         # JSON 数据处理（用于批量导入的临时存储）
from collections import Counter, defaultdict   # 计数与默认字典（声母对比表统计用）
from datetime import datetime       # 日期时间处理
from functools import wraps         # 装饰器工具（用于创建"需要登录"的保护）

# ---------------------------------------------------------------------------
# 导入第三方库
# ---------------------------------------------------------------------------
# Flask：Web 框架核心
from flask import (
    Flask,              # Flask 应用本身
    render_template,    # 渲染 HTML 模板
    redirect,           # 重定向（跳转到另一个页面）
    url_for,            # 根据函数名生成对应的 URL
    request,            # 获取用户请求中的数据（表单、参数等）
    flash,              # 向用户显示一次性提示消息（"注册成功！"之类）
    jsonify,            # 返回 JSON 格式的数据（给前端 JS 用）
    send_from_directory,# 发送文件给用户（如下载 PDF）
    session,            # 会话（在服务器端存储临时数据）
    abort,              # 中断请求并返回错误状态码（如 404）
)

# Flask-Login：用户登录状态管理
from flask_login import (
    LoginManager,       # 登录管理器（总管）
    login_user,         # 标记用户为"已登录"
    logout_user,        # 标记用户为"已登出"
    current_user,       # 获取当前登录的用户对象
    login_required,     # 装饰器：要求用户必须登录才能访问
)

# Werkzeug：密码加密工具
from werkzeug.security import (
    generate_password_hash,  # 生成密码哈希（注册时用）
    check_password_hash,     # 验证密码哈希（登录时用）
)

# Werkzeug：安全地处理文件名
from werkzeug.utils import secure_filename

# ---------------------------------------------------------------------------
# 导入自己写的模块
# ---------------------------------------------------------------------------
from config import Config            # 配置类
from models import (
    db, User, Entry, Phrase_Raw, Sentence_Raw, Passage_Raw, DialectRecord,  # 展示库模型（dialect.db）
    DialectIpa,                      # 方言记音表（声母对比表用）
    AddRequest, ModifyRequest,       # 申请库模型（dialect_apply.db / dialect_modify.db）
    ContributorApply, ContributorVote,  # 语料贡献者申请库（dialect_contributor.db）
    strip_tone,                      # 拼音去声调（维护 pinyin_no_tone）
    init_db,
)
from flask_migrate import Migrate     # 数据库迁移工具

# ============================================================================
# Flask 应用初始化
# ============================================================================
# 创建 Flask 应用实例
# __name__ 是当前模块名，Flask 用它来定位资源文件（模板、静态文件等）
app = Flask(__name__)

# 加载配置
# app.config.from_object(Config) 会把 Config 类中的所有大写的变量
# 加载到 Flask 的配置字典中，之后可以通过 app.config['SECRET_KEY'] 访问
app.config.from_object(Config)

# 确保上传目录存在
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
# 确保临时文件目录存在（用于批量导入的中间数据存储）
TEMP_FOLDER = os.path.join(os.path.dirname(__file__), "static", "temp")
os.makedirs(TEMP_FOLDER, exist_ok=True)

# ============================================================================
# 数据库初始化
# ============================================================================
init_db(app)

# 初始化数据库迁移工具
# Flask-Migrate 基于 Alembic，可以像 Git 一样管理数据库的版本变化
# 当你修改了 models.py（比如添加新字段），它可以自动生成升级脚本
migrate = Migrate(app, db)

# ============================================================================
# Flask-Login 初始化
# ============================================================================
login_manager = LoginManager()
login_manager.init_app(app)
# 如果用户没有登录就访问需要登录的页面，自动跳转到登录页
login_manager.login_view = "login"
# 跳转时显示的提示消息
# Bootstrap 的 alert-info 样式会让它显示为蓝色信息框
login_manager.login_message = "请先登录后再访问该页面。"
login_manager.login_message_category = "info"


# ---------------------------------------------------------------------------
# user_loader 回调函数
# Flask-Login 需要知道如何根据用户 ID 找到用户对象
# 每次收到请求时，Flask-Login 会从浏览器的 cookie 中读取用户 ID，
# 然后调用这个函数把 ID 还原为用户对象
# 这样服务器就能"记住"你是谁了，而不需要每次都重新登录
# ---------------------------------------------------------------------------
@login_manager.user_loader
def load_user(user_id):
    """根据用户 ID 加载用户对象"""
    return User.query.get(int(user_id))


# ============================================================================
# 辅助工具函数
# ============================================================================

def allowed_audio_file(filename):
    """
    检查上传的文件是否是允许的音频格式。

    安全原理：
      不能信任用户上传的任何文件！
      黑客可能上传一个 .exe 病毒文件，改名为 .mp3。
      我们通过检查文件扩展名来做一个基本的过滤。
      虽然这不是100%安全（专业做法还要检查文件头魔数），
      但对学术用途的项目来说足够了。
    """
    # 检查是否有 "." 并且后缀在允许列表中
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in app.config["ALLOWED_AUDIO_EXTENSIONS"]
    )


# ---- IPA 组装辅助（声 / 韵 / 调 → 完整 IPA）----
_IPA_SUP_MAP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
# 零声母符号（各地记音习惯不同，都表示"没有声母"）
_IPA_ZERO_ONSET = {"ø", "Ø", "∅", "Φ", "\\", ""}


def compose_ipa(ipa_sheng, ipa_yun, ipa_diao):
    """
    按「声母 + 韵母 + 上标声调」拼装完整 IPA。

    零声母约定：声母为 ø/Ø/∅/Φ/空 时，完整 IPA 不写该符号，
    只写"韵母+上标调"。例：声=ø、韵=uo、调=44 → uo⁴⁴
    """
    s = (ipa_sheng or "").strip()
    y = (ipa_yun or "").strip()
    d = (ipa_diao or "").strip()
    tone = d.translate(_IPA_SUP_MAP) if d.isdigit() else d
    if s in _IPA_ZERO_ONSET:
        return f"{y}{tone}"
    return f"{s}{y}{tone}"


def _read_ipa_fields(form, prefix=""):
    """
    从表单读取 IPA 四字段。
    若完整 ipa 留空但声/韵/调有值，则自动按规则拼装完整 IPA。
    返回 (ipa_sheng, ipa_yun, ipa_diao, ipa)。
    """
    ipa_sheng = form.get(prefix + "ipa_sheng", "").strip()
    ipa_yun = form.get(prefix + "ipa_yun", "").strip()
    ipa_diao = form.get(prefix + "ipa_diao", "").strip()
    ipa = form.get(prefix + "ipa", "").strip()
    if not ipa and (ipa_sheng or ipa_yun):
        ipa = compose_ipa(ipa_sheng, ipa_yun, ipa_diao)
    return ipa_sheng, ipa_yun, ipa_diao, ipa


# ============================================================================
# 索引数据库（dialect_index.db）接入 — SQLAlchemy Core 只读
# ============================================================================
# 新索引体系（三段式编号：词条编号-地区编号-条目编号）的承载库。
# 这里用 Core（create_engine + text）而不是 ORM 模型接入，原因：
#   1. 索引库是独立的只读展示源，不需要 ORM 的关系/会话管理；
#   2. 避免与 models.py 里同名的表（user/phrase_raw/...）在同一个
#      MetaData 里注册冲突；
#   3. 后续若整体迁移到索引库，再把这里改成 ORM 模型即可。
from sqlalchemy import create_engine, text  # noqa: E402

idx_engine = create_engine("sqlite:///" + app.config["INDEX_DB_PATH"],
                           pool_pre_ping=True)


def idx_fetch_all(sql, params=None):
    """查询索引数据库，返回字典列表（行字典）。"""
    with idx_engine.connect() as conn:
        result = conn.execute(text(sql), params or {})
        return [dict(row._mapping) for row in result]


def idx_fetch_one(sql, params=None):
    """查询索引数据库，返回第一行字典或 None。"""
    rows = idx_fetch_all(sql, params)
    return rows[0] if rows else None


# ============================================================================
# 录音入库辅助：音频体检 / 点位解析 / 编号挂接
# ============================================================================
# 背景（2026-11-01 修复）：
#   采集页上传的录音原先只写了 audio_record 的 ipa/audio_file/target_id，
#   region_code、word、entry_code 三列全空 —— 录音确实落盘了，但既不属于
#   任何方言点位，也挂不上条目编号，于是在检索/详情/条目页里永远看不到，
#   等于"存进去了但不在相应的库里"。下面三个函数把这条链路补全。


def looks_like_audio(file_storage):
    """
    用文件头（魔数）粗判上传内容是不是音频，防"改了扩展名的其它文件"。

    只读前 16 字节，不动文件指针（读完 seek 回 0），所以不影响后续 save()。
    判断不了的一律放行（比如部分编码奇特的 mp3），避免误杀真录音。
    """
    try:
        head = file_storage.stream.read(16)
        file_storage.stream.seek(0)
    except Exception:
        return True
    if not head:
        return False
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":      # wav
        return True
    if head[:4] == b"OggS":                                 # ogg / opus
        return True
    if head[:4] == b"\x1aE\xdf\xa3":                        # webm（EBML 容器）
        return True
    if head[:3] == b"ID3":                                  # mp3（带 ID3 标签）
        return True
    if head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xf1"):
        return True                                        # mp3（裸帧）
    if head[4:8] == b"ftyp":                                # m4a / mp4（Safari 录音）
        return True
    if head[:4] == b"fLaC":                                 # flac
        return True
    if head[:4] == b"FORM" and head[8:12] in (b"AIFF", b"AIFC"):
        return True                                        # aiff
    if head[:4] == b"#!AMR":                                # amr
        return True
    return False


def resolve_region_code(text):
    """
    把用户在采集页填的「方言区/方言点」文字解析成 region.code。

    支持四种写法（大小写/空格不敏感）：
      1. 直接写地区码：'430700'
      2. 全称：'湖南省常德市'
      3. 简称：'常德市' / '常德'
      4. 带方言类型：'西南官话-湖南省常德市'（取最后一段再匹配）
    解析不到返回 ""（录音仍入库，只是不挂点位、不生成编号）。
    """
    raw = (text or "").strip()
    if not raw:
        return ""
    candidates = [raw]
    for sep in ("-", "—", "－", "/", "　", " "):
        if sep in raw:
            candidates.extend(p.strip() for p in raw.split(sep) if p.strip())
    try:
        for cand in candidates:
            if cand.isdigit() and len(cand) in (6, 8, 9, 12):
                row = idx_fetch_one(
                    "select code from region where code = :c", {"c": cand})
                if row:
                    return row["code"]
            row = idx_fetch_one(
                "select code from region where name = :n or short_name = :n "
                "order by level limit 1", {"n": cand})
            if row:
                return row["code"]
        # 退一步：按名称模糊匹配（'常德' → 湖南省常德市），取最短名称的那条
        like = "%" + _like_escape(raw) + "%"
        row = idx_fetch_one(
            "select code from region where name like :l or short_name like :l "
            "order by length(name), code limit 1", {"l": like})
        return row["code"] if row else ""
    except Exception:
        return ""


def attach_audio_to_index(record):
    """
    把一条录音挂到 entry_index 的某个 ZI 条目上，并回填音频字段。

    匹配规则（保守，不猜、不打乱别人的编号）：
      1. 该点位 + 该字在 entry_index 里的候选条目；
      2. 首选 IPA 完全一致的（送气符 ' 与 ʰ 视为等价）；
      3. 没有 IPA 或对不上时，只有唯一候选才挂（多音字留空，等人工对齐）；
      4. 挂上后重算该编号的 audio_file（取文件名最小的作主录音）与 audio_count。

    只动这一条录音与它挂到的那个编号，不触发整点位重排，
    所以不会把已有录音的编号搅乱。

    返回 (entry_code, map_method)；挂不上时返回 ("", "")。
    """
    region_code = (record.region_code or "").strip()
    word = (record.word or "").strip()
    if not region_code or not word or not (record.audio_file or "").strip():
        return "", ""

    rows = idx_fetch_all(
        "select code, ipa from entry_index "
        "where category = 'ZI' and region_code = :rc and word = :w",
        {"rc": region_code, "w": word})
    if not rows:
        return "", ""

    ipa = (record.ipa or "").strip()
    code, method = "", ""
    if ipa:
        for r in rows:
            if (r["ipa"] or "") == ipa:
                code, method = r["code"], "精确"
                break
        if not code:
            norm = ipa.replace("'", "ʰ").replace("ʼ", "ʰ")
            for r in rows:
                if (r["ipa"] or "").replace("'", "ʰ").replace("ʼ", "ʰ") == norm:
                    code, method = r["code"], "精确(归一化)"
                    break
    if not code and len(rows) == 1:
        code, method = rows[0]["code"], "唯一"
    if not code:
        return "", ""

    with idx_engine.begin() as conn:
        conn.execute(
            text("update audio_record set entry_code = :c, map_method = :m "
                 "where id = :i"),
            {"c": code, "m": method, "i": record.id})
        agg = conn.execute(
            text("select count(*) as n, min(audio_file) as f from audio_record "
                 "where entry_code = :c and audio_file is not null "
                 "and audio_file != ''"), {"c": code}).mappings().first()
        if agg:
            conn.execute(
                text("update entry_index set audio_file = :f, audio_count = :n "
                     "where code = :c"),
                {"f": agg["f"] or "", "n": agg["n"] or 0, "c": code})
    return code, method


# pos_status 三态的中文说明（供模板展示）
POS_STATUS_TEXT = {
    "已映射": "该读音已唯一对应一条音韵地位",
    "多音字待对齐": "该字有多个中古音地位，待 AI 对应 + 人工核查后补齐",
    "无中古音数据": "源数据无中古音字段（如 D3 手册补入的字）",
    "待录方言读音": "普通话文本，方言读音尚未录入（录入后按对应点位补发编号）",
}

# 词条编号四类（《20261012：编码系统说明.docx》）
CATEGORY_LABEL = {"ZI": "单字", "CI": "短语", "JU": "句子", "YU": "长篇"}


def _like_escape(s):
    """转义 LIKE 特殊字符，防止 % _ 干扰匹配。"""
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ============================================================================
# 路由：方言索引（编号体系，免登录浏览）
# ============================================================================
# 说明：这一组页面直接读 dialect_index.db（entry_index / region / 词表 / 句表 /
# 长篇语料表），按三段式编号组织浏览与检索，是"舍弃拼音主键、以编号为索引"的
# 新映射在网站侧的落地。写入/审核流程暂仍在旧库（dialect.db）上进行。


@app.route("/index/")
def idx_overview():
    """索引总览：统计 + 编号规则 + 点位列表 + 语料入口。"""
    total = idx_fetch_one("select count(*) as n from entry_index")["n"]
    status_rows = idx_fetch_all(
        "select pos_status, count(*) as n from entry_index group by pos_status")
    status_stat = {r["pos_status"]: r["n"] for r in status_rows}

    regions = idx_fetch_all(
        "select r.code, r.name, r.short_name, r.province_name, r.level, r.dialect, "
        "(select count(*) from entry_index e where e.region_code = r.code) as cnt "
        "from region r where r.in_ipa = 1 order by r.province_name, r.code")

    corpus = {
        "phrase": idx_fetch_one("select count(*) as n from phrase_raw")["n"],
        "sentence": idx_fetch_one("select count(*) as n from sentence_raw")["n"],
        "passage": idx_fetch_one("select count(*) as n from passage_raw")["n"],
        "user": idx_fetch_one("select count(*) as n from user")["n"],
    }
    # CI/JU/YU 编码区间（按普通话点位 000000 发放）
    cat_rows = idx_fetch_all(
        "select category, count(*) as n, min(code) as first_code, max(code) as last_code "
        "from entry_index where category != 'ZI' group by category")
    cat_stat = {r["category"]: r for r in cat_rows}
    return render_template(
        "idx_overview.html",
        total=total, status_stat=status_stat,
        regions=regions, corpus=corpus, cat_stat=cat_stat,
        pos_status_text=POS_STATUS_TEXT, category_label=CATEGORY_LABEL)


@app.route("/index/region/<code>")
def idx_region(code):
    """某个方言点的全部发音条目（按编号排序，分页）。"""
    region = idx_fetch_one("select * from region where code = :c", {"c": code})
    if not region:
        flash("没有找到该地区编码：" + code, "danger")
        return redirect(url_for("idx_overview"))

    status = request.args.get("status", "").strip()
    page = request.args.get("page", 1, type=int)
    per = 100
    where = "where region_code = :rc"
    params = {"rc": code}
    if status:
        where += " and pos_status = :st"
        params["st"] = status
    total = idx_fetch_one(
        "select count(*) as n from entry_index " + where, params)["n"]
    rows = idx_fetch_all(
        "select code, category, word, pinyin, ipa, mid_niu, mid_diao, mid_yun, pos_status "
        "from entry_index " + where + " order by code limit :lim offset :off",
        dict(params, lim=per, off=(page - 1) * per))
    pages = max(1, (total + per - 1) // per)
    return render_template(
        "idx_region.html", region=region, rows=rows, status=status,
        page=page, pages=pages, total=total,
        pos_status_text=POS_STATUS_TEXT, category_label=CATEGORY_LABEL)


@app.route("/index/search")
def idx_search():
    """检索：编号 / 字 / 拼音 / IPA / 词语。"""
    q = request.args.get("q", "").strip()
    ftype = request.args.get("type", "all").strip()
    rows = []
    total = 0
    if q:
        like = "%" + _like_escape(q) + "%"
        base_cols = ("select code, category, word, pinyin, ipa, mid_niu, mid_diao, mid_yun, "
                     "pos_status, region_short from entry_index ")
        if ftype == "code":
            sql = base_cols + ("where code = :q or code like :like "
                               "order by code limit 200")
            params = {"q": q, "like": like}
        elif ftype == "word":
            sql = base_cols + "where word = :q order by code limit 200"
            params = {"q": q}
        elif ftype == "pinyin":
            sql = base_cols + ("where pinyin = :q or pinyin_no_tone = :q_nt "
                               "or pinyin like :like order by code limit 200")
            params = {"q": q, "q_nt": strip_tone(q), "like": like}
        elif ftype == "ipa":
            sql = base_cols + "where ipa like :like order by code limit 200"
            params = {"like": like}
        else:
            sql = base_cols + ("where word = :q or pinyin = :q or pinyin_no_tone = :q_nt "
                               "or ipa like :like or code like :like order by code limit 200")
            params = {"q": q, "q_nt": strip_tone(q), "like": like}
        rows = idx_fetch_all(sql, params)
        total = len(rows)
    return render_template(
        "idx_search.html", q=q, ftype=ftype, rows=rows, total=total,
        pos_status_text=POS_STATUS_TEXT, category_label=CATEGORY_LABEL)


@app.route("/index/entry/<path:code>")
def idx_entry(code):
    """单条编号详情：编号解析 + 读音/文本 + 音韵地位 + 溯源。

    四类词条都走这里：ZI 展示 IPA+音韵地位；CI/JU 展示普通话文本；
    YU 的 content 不内联在索引表，按 topic 到 passage_raw 表查找篇章内容
    （topic 是长篇语料的唯一映射键，用户 2026-10-14 定）。
    """
    row = idx_fetch_one("select * from entry_index where code = :c", {"c": code})
    if not row:
        flash("没有找到该编号：" + code, "danger")
        return redirect(url_for("idx_overview"))
    region = idx_fetch_one("select * from region where code = :c",
                           {"c": row["region_code"]})
    # 编号三段拆解
    parts = code.split("-")
    code_parts = {
        "category": parts[0] if len(parts) == 3 else "",
        "region_code": parts[1] if len(parts) == 3 else "",
        "seq": parts[2] if len(parts) == 3 else "",
    }
    # CI/JU/YU 的附加内容（从对应语料表按映射键查找）
    extra = None
    lid = row["legacy_entry_id"]
    if row["category"] == "CI" and lid:
        extra = idx_fetch_one("select pinyin_trans from phrase_raw where id = :i", {"i": lid})
    elif row["category"] == "JU" and lid:
        extra = idx_fetch_one("select word from sentence_raw where id = :i", {"i": lid})
    elif row["category"] == "YU" and lid:
        # 长篇语料：topic 是唯一映射键，按 topic 到 passage_raw 找 content；
        # topic 查不到时退回按源行 id 精确匹配
        extra = idx_fetch_one(
            "select topic, content from passage_raw where topic = :t", {"t": row["word"]})
        if not extra:
            extra = idx_fetch_one(
                "select topic, content from passage_raw where id = :i", {"i": lid})
    # 该条目名下的全部录音（audio_record 按 entry_code 可查）
    recordings = idx_fetch_all(
        "select audio_file, map_method, ipa, dialect_region from audio_record "
        "where entry_code = :c order by audio_file", {"c": code})
    return render_template(
        "idx_entry.html", row=row, region=region, code_parts=code_parts, extra=extra,
        recordings=recordings,
        pos_status_text=POS_STATUS_TEXT, category_label=CATEGORY_LABEL)


@app.route("/index/audio/<path:filename>")
def idx_serve_audio(filename):
    """
    索引页音频播放（免登录）。

    两类来源：
      · 调查录音：single_audio/…、passage_audio/…（相对项目根目录）
      · 用户录音：采集页录制的 wav/webm/m4a 等，落在 static/uploads/ 下，
        文件名没有前缀。2026-11-01 起放行 —— 否则用户刚录的音频即使挂上了
        编号，点播放也是 404。
    """
    if filename.startswith("single_audio/") or filename.startswith("passage_audio/"):
        return send_from_directory(
            os.path.dirname(os.path.abspath(__file__)), filename)
    if "/" in filename or "\\" in filename or filename.startswith("."):
        abort(404)
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


@app.route("/admin/resync", methods=["GET", "POST"])
@login_required
def admin_resync():
    """
    重建索引：把 entry_index 从写入侧源表（entry / dialect_ipa / audio_record /
    phrase_raw / sentence_raw / passage_raw）重新派生一遍。

    用在采集 / 审核通过 / 导入 / 编辑等写入操作之后——entry_index 是派生索引，
    源表改动后需 resync 才一致。GET 显示说明，POST 执行（后台线程跑，避免阻塞）。
    """
    if not getattr(current_user, "is_reviewer", False):
        flash("只有审核员可以重建索引。", "danger")
        return redirect(url_for("idx_overview"))
    if request.method == "POST":
        import threading
        from index_sync import resync_all

        def _run():
            try:
                n = resync_all()
                app.logger.info("索引重建完成：%d 行" % n)
            except Exception as e:  # noqa: BLE001
                app.logger.error("索引重建失败：%s" % e)
        threading.Thread(target=_run, daemon=True).start()
        flash("索引重建已在后台开始（约 1 分钟），稍后刷新页面即可看到最新数据。", "info")
        return redirect(url_for("idx_overview"))
    counts = {
        "entry_index": idx_fetch_one("select count(*) as n from entry_index")["n"],
        "entry": idx_fetch_one("select count(*) as n from entry")["n"],
        "dialect_ipa": idx_fetch_one("select count(*) as n from dialect_ipa")["n"],
        "audio_record": idx_fetch_one("select count(*) as n from audio_record")["n"],
    }
    return render_template("admin_resync.html", counts=counts)


@app.route("/index/corpus/<ctype>")
def idx_corpus(ctype):
    """语料库浏览：phrase 词表 / sentence 句表 / passage 长篇语料（含已发编号）。"""
    page = request.args.get("page", 1, type=int)
    per = 50
    if ctype == "phrase":
        total = idx_fetch_one("select count(*) as n from phrase_raw")["n"]
        rows = idx_fetch_all(
            "select p.id, p.word, p.pinyin, p.pinyin_trans, e.code "
            "from phrase_raw p left join entry_index e "
            "on e.source = 'phrase_raw' and e.legacy_entry_id = p.id "
            "order by p.id limit :lim offset :off",
            {"lim": per, "off": (page - 1) * per})
        title = "词表（短语）"
    elif ctype == "sentence":
        total = idx_fetch_one("select count(*) as n from sentence_raw")["n"]
        rows = idx_fetch_all(
            "select s.id, s.word, e.code "
            "from sentence_raw s left join entry_index e "
            "on e.source = 'sentence_raw' and e.legacy_entry_id = s.id "
            "order by s.id limit :lim offset :off",
            {"lim": per, "off": (page - 1) * per})
        title = "句表"
    elif ctype == "passage":
        total = idx_fetch_one("select count(*) as n from passage_raw")["n"]
        rows = idx_fetch_all(
            "select g.id, g.topic, substr(g.content, 1, 80) as excerpt, e.code "
            "from passage_raw g left join entry_index e "
            "on e.source = 'passage_raw' and e.legacy_entry_id = g.id "
            "order by g.id limit :lim offset :off",
            {"lim": per, "off": (page - 1) * per})
        title = "长篇语料"
    else:
        flash("未知的语料类型", "danger")
        return redirect(url_for("idx_overview"))
    pages = max(1, (total + per - 1) // per)
    return render_template(
        "idx_corpus.html", ctype=ctype, title=title, rows=rows,
        page=page, pages=pages, total=total)


def reviewer_required(f):
    """
    装饰器：要求当前用户必须是审核员。

    装饰器（Decorator）是 Python 中一种特殊的语法，
    用 @装饰器名 放在函数定义前面，可以给函数"增加功能"。
    这里的 @reviewer_required 就相当于给被装饰的函数加了个"门禁"：
    只有审核员能通过，普通用户会被拒绝。

    用法示例：
      @app.route('/admin/review')
      @login_required      # 先检查是否登录
      @reviewer_required    # 再检查是否是审核员
      def review_page():
          ...
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # current_user 是 Flask-Login 提供的，自动指向当前登录的用户
        # 匿名访客没有 is_reviewer 属性，先判断登录态再判断权限
        if not current_user.is_authenticated:
            return redirect(url_for("login", next=request.path))
        if not current_user.is_reviewer:
            flash("您没有审核权限，请联系管理员。", "danger")
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return decorated_function


# ============================================================================
# 路由一：登录相关
# ============================================================================

@app.route("/login", methods=["GET", "POST"])
def login():
    """
    登录页面。

    GET 请求：显示登录表单（用户刚打开登录页）
    POST 请求：处理登录表单提交（用户填好信息点了"登录"按钮）

    为什么要区分 GET 和 POST？
      - GET：浏览器向服务器"要"页面（读取操作）
      - POST：浏览器向服务器"交"数据（写入操作）
      这是 HTTP 协议的设计，让"看"和"写"分开，更安全。
    """
    # 如果用户已经登录了，直接跳转到主页面
    # is_authenticated 是 Flask-Login 提供的属性
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        # 用户提交了登录表单
        account = request.form.get("account", "").strip()
        password = request.form.get("password", "").strip()
        # 身份不再由用户选择：登录后 current_user.is_reviewer 直接取账号自身的属性，
        # 是不是语料贡献人登录进去自然就体现出来了。（原「身份」下拉已按 UI 稿删除）
        # 记住登录状态：用户要求"后台把已登录的人记录下来，下次登录不用重复操作"，
        # 故一律写 remember cookie（默认有效期 365 天），关闭浏览器再访问仍保持登录。

        # 数据验证：账号和密码不能为空
        if not account or not password:
            flash("请输入账号和密码。", "warning")
            return render_template("login.html")

        # 在数据库中查找用户
        # 这里用 account 字段查找，因为用户登录时用的是账号
        user = User.query.filter_by(account=account).first()

        # 验证密码
        # check_password_hash(存库的哈希值, 用户输入的密码)
        # 如果匹配返回 True，不匹配返回 False
        if user is None or not check_password_hash(user.password_hash, password):
            flash("账号或密码不正确。", "danger")
            return render_template("login.html")

        # 登录成功！
        # login_user() 会设置浏览器的 cookie，让后续请求都能识别这个用户；
        # remember=True 额外写一个长期 cookie，下次访问不用重复登录。
        # 同时把最近登录时间写进用户表（"后台记录已登录的人"）。
        user.last_login_at = datetime.utcnow()
        db.session.commit()
        login_user(user, remember=True)

        # next 参数：如果用户是因为访问某个需要登录的页面而被跳转过来的，
        # 登录后应该帮他跳回去，而不是总是去首页
        next_page = request.args.get("next")
        if next_page:
            return redirect(next_page)
        return redirect(url_for("index"))

    # GET 请求 — 显示登录页面
    return render_template("login.html")


@app.route("/logout")
@login_required  # 这个装饰器确保只有登录用户能访问
def logout():
    """登出：清除登录状态，跳回登录页"""
    logout_user()
    flash("您已成功退出登录。", "info")
    return redirect(url_for("login"))


# ============================================================================
# 路由二：注册（两步流程）
#   第一步 /register：基本信息（昵称/账号/密码必填；姓名选填；
#                     邮箱与电话必填其一；短信验证码功能未接入，不再校验）
#   第二步 /register/profile：详细信息（出生年月/籍贯/职业/教育等）
# ============================================================================

def _parse_multi_entries(form, prefix):
    """
    解析前端多条目表单（居住地/能说语言）：
    表单提交同名字段 prefix_region / prefix_detail 各多份，
    返回 [{"region": ..., "detail": ...}, ...]
    """
    regions = form.getlist(prefix + "_region")
    details = form.getlist(prefix + "_detail")
    result = []
    for i, r in enumerate(regions):
        r = r.strip()
        if r:
            detail = details[i].strip() if i < len(details) else ""
            result.append({"region": r, "detail": detail})
    return result


@app.route("/register", methods=["GET", "POST"])
def register():
    """
    注册第一步：基本信息。

    必填项：昵称、账号、密码。
    信息验证：姓名（选填）、邮箱与手机号必填其一（手机号需 11 位数字）。
    短信验证码：后端未接入短信服务，「获取验证码」按钮点击提示"建设中"，
    因此这里不再校验验证码（字段保留兼容旧表单，值忽略）。
    保存成功后自动登录并跳转到第二步（/register/profile）。
    """
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()     # 昵称
        account = request.form.get("account", "").strip()       # 账号
        password = request.form.get("password", "").strip()     # 密码
        real_name = request.form.get("real_name", "").strip()   # 姓名（选填）
        email = request.form.get("email", "").strip()           # 邮箱
        phone = request.form.get("phone", "").strip()           # 电话
        # sms_code：短信功能未接入（见 docstring），不再读取校验

        # =============================================================
        # 三个必填项：昵称 / 账号 / 密码
        # =============================================================
        if not username:
            flash("请输入昵称。", "warning")
            return render_template("register.html")
        if not account:
            flash("请输入账号。", "warning")
            return render_template("register.html")
        if not password:
            flash("请输入密码。", "warning")
            return render_template("register.html")

        # =============================================================
        # 信息验证：邮箱与电话必填其一
        # =============================================================
        if not email and not phone:
            flash("邮箱和手机号码必填其一。", "warning")
            return render_template("register.html")

        if phone:
            if len(phone) != 11 or not phone.isdigit():
                flash("手机号码格式不正确（需 11 位数字）。", "warning")
                return render_template("register.html")

        if email and "@" not in email:
            flash("邮箱格式不正确。", "warning")
            return render_template("register.html")

        # =============================================================
        # 唯一性检查
        # =============================================================
        if User.query.filter_by(account=account).first():
            flash(f"账号 '{account}' 已被注册，请换一个。", "danger")
            return render_template("register.html")
        if phone and User.query.filter_by(phone=phone).first():
            flash("该手机号已被注册。", "danger")
            return render_template("register.html")

        # =============================================================
        # 创建用户并自动登录，进入第二步
        # =============================================================
        user = User(
            username=username,
            account=account,
            real_name=real_name,
            email=email,
            phone=phone,
            password_hash=generate_password_hash(password),
        )
        db.session.add(user)
        db.session.commit()

        # remember=True：与登录一致，下次访问不用重复操作
        login_user(user, remember=True)
        flash("基本信息已保存，请继续填写详细信息。", "success")
        return redirect(url_for("register_profile"))

    # GET 请求 — 显示注册第一步
    return render_template("register.html")


def _save_profile_detail(user, form):
    """保存用户详细信息（注册第二步 / 个人中心补录共用）。"""
    user.birth_month = form.get("birth_month", "").strip()
    user.native_place = form.get("native_place", "").strip()
    user.native_place_detail = form.get("native_place_detail", "").strip()
    user.occupation = form.get("occupation", "").strip()
    user.education = form.get("education", "").strip()
    user.childhood_language = form.get("childhood_language", "").strip()
    user.childhood_caregiver = form.get("childhood_caregiver", "").strip()
    user.lived_places = json.dumps(
        _parse_multi_entries(form, "lived"), ensure_ascii=False
    )
    user.languages_spoken = json.dumps(
        _parse_multi_entries(form, "lang"), ensure_ascii=False
    )
    user.profile_completed = True


def _profile_pf(user):
    """构造个人中心回显用的详细信息字典（pf）。"""
    def load_json(s):
        try:
            data = json.loads(s or "[]")
            return data if isinstance(data, list) else []
        except (ValueError, TypeError):
            return []
    return {
        "birth_month": user.birth_month,
        "native_place": user.native_place,
        "native_place_detail": user.native_place_detail,
        "occupation": user.occupation,
        "education": user.education,
        "childhood_language": user.childhood_language,
        "childhood_caregiver": user.childhood_caregiver,
        "lived_places": load_json(user.lived_places),
        "languages_spoken": load_json(user.languages_spoken),
    }


def _profile_pf_from_form(form):
    """表单校验失败时保留用户已填内容，避免整页重填。"""
    return {
        "birth_month": form.get("birth_month", "").strip(),
        "native_place": form.get("native_place", "").strip(),
        "native_place_detail": form.get("native_place_detail", "").strip(),
        "occupation": form.get("occupation", "").strip(),
        "education": form.get("education", "").strip(),
        "childhood_language": form.get("childhood_language", "").strip(),
        "childhood_caregiver": form.get("childhood_caregiver", "").strip(),
        "lived_places": _parse_multi_entries(form, "lived"),
        "languages_spoken": _parse_multi_entries(form, "lang"),
    }


def _contributor_apply_reason(user):
    """把申请页填写的资料整理成审核页可读的申请说明。"""
    pf = _profile_pf(user)

    def readable_items(items):
        values = []
        for item in items:
            region = (item.get("region") or "").strip()
            detail = (item.get("detail") or "").strip()
            if region or detail:
                values.append(" ".join(part for part in (region, detail) if part))
        return "、".join(values) or "未填写"

    native_place = " ".join(filter(None, [
        pf["native_place"], pf["native_place_detail"],
    ])) or "未填写"
    return "\n".join([
        "申请成为语料贡献人。",
        "本人已补充以下详细信息，愿参与方言资料的采集、整理与核对。",
        f"出生年月：{pf['birth_month'] or '未填写'}",
        f"籍贯：{native_place}",
        f"职业：{pf['occupation'] or '未填写'}",
        f"受教育程度：{pf['education'] or '未填写'}",
        f"幼年语言环境：{pf['childhood_language'] or '未填写'}",
        f"幼年和谁长大：{pf['childhood_caregiver'] or '未填写'}",
        f"居住超过三年的地方：{readable_items(pf['lived_places'])}",
        f"能说的方言：{readable_items(pf['languages_spoken'])}",
    ])


@app.route("/register/profile", methods=["GET", "POST"])
@login_required
def register_profile():
    """
    注册第二步：详细信息。

    出生年月（下拉）/ 籍贯（省市区县下拉+街道自填）/ 职业（自填）/
    受教育程度（下拉六档）为必填（*）；
    幼年语言环境 / 小时候和谁一起长大 / 居住过3年以上地点 /
    能说的语言 为选填（多条目支持 + 号增加）。
    填写完成提交后进入主界面。
    """
    if request.method == "POST":
        _save_profile_detail(current_user, request.form)
        db.session.commit()
        flash("详细信息已保存，欢迎使用方言调查软件！", "success")
        return redirect(url_for("index"))

    # GET 请求 — 显示详细信息表单
    return render_template("register_profile.html")


# ============================================================================
# 路由三：主页面
# ============================================================================

# 首页地图气泡。坐标取自 Figma 409×262 画板，top 在模板中统一减去
# 顶部 25 个设计像素，因为站点已有全局顶栏。
HOME_MAP_SPOTS = (
    {"name": "安徽省安庆市潜山市", "code": "340824", "left": 287, "top": 163, "width": 41, "kind": "pill"},
    {"name": "安徽省阜阳市", "code": "341200", "left": 251, "top": 165, "width": 29, "kind": "pill"},
    {"name": "山东省德州市乐陵市", "code": "371481", "left": 277, "top": 142, "width": 39, "kind": "pill"},
    {"name": "山东省菏泽市", "code": "371700", "left": 263, "top": 153, "width": 28, "kind": "pill"},
    {"name": "江西省南昌市", "code": "360100", "left": 259, "top": 176, "width": 28, "kind": "pill"},
    {"name": "江西省宜春市", "code": "360900", "left": 263, "top": 190, "width": 28, "kind": "pill"},
    {"name": "河北省邯郸市", "code": "130400", "left": 323, "top": 105, "width": 28, "kind": "pill"},
    {"name": "河南省信阳市", "code": "411500", "left": 273, "top": 116, "width": 28, "kind": "pill"},
    {"name": "河南省漯河市", "code": "411100", "left": 277, "top": 128, "width": 28, "kind": "pill"},
    {"name": "河南省濮阳市", "code": "410900", "left": 307, "top": 129, "width": 28, "kind": "pill"},
    {"name": "河北省邯郸市大名县", "code": "130425", "left": 261, "top": 97, "width": 41, "kind": "pill"},
    {"name": "河北省石家庄市新乐市", "code": "130184", "left": 307, "top": 116, "width": 43, "kind": "pill"},
    {"name": "浙江省宁波市慈溪县周巷镇", "code": "33028201", "left": 295, "top": 175, "width": 52, "kind": "pill"},
    {"name": "辽宁省沈阳市大东区", "code": "210104", "left": 305, "top": 95, "width": 40, "kind": "pill"},
    {"name": "河北省邢台市威县", "code": "130533", "left": 282, "top": 106, "width": 35, "kind": "pill"},
    {"name": "广东省汕头市", "code": "440500", "left": 239, "top": 212, "width": 28, "kind": "pill"},
    {"name": "福建省泉州市", "code": "350500", "left": 253, "top": 201, "width": 29, "kind": "pill"},
    {"name": "贵州省毕节市", "code": "522400", "left": 155, "top": 203, "width": 28, "kind": "pill"},
    {"name": "广东省江门市", "code": "440700", "left": 184, "top": 212, "width": 28, "kind": "pill"},
    {"name": "内蒙古自治区赤峰市", "code": "150400", "left": 295, "top": 188, "width": 39, "kind": "pill"},
    {"name": "甘肃省定西市漳县", "code": "621125", "left": 289, "top": 201, "width": 36, "kind": "pill"},
    {"name": "宁夏回族自治区银川市永宁县胜利乡胜利村", "code": "64012101", "left": 269, "top": 214, "width": 80, "kind": "pill"},

    {"name": "云阳县", "code": "500235", "left": 173, "top": 100, "width": 21, "kind": "pin"},
    {"name": "新化县", "code": "431322", "left": 199, "top": 157, "width": 21, "kind": "pin"},
    {"name": "浏阳市", "code": "430181", "left": 237, "top": 142, "width": 21, "kind": "pin"},
    {"name": "竹溪县", "code": "420324", "left": 175, "top": 81, "width": 21, "kind": "pin"},
    {"name": "竹山县", "code": "420323", "left": 197, "top": 98, "width": 21, "kind": "pin"},
    {"name": "丹江口市", "code": "420381", "left": 204, "top": 79, "width": 27, "kind": "pin"},
    {"name": "万州区", "code": "500101", "left": 151, "top": 110, "width": 21, "kind": "pin"},
    {"name": "合川区", "code": "500117", "left": 138, "top": 142, "width": 21, "kind": "pin"},
    {"name": "衡阳市", "code": "430400", "left": 229, "top": 178, "width": 21, "kind": "pin"},
    {"name": "常德市", "code": "430700", "left": 207, "top": 148, "width": 21, "kind": "pin"},
    {"name": "邵东县", "code": "430521", "left": 209, "top": 177, "width": 21, "kind": "pin"},
    {"name": "武冈市", "code": "430581", "left": 192, "top": 182, "width": 21, "kind": "pin"},
    {"name": "洞庭村", "code": "43058101", "left": 182, "top": 190, "width": 21, "kind": "pin"},
    {"name": "黔江区", "code": "500114", "left": 159, "top": 148, "width": 21, "kind": "pin"},
    {"name": "湘西土家族苗族自治州", "code": "433100", "left": 162, "top": 157, "width": 30, "kind": "pin pin--large"},
    {"name": "麻城市", "code": "421181", "left": 243, "top": 100, "width": 21, "kind": "pin"},
    {"name": "大冶市", "code": "420281", "left": 242, "top": 118, "width": 21, "kind": "pin"},
    {"name": "恩施州", "code": "422800", "left": 181, "top": 137, "width": 21, "kind": "pin"},
    {"name": "利川市区", "code": "42280201", "left": 189, "top": 116, "width": 26, "kind": "pin"},
    {"name": "利川谋道", "code": "42280202", "left": 216, "top": 117, "width": 27, "kind": "pin"},
    {"name": "建始县", "code": "422822", "left": 210, "top": 110, "width": 21, "kind": "pin"},
    {"name": "宣恩县", "code": "422825", "left": 193, "top": 108, "width": 20, "kind": "pin"},
    {"name": "恩施市六角亭", "code": "42280101", "left": 194, "top": 123, "width": 37, "kind": "pin"},
    {"name": "恩施市红土乡", "code": "42280102", "left": 195, "top": 131, "width": 37, "kind": "pin"},
)

# 地图内每个方言点的红点位置（Figma 409×262 画板坐标）。
HOME_MAP_SPOT_DOTS = {
    "竹溪县": (191, 94),
    "竹山县": (197, 95),
    "丹江口市": (212, 94),
    "云阳县": (182, 116),
    "万州区": (177, 119),
    "合川区": (146, 130),
    "黔江区": (175, 140),
    "麻城市": (257, 114),
    "大冶市": (257, 129),
    "恩施州": (180, 131),
    "利川市区": (178, 133),
    "利川谋道": ((182, 128), (182, 131)),
    "建始县": (189, 124),
    "宣恩县": (188, 133),
    "恩施市六角亭": (189, 129),
    "恩施市红土乡": (189, 129),
    "常德市": (214, 141),
    "浏阳市": (243, 154),
    "湘西土家族苗族自治州": (193, 151),
    "新化县": (209, 171),
    "邵东县": (215, 171),
    "衡阳市": (229, 176),
    "武冈市": (203, 176),
    "洞庭村": (203, 179),
}


def _build_home_map_spots():
    """预计算模板需要的百分比和红点坐标，避免复杂表达式写在 HTML 属性中。"""
    rendered = []
    for source in HOME_MAP_SPOTS:
        spot = dict(source)
        is_pin = "pin" in spot["kind"]
        is_large_pin = "pin--large" in spot["kind"]
        height = 19 if is_large_pin else (9 if is_pin else 7)
        raw_dots = HOME_MAP_SPOT_DOTS.get(spot["name"])
        if not raw_dots:
            dots = []
        elif isinstance(raw_dots[0], (int, float)):
            dots = [raw_dots]
        else:
            dots = list(raw_dots)
        spot.update({
            "has_dot": bool(dots),
            "dots_json": json.dumps(
                [{"x": x - 6, "y": y - 29} for x, y in dots],
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            "bubble_x": round(spot["left"] - 6 + spot["width"] / 2, 3),
            "bubble_y": round(spot["top"] - 29 + height / 2, 3),
            "left_percent": round((spot["left"] - 6) / 397.6 * 100, 3),
            "top_percent": round((spot["top"] - 29) / 193 * 100, 3),
            "width_percent": round(spot["width"] / 397.6 * 100, 3),
        })
        rendered.append(spot)
    return tuple(rendered)


HOME_MAP_RENDER_SPOTS = _build_home_map_spots()


def _label_region_name(region):
    """优先用地区简称，避免首页气泡文字过长。"""
    return (region.get("short_name") or region.get("name") or "").strip()


POINT_KIND_META = {
    "char": {"label": "单字", "icon": "字", "category": "ZI"},
    "phrase": {"label": "短语", "icon": "词"},
    "sentence": {"label": "句子", "icon": "句"},
    "passage": {"label": "长篇语料", "icon": "篇"},
}


def _point_char_audio_files(row):
    """读取某一条点位单字对应的真实录音，按编号优先、同字同点兜底。"""
    files = []
    seen = set()

    def add(audio_row):
        filename = (audio_row.get("audio_file") or "").strip()
        if not filename or filename in seen:
            return
        seen.add(filename)
        files.append({
            "audio_file": filename,
            "ipa": audio_row.get("ipa") or "",
            "ipa_sheng": audio_row.get("ipa_sheng") or "",
            "ipa_yun": audio_row.get("ipa_yun") or "",
            "ipa_diao": audio_row.get("ipa_diao") or "",
        })

    code = (row.get("code") or "").strip()
    if code:
        for audio_row in idx_fetch_all(
            "select audio_file, ipa, ipa_sheng, ipa_yun, ipa_diao "
            "from audio_record "
            "where category = 'single_char' and entry_code = :code "
            "and trim(coalesce(audio_file, '')) != '' "
            "order by id limit 4",
            {"code": code},
        ):
            add(audio_row)

    region_code = (row.get("region_code") or "").strip()
    word = (row.get("word") or "").strip()
    if region_code and word:
        for audio_row in idx_fetch_all(
            "select audio_file, ipa, ipa_sheng, ipa_yun, ipa_diao "
            "from audio_record "
            "where category = 'single_char' and region_code = :region_code "
            "and word = :word and trim(coalesce(audio_file, '')) != '' "
            "order by id limit 4",
            {"region_code": region_code, "word": word},
        ):
            add(audio_row)

    if not files and (row.get("audio_file") or "").strip():
        add({
            "audio_file": row["audio_file"],
            "ipa": row.get("ipa") or "",
            "ipa_sheng": row.get("ipa_sheng") or "",
            "ipa_yun": row.get("ipa_yun") or "",
            "ipa_diao": row.get("ipa_diao") or "",
        })
    return files


def _point_char_sequence(region_code, limit=1):
    """随机取指定方言点的字；有完整拼音和录音的记录优先。"""
    limit = max(1, min(int(limit or 1), 80))
    rows = idx_fetch_all(
        "select code, word, pinyin, shengmu, yunmu, shengdiao, ipa, "
        "ipa_sheng, ipa_yun, ipa_diao, region_code, region_name, "
        "old_niu, old_yun, gu_shengmu, gu_yunmu, "
        "mid_she, mid_deng, mid_hu, mid_diao, mid_yun, mid_niu, "
        "fanqie_shang, fanqie_xia, audio_file, audio_count, legacy_entry_id "
        "from entry_index "
        "where region_code = :code and category = 'ZI' "
        "and trim(coalesce(word, '')) != '' "
        "order by "
        "  case "
        "    when trim(coalesce(audio_file, '')) != '' "
        "         and trim(coalesce(pinyin, '')) != '' "
        "         and trim(coalesce(shengmu, '')) != '' "
        "         and trim(coalesce(yunmu, '')) != '' "
        "         and trim(coalesce(shengdiao, '')) != '' then 0 "
        "    when trim(coalesce(audio_file, '')) != '' then 1 "
        "    when trim(coalesce(pinyin, '')) != '' "
        "         and trim(coalesce(shengmu, '')) != '' "
        "         and trim(coalesce(yunmu, '')) != '' "
        "         and trim(coalesce(shengdiao, '')) != '' then 2 "
        "    else 3 "
        "  end, "
        "  random() "
        "limit :limit",
        {"code": region_code, "limit": limit},
    )

    if not rows:
        # 纯录音点位在 entry_index 中没有 ZI 条目；回退到旧 entry 表补
        # 拼音、声韵调，录音仍严格限定在当前点位。
        fallback_rows = idx_fetch_all(
            "select a.word, a.audio_file, a.ipa, a.ipa_sheng, a.ipa_yun, "
            "a.ipa_diao, coalesce(a.entry_code, '') as code, "
            "coalesce(e.pinyin, '') as pinyin, "
            "coalesce(e.shengmu, '') as shengmu, "
            "coalesce(e.yunmu, '') as yunmu, "
            "coalesce(e.shengdiao, '') as shengdiao, "
            "coalesce(e.old_niu, '') as old_niu, "
            "coalesce(e.old_yun, '') as old_yun, "
            "coalesce(e.gu_shengmu, '') as gu_shengmu, "
            "coalesce(e.gu_yunmu, '') as gu_yunmu, "
            "coalesce(e.mid_she, '') as mid_she, "
            "coalesce(e.mid_deng, '') as mid_deng, "
            "coalesce(e.mid_hu, '') as mid_hu, "
            "coalesce(e.mid_diao, '') as mid_diao, "
            "coalesce(e.mid_yun, '') as mid_yun, "
            "coalesce(e.mid_niu, '') as mid_niu, "
            "coalesce(e.fanqie_shang, '') as fanqie_shang, "
            "coalesce(e.fanqie_xia, '') as fanqie_xia, "
            "'' as region_name, :region_code as region_code, 0 as audio_count, "
            "e.id as legacy_entry_id "
            "from audio_record a "
            "left join entry e on e.id = a.target_id "
            "where a.region_code = :region_code "
            "and a.category = 'single_char' "
            "and trim(coalesce(a.audio_file, '')) != '' "
            "order by "
            "  case when trim(coalesce(e.pinyin, '')) != '' then 0 else 1 end, "
            "  random() "
            "limit :limit",
            {"region_code": region_code, "limit": limit},
        )
        rows = fallback_rows

    for row in rows:
        row["audio_files"] = _point_char_audio_files(row)
        if row["audio_files"]:
            row["audio_file"] = row["audio_files"][0]["audio_file"]
        row["pinyin"] = (row.get("pinyin") or "").strip()
        row["shengmu"] = (row.get("shengmu") or "").strip()
        row["yunmu"] = (row.get("yunmu") or "").strip()
        row["shengdiao"] = (row.get("shengdiao") or "").strip()
        row["ipa"] = (row.get("ipa") or "").strip()
        row["old"] = (
            (row.get("old_niu") or "") + (row.get("old_yun") or "")
        ).strip()
        row["mid"] = (
            (row.get("mid_she") or "")
            + (row.get("mid_deng") or "")
            + (row.get("mid_hu") or "")
            + (row.get("mid_diao") or "")
            + (row.get("mid_yun") or "")
            + (row.get("mid_niu") or "")
        ).strip()
    return rows


def _point_phrase_sequence(limit=24):
    """全库随机取短语；只展示短语、拼音和可选录音。"""
    limit = max(1, min(int(limit or 1), 80))
    rows = idx_fetch_all(
        "select p.id, p.word, p.pinyin, p.pinyin_trans "
        "from phrase_raw p "
        "where trim(coalesce(p.word, '')) != '' "
        "and trim(coalesce(p.pinyin, '')) != '' "
        "order by random() limit :limit",
        {"limit": limit},
    )
    for row in rows:
        audio_row = idx_fetch_one(
            "select audio_file from audio_record "
            "where category = 'phrase' "
            "and trim(coalesce(audio_file, '')) != '' "
            "and (target_id = :target_id or word = :word) "
            "order by case when target_id = :target_id then 0 else 1 end, id "
            "limit 1",
            {"target_id": row["id"], "word": row["word"]},
        )
        row["audio_file"] = audio_row["audio_file"] if audio_row else ""
        row["audio_files"] = (
            [{"audio_file": row["audio_file"]}] if row.get("audio_file") else []
        )
    return rows


def _point_sentence_sequence(limit=24):
    """全库随机取句子，不按方言点过滤。"""
    limit = max(1, min(int(limit or 1), 80))
    rows = idx_fetch_all(
        "select s.id, s.word "
        "from sentence_raw s "
        "where trim(coalesce(s.word, '')) != '' "
        "order by random() limit :limit",
        {"limit": limit},
    )
    for row in rows:
        audio_row = idx_fetch_one(
            "select audio_file from audio_record "
            "where category = 'sentence' "
            "and trim(coalesce(audio_file, '')) != '' "
            "and (target_id = :target_id or word = :word) "
            "order by case when target_id = :target_id then 0 else 1 end, id "
            "limit 1",
            {"target_id": row["id"], "word": row["word"]},
        )
        row["audio_file"] = audio_row["audio_file"] if audio_row else ""
        row["audio_files"] = (
            [{"audio_file": row["audio_file"]}] if row.get("audio_file") else []
        )
    return rows


def _point_passage_sequence(limit=8):
    """全库随机取长篇语料，并挂上该篇所有可用录音。"""
    limit = max(1, min(int(limit or 1), 30))
    rows = idx_fetch_all(
        "select p.id, p.topic, p.content, "
        "(select count(*) from audio_record a "
        " where a.category = 'passage' "
        " and trim(coalesce(a.audio_file, '')) != '' "
        " and (a.target_id = p.id or a.word = p.topic)) as audio_count "
        "from passage_raw p "
        "where trim(coalesce(p.content, '')) != '' "
        "order by audio_count desc, random() limit :limit",
        {"limit": limit},
    )

    for row in rows:
        audio_rows = idx_fetch_all(
            "select audio_file from audio_record "
            "where category = 'passage' "
            "and trim(coalesce(audio_file, '')) != '' "
            "and (target_id = :target_id or word = :topic) "
            "order by case when target_id = :target_id then 0 else 1 end, id",
            {"target_id": row["id"], "topic": row["topic"]},
        )
        seen = set()
        row["audio_files"] = []
        for audio_row in audio_rows:
            filename = (audio_row.get("audio_file") or "").strip()
            if filename and filename not in seen:
                seen.add(filename)
                row["audio_files"].append({"audio_file": filename})
    return rows


@app.route("/dialect-point/<code>")
def dialect_point(code):
    """方言点随机数据展示页。

    字严格按当前方言点抽取，并优先带拼音与录音；词、句、长篇语料
    按需求从各自总库随机抽取，不限制方言点。
    """
    region = idx_fetch_one("select * from region where code = :c", {"c": code})
    if not region:
        abort(404)

    char_records = _point_char_sequence(code, limit=1)
    phrase_records = _point_phrase_sequence(limit=1)
    sentence_records = _point_sentence_sequence(limit=1)
    passage_records = _point_passage_sequence(limit=1)

    return render_template(
        "dialect_point.html",
        region=region,
        region_label=_label_region_name(region),
        char_record=char_records[0] if char_records else None,
        phrase_record=phrase_records[0] if phrase_records else None,
        sentence_record=sentence_records[0] if sentence_records else None,
        passage_record=passage_records[0] if passage_records else None,
        kind_meta=POINT_KIND_META,
    )


@app.route("/dialect-point/<code>/more/<kind>")
def dialect_point_more(code, kind):
    """方言点四类数据详情：字按点位取，其余三类全库随机。"""
    if kind not in POINT_KIND_META:
        abort(404)
    region = idx_fetch_one(
        "select code, name, short_name, dialect, type from region where code = :c",
        {"c": code},
    )
    if not region:
        abort(404)

    if kind == "char":
        records = _point_char_sequence(code, limit=24)
    elif kind == "phrase":
        records = _point_phrase_sequence(limit=24)
    elif kind == "sentence":
        records = _point_sentence_sequence(limit=24)
    else:
        records = _point_passage_sequence(limit=8)

    return render_template(
        "dialect_point_more.html",
        region=region,
        region_label=_label_region_name(region),
        kind=kind,
        kind_meta=POINT_KIND_META,
        records=records,
    )


@app.route("/")
@app.route("/index")
def index():
    """
    主页面 — 访客打开网站看到的第一个页面（免登录）。

    首页展示湘鄂渝方言地图：地图气泡进入对应方言点的随机数据页；
    左侧查询 / 采集 / 个人中心入口保持原路由，审核员额外显示审核后台。
    """
    return render_template(
        "index.html",
        home_map_spots=HOME_MAP_RENDER_SPOTS,
    )


# ============================================================================
# 路由四：语料贡献者申请（投票制）
# ============================================================================

@app.route("/contributor/apply", methods=["GET", "POST"])
@login_required
def contributor_apply():
    """
    语料贡献者申请页面。

    普通用户（is_reviewer=0）按设计稿补充出生年月、籍贯、职业及语言背景后
    提交申请；资料会同步保存到个人信息，并整理成审核说明供贡献人投票。
    """
    # 已是语料贡献人 → 无需申请
    if current_user.is_reviewer:
        flash("您已经是语料贡献人，无需申请。", "info")
        return redirect(url_for("index"))

    # 已有待审核申请 → 不能重复提交
    existing = ContributorApply.query.filter_by(
        applicant_id=current_user.id, status="pending"
    ).first()
    if existing:
        flash("您已提交过申请，正在等待语料贡献人投票。", "info")
        return redirect(url_for("index"))

    if request.method == "POST":
        # 新版申请页提交的是详细资料；保留旧版 reason 直传分支以兼容已有调用。
        if request.form.get("form_type") == "contributor_apply":
            birth_month = request.form.get("birth_month", "").strip()
            native_place = request.form.get("native_place", "").strip()
            occupation = request.form.get("occupation", "").strip()
            if not birth_month or not native_place or not occupation:
                flash("请补充出生年月、籍贯和职业。", "warning")
                return render_template(
                    "contributor_apply.html",
                    pf=_profile_pf_from_form(request.form),
                )

            _save_profile_detail(current_user, request.form)
            reason = _contributor_apply_reason(current_user)
        else:
            reason = request.form.get("reason", "").strip()
            if len(reason) < 100:
                flash(
                    f"申请原因/个人自述不能少于 100 字（当前 {len(reason)} 字）。",
                    "warning",
                )
                return render_template(
                    "contributor_apply.html",
                    pf=_profile_pf(current_user),
                )

        apply = ContributorApply(applicant_id=current_user.id, reason=reason)
        db.session.add(apply)
        db.session.commit()
        flash("申请已提交，已发送给所有语料贡献人进行投票。", "success")
        return redirect(url_for("index"))

    return render_template(
        "contributor_apply.html",
        pf=_profile_pf(current_user),
    )


@app.route("/contributor/review")
@login_required
@reviewer_required
def contributor_review():
    """
    语料贡献者申请列表 — 仅语料贡献人可访问。

    支持按状态筛选：pending（待投票，默认）/ approved（已通过）/ rejected（已拒绝）。
    待投票的展示完整申请人信息与投票按钮；已处理的展示历史概要。
    """
    status = request.args.get("status", "pending").strip()
    if status not in ("pending", "approved", "rejected"):
        status = "pending"

    applies = ContributorApply.query.filter_by(status=status).order_by(
        ContributorApply.created_at.desc()
    ).all()

    items = []
    for ap in applies:
        user = User.query.get(ap.applicant_id)
        my_vote = ap.votes.filter_by(voter_id=current_user.id).first()
        items.append({
            "apply": ap,
            "user": user,
            "my_vote": my_vote.vote if my_vote else "",
            "entry_count": Entry.query.filter_by(
                contributor_id=ap.applicant_id
            ).count() if user else 0,
            "record_count": DialectRecord.query.filter_by(
                contributor_id=ap.applicant_id
            ).count() if user else 0,
        })

    # 当前贡献者总数（用于显示还需多少票）
    total_reviewers = User.query.filter_by(is_reviewer=True).count()
    # 需要同意票数：总数的一半及以上（ceil）
    need_approve = (total_reviewers + 1) // 2

    return render_template(
        "contributor_review.html",
        items=items,
        total_reviewers=total_reviewers,
        need_approve=need_approve,
        current_status=status,
    )


@app.route("/contributor/vote/<int:apply_id>", methods=["POST"])
@login_required
@reviewer_required
def contributor_vote(apply_id):
    """
    语料贡献者对申请投票（同意/拒绝）。

    通过判定：同意票数 ≥ 当前语料贡献者总数的一半 → 通过，
    申请人 is_reviewer 置为 1；全部贡献者都投完票仍未过半 → 拒绝。
    """
    ap = ContributorApply.query.get_or_404(apply_id)
    if ap.status != "pending":
        flash("该申请已处理完成，无法再投票。", "warning")
        return redirect(url_for("contributor_review"))

    vote = request.form.get("vote", "").strip()
    if vote not in ("approve", "reject"):
        flash("无效的投票操作。", "warning")
        return redirect(url_for("contributor_review"))

    # 去重：同一人不能重复投票
    if ap.votes.filter_by(voter_id=current_user.id).first():
        flash("您已对本申请投过票，不能重复投票。", "warning")
        return redirect(url_for("contributor_review"))

    db.session.add(ContributorVote(
        apply_id=ap.id, voter_id=current_user.id, vote=vote
    ))
    db.session.flush()

    # 当前语料贡献者总数（投票时刻）
    total_reviewers = User.query.filter_by(is_reviewer=True).count()
    approve_count = ap.approve_count

    if approve_count * 2 >= total_reviewers:
        # 同意票达到总数一半及以上 → 通过
        ap.status = "approved"
        user = User.query.get(ap.applicant_id)
        if user:
            user.is_reviewer = True
        db.session.commit()
        flash(
            f"该申请人已获得 {approve_count}/{total_reviewers} 票（≥半数），"
            f"已通过并成为语料贡献人。",
            "success",
        )
    elif ap.vote_count >= total_reviewers:
        # 所有贡献者都投完票但同意未过半数 → 拒绝
        ap.status = "rejected"
        db.session.commit()
        flash("所有语料贡献人都已投票但同意票未达半数，该申请已拒绝。", "info")
    else:
        db.session.commit()
        flash(f"投票已记录（当前同意 {approve_count}/{total_reviewers}，仍需更多票）。", "info")

    return redirect(url_for("contributor_review"))


# ============================================================================
# 路由四：个人信息
# ============================================================================

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """个人信息页面 — 查看和修改个人信息 + 补录详细信息"""
    if request.method == "POST":
        # 详细信息表单（个人中心补录/修改，与注册第二步同格式）
        if request.form.get("form_type") == "detail":
            _save_profile_detail(current_user, request.form)
            db.session.commit()
            flash("详细信息已保存。", "success")
            return redirect(url_for("profile"))

        # 基本信息表单（昵称/电话/密码）
        new_username = request.form.get("username", "").strip()
        new_phone = request.form.get("phone", "").strip()
        new_password = request.form.get("new_password", "").strip()
        old_password = request.form.get("old_password", "").strip()

        if new_username:
            current_user.username = new_username

        if new_phone:
            current_user.phone = new_phone

        # 修改密码需要先验证旧密码
        if new_password:
            if not check_password_hash(current_user.password_hash, old_password):
                flash("旧密码不正确，密码修改失败。", "danger")
                return redirect(url_for("profile"))
            current_user.password_hash = generate_password_hash(new_password)
            flash("密码修改成功。", "success")

        db.session.commit()
        flash("个人信息已更新。", "success")
        return redirect(url_for("profile"))

    # GET 请求 — 显示当前信息
    # 统计当前用户贡献的数据量
    my_entries = Entry.query.filter_by(contributor_id=current_user.id).count()
    my_records = DialectRecord.query.filter_by(
        contributor_id=current_user.id
    ).count()
    return render_template(
        "profile.html",
        my_entries=my_entries,
        my_records=my_records,
        pf=_profile_pf(current_user),
    )


# ============================================================================
# 路由五：搜索与查询（核心功能）
# ============================================================================

@app.route("/search", methods=["GET", "POST"])
def search():
    """
    搜索页面 — 方言数据的核心查询入口（免登录）。

    支持两种搜索模式：
      1. 条目搜索：按词条名称搜索
      2. 国际音标（IPA）搜索：按注音搜索同音字

    搜索流程：
      用户选类别（单字/短语/句子/长篇语料）→ 输入关键词 → 显示结果
    """
    # 从 URL 参数中获取搜索模式
    # request.args 是 URL 中 ? 后面的参数
    # 比如 /search?mode=ipa → mode 的值为 'ipa'
    search_mode = request.args.get("mode", "entry")  # 默认是条目搜索
    if search_mode == "compare":
        return redirect(url_for("mid_compare_regions"))
    # 回显参数（重新选择行政区后回到查询页时保留之前的选择）
    prev_keyword = request.args.get("keyword", "").strip()
    prev_category = request.args.get("category", "").strip()

    # 行政区 → 方言转换表（湘鄂渝过渡地带置顶，用户 2026-10-20 要求）
    region_map = region_map_priority()
    # URL 带 region 参数 → 更新记忆；否则用 session 里记住的区域，
    # 这样在"按词条/国际音标/拼音"三种搜索之间切换时，当前查询区域保持不变。
    url_region = request.args.get("region", "").strip()
    if url_region:
        session["search_region"] = url_region
    prev_region = session.get("search_region", "").strip()

    # 计算当前已选行政区的方言信息（供三种搜索模式展示"当前查询区域"）
    region_info = None
    if prev_region:
        for item in region_map:
            if item["region"] == prev_region:
                region_info = item
                break

    return render_template(
        "search.html",
        search_mode=search_mode,
        prev_region=prev_region,
        prev_keyword=prev_keyword,
        prev_category=prev_category,
        region_map=region_map,
        region_info=region_info,
        # 声母对比表用：标记哪些行政区已有方言记音数据
        ipa_regions=get_ipa_region_set(),
    )


@app.route("/search/select-region")
def select_region():
    """
    选择查询的行政区 — 条目搜索的第一步。

    展示全部行政区（59 个）气泡，点击某个行政区后跳转到查询页面，
    并按该行政区对应的方言进行检索。

    2026-10-20 用户要求：湖南/湖北/重庆（湘鄂渝过渡地带）放在最前面，
    模板里用 xeyu_count 切出两组并各加一个分组标签。
    """
    # 回显参数（从查询页/结果页跳来时保留关键词与类别）
    prev_keyword = request.args.get("keyword", "").strip()
    prev_category = request.args.get("category", "").strip()

    # 行政区表：湘鄂渝置顶（用户 2026-10-20 要求）
    region_map = region_map_priority()
    xeyu_count = sum(1 for it in region_map if is_xiang_e_yu_region(it["region"]))

    return render_template(
        "select_region.html",
        region_map=region_map,
        xeyu_count=xeyu_count,
        prev_keyword=prev_keyword,
        prev_category=prev_category,
    )


# ===========================================================================
# 古今声母对比表（声母对比表）
# ---------------------------------------------------------------------------
# 数据来源：dialect_ipa（各地方言记音，行=调查条目） × entry（中古音六字段）
# 归类规则（用户 2026-10-07 定案）：穷举 —— 该字的每个读音，
#   都计入该字所有有效中古音地位对应的列。
# ===========================================================================
# 中古声母分组：组 → 母（沿用《方言调查字表》的分组习惯）
NIU_GROUPS = [
    ("幫組", ["幫", "滂", "並", "明"]),
    ("非組", ["非", "敷", "奉", "微"]),
    ("端組", ["端", "透", "定"]),
    ("泥組", ["泥", "來"]),
    ("精組", ["精", "清", "從", "心", "邪"]),
    ("知組", ["知", "徹", "澄"]),
    ("莊組", ["莊", "初", "崇", "生"]),
    ("章組", ["章", "昌", "船", "書", "禪"]),
    ("日組", ["日"]),
    ("見組", ["見", "溪", "群", "疑"]),
    ("曉組", ["曉", "匣"]),
    ("影組", ["影", "云", "以"]),
]

# 四类声母（决定批注文案与是否拆平仄）
NIU_CLASS = {
    "全清": ["幫", "非", "端", "知", "精", "莊", "章", "見", "心", "生", "書", "曉", "影"],
    "次清": ["滂", "敷", "透", "徹", "清", "初", "昌", "溪"],
    "全浊": ["並", "奉", "定", "澄", "從", "崇", "船", "群", "邪", "禪", "匣"],
    "次浊": ["明", "微", "泥", "來", "日", "疑", "云", "以"],
}
# 全浊母按古调分「平 / 仄」两栏 —— 浊音清化规律的核心
QUAN_ZHUO = set(NIU_CLASS["全浊"])

GROUP_NOTES = {
    "幫組": "幫、滂、並、明。重唇音（双唇），现代方言多读 p / pʰ / m。",
    "非組": "非、敷、奉、微。轻唇音（唇齿），由幫組在「合口三等」条件下分化而来，现代多读 f / v / ø。",
    "端組": "端、透、定。舌頭音（舌尖中），现代多读 t / tʰ。",
    "泥組": "泥、來。鼻音与边音。中古「泥（娘）」与「來」在现代方言中多合流或部分相混。",
    "精組": "精、清、從、心、邪。齿頭音（舌尖前），在细音前多颚化为 tɕ / tɕʰ / ɕ。",
    "知組": "知、徹、澄。舌上音（舌尖后），现代多与莊組、章組合流为 tʂ / tʂʰ / ʂ。",
    "莊組": "莊、初、崇、生。正齿音二等（照二），现代多读 tʂ / tʂʰ / ʂ。",
    "章組": "章、昌、船、書、禪。正齿音三等（照三），现代多并入莊組或读 ts / s。",
    "日組": "日。鼻擦音，现代多读 z / ʐ / ȵ / l 等。",
    "見組": "見、溪、群、疑。牙音（舌根），在细音前多颚化为 tɕ / tɕʰ / ɕ。",
    "曉組": "曉、匣。喉音（舌根擦音），现代多读 x / h / ɕ。",
    "影組": "影、云、以。喉塞音与半元音，现代多读零声母 ø。",
}

CLASS_NOTES = {
    "全清": "全清声母（不送气清音），现代多读不送气清音或相应擦音。",
    "次清": "次清声母（送气清音），现代多读送气清音。",
    "全浊": "全浊声母。清化规律：平声多读送气清音，仄声多读不送气清音。",
    "次浊": "次浊声母（鼻音、边音、半元音），现代多读鼻音 / 边音 / 零声母。",
}


def get_niu_class(niu):
    for k, v in NIU_CLASS.items():
        if niu in v:
            return k
    return ""


def get_niu_note(niu):
    cls = get_niu_class(niu)
    return "%s母 —— %s" % (niu, CLASS_NOTES.get(cls, ""))


def load_region_map():
    """读取行政区 → 方言 转换表。"""
    with open(os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "static", "js", "dialect_region_map.json"),
            encoding="utf-8") as fp:
        return json.load(fp)


# ---------------------------------------------------------------------------
# 湘鄂渝过渡地带（项目核心区域：湖南 / 湖北 / 重庆）
# 用户 2026-10-20 要求（反馈源 bug #5）：
#   ① 首页选介区三省各随机一个行政方言区，刷新可换点换字；
#   ② 查询界面「选择行政区」把湘鄂渝放在前面；
#   ③ 未选行政区时检索结果湘鄂渝优先，并加"湘鄂渝过渡地带"前缀标识。
# ---------------------------------------------------------------------------
XIANG_E_YU_PROVINCES = ("湖南省", "湖北省", "重庆市")


def is_xiang_e_yu_region(region):
    """是否湘鄂渝过渡地带（湖南/湖北/重庆）的行政区。"""
    return any((region or "").startswith(p) for p in XIANG_E_YU_PROVINCES)


def _province_rank(region):
    """省份排序权重：湖南 0 → 湖北 1 → 重庆 2 → 其他 3（供稳定排序用）。"""
    for i, prov in enumerate(XIANG_E_YU_PROVINCES):
        if (region or "").startswith(prov):
            return i
    return len(XIANG_E_YU_PROVINCES)


def region_map_priority():
    """行政区表，湘鄂渝三省置顶（查询界面「选择行政区」用）。

    湘鄂渝内部按 湖南→湖北→重庆 排（sort 稳定，省内保持原表顺序），
    其余地区保持原顺序跟在后面。
    """
    items = load_region_map()
    top = [it for it in items if is_xiang_e_yu_region(it["region"])]
    rest = [it for it in items if not is_xiang_e_yu_region(it["region"])]
    top.sort(key=lambda it: _province_rank(it["region"]))
    return top + rest


def sort_regions_xiang_e_yu_first(records_by_region):
    """检索结果按方言点分组时，湘鄂渝过渡地带置顶（未选行政区时生效）。

    入参/出参都是 {方言点名: [记录...]}；湘鄂渝按 湖南→湖北→重庆→名称，
    其余地区按名称排在后面。Python 3.7+ dict 保序，直接重建即可。
    """
    return dict(sorted(
        records_by_region.items(),
        key=lambda kv: (_province_rank(kv[0]), kv[0]),
    ))


def _dialect_records_by_region(category, target_id, region="",
                               region_dialect_type="", dialect_filter=""):
    """按 category + target_id 读取多态方言记录，并按方言点分组。"""
    query = DialectRecord.query.filter(
        DialectRecord.target_id == target_id,
        DialectRecord.category == category,
    )
    if region:
        from sqlalchemy import or_
        query = query.filter(
            or_(
                DialectRecord.dialect_region == region,
                DialectRecord.dialect_region.like(region_dialect_type + "%"),
            )
        )
    elif dialect_filter:
        query = query.filter(
            DialectRecord.dialect_region.contains(dialect_filter)
        )

    grouped = {}
    for rec in query.all():
        grouped.setdefault(rec.dialect_region, []).append(rec)
    return sort_regions_xiang_e_yu_first(grouped)


def get_ipa_region_set():
    """已有方言记音（dialect_ipa）数据的行政区集合。"""
    return {r for (r,) in db.session.query(DialectIpa.region).distinct().all()}


def _region_province_name(region):
    """从行政区全名中提取省级名称，用于声母对比表选择页分组。"""
    match = re.match(
        r"^(.+?(?:省|自治区|特别行政区)|北京市|天津市|上海市|重庆市)",
        region or "",
    )
    return match.group(1) if match else (region or "其他")


def load_compare_region_groups():
    """读取完整行政区总表，并按省份分组、湘鄂渝置顶。"""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(base_dir, "region_map.json"), encoding="utf-8") as fp:
        raw_items = json.load(fp)

    static_lookup = {item["region"]: item for item in load_region_map()}
    ipa_regions = get_ipa_region_set()
    audio_regions = {
        region for (region,) in db.session.query(
            DialectRecord.dialect_region
        ).distinct().all() if region
    }

    merged = {}
    for raw in raw_items:
        region = (raw.get("name") or raw.get("region") or "").strip()
        if not region:
            continue
        fallback = static_lookup.get(region, {})
        merged[region] = {
            "region": region,
            "short_name": raw.get("short_name") or short_region_name(region),
            "dialect": raw.get("dialect") or fallback.get("dialect", ""),
            "has_ipa": region in ipa_regions,
            "has_audio": bool(raw.get("in_audio")) or region in audio_regions,
        }

    # 兜底：数据库里出现但总表尚未收录的行政区也补齐。
    for region in sorted(ipa_regions | audio_regions):
        if region in merged:
            continue
        fallback = static_lookup.get(region, {})
        merged[region] = {
            "region": region,
            "short_name": short_region_name(region),
            "dialect": fallback.get("dialect", ""),
            "has_ipa": region in ipa_regions,
            "has_audio": region in audio_regions,
        }

    grouped = {}
    province_order = []
    for item in merged.values():
        province = _region_province_name(item["region"])
        if province not in grouped:
            grouped[province] = []
            province_order.append(province)
        grouped[province].append(item)

    ordered_provinces = [
        province for province in XIANG_E_YU_PROVINCES if province in grouped
    ]
    ordered_provinces += [
        province for province in province_order
        if province not in XIANG_E_YU_PROVINCES
    ]

    groups = []
    for province in ordered_provinces:
        items = grouped[province]
        groups.append({
            "province": province,
            "items": items,
            "active_count": sum(1 for item in items if item["has_ipa"]),
        })
    return groups


def build_shengmu_table(region):
    """
    生成某行政区的「古今声母对比表」数据。

    返回 None 表示该行政区没有 dialect_ipa 数据（页面显示"暂无信息"）。
    返回结构：
      {
        "total_words": 计入统计的字数,
        "total_count": 计数总量（含穷举展开）,
        "groups": [
          {"name","note","max_rows",
           "subs":[{"label","niu","pz","note",
                    "readings":[{"sheng","count","words":[例字]}]}]}
        ]
      }
    """
    ipa_rows = (db.session.query(DialectIpa.word, DialectIpa.sheng,
                                 DialectIpa.yun, DialectIpa.diao)
                .filter(DialectIpa.region == region,
                        DialectIpa.is_primary == 1).all())
    if not ipa_rows:
        return None

    # 字 → 该字所有有效中古音地位
    ent_by_word = {}
    for e in Entry.query.filter(Entry.mid_niu != "", Entry.mid_diao != "").all():
        ent_by_word.setdefault(e.word, []).append(e)

    cnt = Counter()             # (niu, pz, sheng) -> 字数
    words = defaultdict(set)    # (niu, pz, sheng) -> {字}
    all_words = set()
    total_count = 0

    for word, sheng, _yun, _diao in ipa_rows:
        all_words.add(word)
        for e in ent_by_word.get(word, []):
            pz = "平" if e.mid_diao == "平" else "仄"
            key = (e.mid_niu, pz, sheng)
            cnt[key] += 1
            words[key].add(word)
            total_count += 1

    groups = []
    for gname, nius in NIU_GROUPS:
        subs = []
        for niu in nius:
            # 全浊母按古调分「平 / 仄」两栏；其余母不分（pz_val=""，表示平仄合并）
            if niu in QUAN_ZHUO:
                pzs = [("平", "平"), ("仄", "仄")]
            else:
                pzs = [("", "")]
            for pz_val, pz_label in pzs:
                agg_cnt = defaultdict(int)
                agg_words = defaultdict(set)
                for (n, p, s), c in cnt.items():
                    if n != niu:
                        continue
                    if pz_val and p != pz_val:      # 拆平仄时只要对应调
                        continue
                    agg_cnt[s] += c
                    agg_words[s] |= words[(n, p, s)]

                readings = [
                    {"sheng": s, "count": c, "words": sorted(agg_words[s])}
                    for s, c in agg_cnt.items()
                ]
                if not readings:
                    continue
                readings.sort(key=lambda x: (-x["count"], x["sheng"]))
                label = niu + ("平" if pz_val == "平" else "仄" if pz_val else "")
                note = get_niu_note(niu)
                if pz_val:
                    note += "（按古调取「%s」声字）" % pz_label
                subs.append({
                    "label": label, "niu": niu, "pz": pz_val,
                    "note": note, "readings": readings,
                })
        if not subs:
            continue
        max_rows = max(len(s["readings"]) for s in subs)

        groups.append({
            "name": gname,
            "note": GROUP_NOTES.get(gname, ""),
            "subs": subs,
            "max_rows": max_rows,
        })

    return {
        "region": region,
        "total_words": len(all_words),
        "total_count": total_count,
        "groups": groups,
    }


def short_region_name(region):
    """
    从完整行政区名中取一个简短称呼，用于表格标题。
    例：安徽省蚌埠市 → 蚌埠；湖南省常德市 → 常德；
        湖北省恩施土家族苗族自治州恩施市红土乡 → 恩施
    """
    s = re.sub(r"^.+?(?:省|自治区|特别行政区)", "", region)   # 去省级前缀
    names = re.findall(r"([\u4e00-\u9fa5]{1,10}?)(?:市|县|区|州)", s)
    if not names:
        names = re.findall(r"([\u4e00-\u9fa5]{1,10}?)(?:镇|乡|街道)", s)
    name = names[-1] if names else s
    for suf in ("土家族", "苗族", "回族", "壮族", "维吾尔", "藏族", "彝族",
                "侗族", "白族", "傣族", "哈尼族", "傈僳族", "布依族",
                "朝鲜族", "满族", "自治"):
        name = name.replace(suf, "")
    return name or region


@app.route("/mid-compare")
def mid_compare_regions():
    """声母对比表：完整行政区选择页（免登录）。"""
    province_groups = load_compare_region_groups()
    total_regions = sum(len(group["items"]) for group in province_groups)
    active_regions = sum(group["active_count"] for group in province_groups)
    return render_template(
        "mid_compare_regions.html",
        province_groups=province_groups,
        total_regions=total_regions,
        active_regions=active_regions,
    )


@app.route("/mid-compare/<region>")
def mid_compare(region):
    """古今声母对比表 —— 展示某个行政区的表格（免登录）。"""
    data = build_shengmu_table(region)
    dialect = ""
    for item in load_region_map():
        if item["region"] == region:
            dialect = item["dialect"]
            break
    return render_template(
        "mid_compare.html",
        region=region,
        short_name=short_region_name(region),
        dialect=dialect,
        data=data,
        has_data=data is not None,
    )


@app.route("/mid-compare/<region>/detail")
def mid_compare_detail(region):
    """
    下钻：点击表中的某个数字后，列出所有符合条件的「字 + 完整 IPA + 中古音地位」（免登录）。

    参数：niu（中古母）、pz（平/仄，空表示不分）、sheng（现代声母）
    """
    niu = request.args.get("niu", "").strip()
    pz = request.args.get("pz", "").strip()
    sheng = request.args.get("sheng", "").strip()

    ipa_rows = (db.session.query(DialectIpa)
                .filter(DialectIpa.region == region,
                        DialectIpa.is_primary == 1,
                        DialectIpa.sheng == sheng).all())
    ent_by_word = defaultdict(list)
    for e in Entry.query.filter(Entry.mid_niu != "", Entry.mid_diao != "").all():
        ent_by_word[e.word].append(e)

    items = []
    for r in ipa_rows:
        for e in ent_by_word.get(r.word, []):
            row_pz = "平" if e.mid_diao == "平" else "仄"
            if e.mid_niu != niu:
                continue
            if pz and row_pz != pz:
                continue
            items.append({
                "word": r.word,
                "sheng": r.sheng,
                "yun": r.yun,
                "diao": r.diao,
                "ipa": compose_ipa(r.sheng, r.yun, r.diao),
                "sheng_raw": r.sheng_raw,
                "seq": r.seq,
                "she": e.mid_she, "deng": e.mid_deng, "hu": e.mid_hu,
                "mid_diao": e.mid_diao, "mid_yun": e.mid_yun, "niu": e.mid_niu,
                "entry_id": e.id,
            })
    items.sort(key=lambda x: (x["word"], x["ipa"]))

    return render_template(
        "mid_compare_detail.html",
        region=region, niu=niu, pz=pz, sheng=sheng,
        items=items,
        title_label="%s%s × 今读 %s" % (niu, pz, sheng),
    )


@app.route("/search/clear-region")
def clear_region():
    """清除当前所选行政区（回到无筛选状态）。

    支持两个来源：
      - 搜索页顶部卡片/气泡区：带 mode 参数，清完回到当前搜索模式；
      - 结果页"清除筛选"：带 keyword/category，清完直接重新搜索全部结果。
    """
    mode = request.args.get("mode", "entry").strip() or "entry"
    keyword = request.args.get("keyword", "").strip()
    category = request.args.get("category", "").strip()
    session.pop("search_region", None)
    if keyword:
        return redirect(url_for("search_entry", keyword=keyword, category=category))
    return redirect(url_for("search", mode=mode))


@app.route("/search/entry")
def search_entry():
    """
    执行"条目搜索"。

    搜索逻辑：
      1. 获取用户选择的类别和输入的关键词
      2. 按类别跨表模糊搜索（LIKE 查询）：
          类别=全部   → 全库搜索：单字/长篇语料（entry 表）+ 短语（phrase_raw 表）+ 句子（sentence_raw 表）
          类别=短语   → 只搜短语表
          类别=句子   → 只搜句子表
          类别=单字/长篇语料 → 只搜 entry 表
      3. entry 类型的词条连带查出各方言区的读音信息，按方言区分组展示
      4. 短语/句子展示内容+拼音，暂无方言读音关联
      5. 合并结果后内存分页（数据量小，跨表分页最简单可靠）

    技术说明 — 模糊搜索：
      SQL 的 LIKE '%关键词%' 表示只要包含关键词就匹配
      比如搜"一"，会匹配到"一"、"一百"、"一一对应"等
    """
    # 获取搜索参数
    category = request.args.get("category", "").strip()      # 词条类别：''全部 / single_char / phrase / sentence
    keyword = request.args.get("keyword", "").strip()         # 搜索关键词
    dialect_filter = request.args.get("dialect", "").strip()  # 方言区筛选（可选，仅 entry 类型生效，旧文本框兼容）
    region = request.args.get("region", "").strip()           # 行政区（用户选择的查询范围，如"内蒙古自治区赤峰市"）
    page = request.args.get("page", 1, type=int)              # 当前页码

    if not keyword and category != "long_text":
        # 长篇语料例外（用户 2026-10-17 要求）：关键词为空时列出全部长篇语料，
        # 便于直接浏览篇名并点开内容；其它类别仍要求输入关键词。
        flash("请输入要搜索的内容。", "warning")
        return redirect(url_for("search"))

    # ---- 行政区 → 方言 解析（从转换表 static/js/dialect_region_map.json）----
    # 无论是否筛选行政区，都要加载转换表（结果页底部气泡区需要使用全部行政区列表）
    with open(os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "static", "js", "dialect_region_map.json"),
            encoding="utf-8") as fp:
        region_map = json.load(fp)

    region_info = None  # {"region": 行政区, "dialect": 方言区全称, "type": 方言大类}
    region_dialect_type = ""
    if region:
        for item in region_map:
            if item["region"] == region:
                region_info = item
                break
        if region_info is None:
            flash("未找到该行政区对应的方言信息。", "warning")
            return redirect(url_for("search"))
        # 方言大类（如"北京官话-朝峰片"→"北京官话"），用于匹配库中简写
        region_dialect_type = region_info["type"]
        # 把当前所选行政区写入 session，下次进入搜索页顶部卡能反映
        session["search_region"] = region

    # 本次要搜索哪些表（entry 表现只含单字；短语/句子/长篇语料在独立表）
    search_entry_tbl = category in ("", "single_char")
    search_phrase_tbl = category in ("", "phrase")
    search_sentence_tbl = category in ("", "sentence")
    search_passage_tbl = category in ("", "long_text")

    results = []  # 混合结果：{type: entry/phrase/sentence, ...}

    # ---- 1. entry 表（单字，含方言读音分组）----
    if search_entry_tbl:
        query = Entry.query.filter(Entry.word.contains(keyword))
        for entry in query.order_by(Entry.word).all():
            records_query = DialectRecord.query.filter(
                DialectRecord.target_id == entry.id,
                DialectRecord.category == "single_char",
            )
            if region_info:
                # 仅展示所选行政区对应的方言：
                #  - 音频导入的记录 dialect_region 存的是行政区名（精确匹配）
                #  - 旧记录存的是方言简写（如"北京官话"），用大类前缀匹配
                from sqlalchemy import or_
                records_query = records_query.filter(
                    or_(
                        DialectRecord.dialect_region == region,
                        DialectRecord.dialect_region.like(region_dialect_type + "%"),
                    )
                )
            elif dialect_filter:
                records_query = records_query.filter(
                    DialectRecord.dialect_region.contains(dialect_filter)
                )
            records_by_region = {}
            for rec in records_query.all():
                if rec.dialect_region not in records_by_region:
                    records_by_region[rec.dialect_region] = []
                records_by_region[rec.dialect_region].append(rec)
            # 湘鄂渝过渡地带优先置顶（用户 2026-10-20 要求）
            records_by_region = sort_regions_xiang_e_yu_first(records_by_region)
            results.append({
                "type": "entry",
                "entry": entry,
                "records_by_region": records_by_region,
            })

    # ---- 2. 短语表（phrase_raw）----
    if search_phrase_tbl:
        for p in Phrase_Raw.query.filter(
            Phrase_Raw.word.contains(keyword)
        ).order_by(Phrase_Raw.id).all():
            results.append({
                "type": "phrase",
                "phrase": p,
                "records_by_region": _dialect_records_by_region(
                    "phrase", p.id, region, region_dialect_type, dialect_filter
                ),
            })

    # ---- 3. 句子表（sentence_raw）----
    if search_sentence_tbl:
        for s in Sentence_Raw.query.filter(
            Sentence_Raw.word.contains(keyword)
        ).order_by(Sentence_Raw.id).all():
            results.append({
                "type": "sentence",
                "sentence": s,
                "records_by_region": _dialect_records_by_region(
                    "sentence", s.id, region, region_dialect_type, dialect_filter
                ),
            })

    # ---- 4. 长篇语料表（passage_raw）----
    if search_passage_tbl:
        # 按 标题 或 内容 模糊匹配；
        # 关键词为空（长篇语料类别的特例）→ 不过滤，列出全部长篇语料
        passage_query = Passage_Raw.query
        if keyword:
            passage_query = passage_query.filter(
                db.or_(
                    Passage_Raw.topic.contains(keyword),
                    Passage_Raw.content.contains(keyword),
                )
            )
        for p in passage_query.order_by(Passage_Raw.id).all():
            # 关联方言记录（语篇音频：category="passage"）
            records_query = DialectRecord.query.filter(
                DialectRecord.target_id == p.id,
                DialectRecord.category == "passage",
            )
            if region_info:
                from sqlalchemy import or_
                records_query = records_query.filter(
                    or_(
                        DialectRecord.dialect_region == region,
                        DialectRecord.dialect_region.like(region_dialect_type + "%"),
                    )
                )
            records_by_region = {}
            for rec in records_query.all():
                if rec.dialect_region not in records_by_region:
                    records_by_region[rec.dialect_region] = []
                records_by_region[rec.dialect_region].append(rec)
            # 湘鄂渝过渡地带优先置顶（与单字检索一致）
            records_by_region = sort_regions_xiang_e_yu_first(records_by_region)
            results.append({
                "type": "passage",
                "passage": p,
                "records_by_region": records_by_region,
            })

    # ---- 合并结果后内存分页 ----
    per_page = app.config["ITEMS_PER_PAGE"]
    total = len(results)
    pages = max(1, (total + per_page - 1) // per_page)
    page = min(max(1, page), pages)
    start = (page - 1) * per_page
    page_items = results[start:start + per_page]

    return render_template(
        "search_results.html",
        results=page_items,
        keyword=keyword,
        category=category,
        region_info=region_info,
        region_map=region_map,
        region_dialect_map={item["region"]: item["dialect"] for item in region_map},
        # 未选行政区时，湘鄂渝分组加"湘鄂渝过渡地带"前缀标识（用户 2026-10-20 要求）
        show_xeyu_tag=region_info is None,
        total=total,
        page=page,
        pages=pages,
        has_prev=page > 1,
        has_next=page < pages,
    )


@app.route("/search/pinyin")
def search_pinyin():
    """
    执行"按拼音检索"。

    用户输入声母 + 韵母，展示该声韵组合的四个声调的所有字，
    按声调顺序排列（一声 55 / 二声 35 / 三声 214 / 四声 51，
    其余调值排在后面），每个字可点击进入详情。

    面向大众的匹配策略（不依赖声韵调字段的拆分习惯）：
      1. 精确匹配：shengmu == 输入声母 且 yunmu == 输入韵母
      2. 拼音无调匹配：pinyin_no_tone == 「声母+韵母」去声调后的目标
         （如输入 w+o → 目标 wo，pinyin_no_tone='wo'（由 wǒ 自动维护）命中，
          无论库里声韵调拆成 空声母+uo 还是 w+o 都能找到）
    """
    pinyin_query = request.args.get("pinyin", "").strip()
    shengmu = request.args.get("shengmu", "").strip()
    yunmu = request.args.get("yunmu", "").strip()

    if not pinyin_query and (not shengmu or not yunmu):
        flash("请输入声母和韵母。", "warning")
        return redirect(url_for("search", mode="pinyin"))

    if pinyin_query:
        query_text = pinyin_query.replace("v", "ü")
        target = strip_tone(query_text.replace(" ", "").replace("'", ""))
        entries = Entry.query.filter(Entry.pinyin_no_tone == target).all()
    else:
        # ü 输入兼容：普通键盘打不出 ü，按输入法惯例允许用 v 代替（n+v → nü）
        yunmu = yunmu.replace("v", "ü")
        shengmu = shengmu.replace("v", "ü")
        query_text = shengmu + yunmu

        # 目标无调拼音（如 w+o → wo；t+ian → tian）
        target = strip_tone(shengmu + yunmu)

        # 一条 SQL 同时匹配两种方式（走 pinyin_no_tone 索引，避免全表扫描）：
        #   ① 精确匹配：声韵调字段完全一致
        #   ② 拼音无调匹配：pinyin_no_tone == 目标
        from sqlalchemy import or_
        entries = Entry.query.filter(
            or_(
                db.and_(Entry.shengmu == shengmu, Entry.yunmu == yunmu),
                Entry.pinyin_no_tone == target,
            )
        ).all()

    # 按声调排序：55(一声) → 35(二声) → 214(三声) → 51(四声)，其余排后，再按字排序
    tone_order = {"55": 0, "35": 1, "214": 2, "51": 3}

    def sort_key(e):
        return (tone_order.get(e.shengdiao, 9), e.shengdiao, e.word)

    entries.sort(key=sort_key)

    # 按声调分组（顺序 = 排序后顺序）
    groups = {}
    for e in entries:
        groups.setdefault(e.shengdiao, []).append(e)

    return render_template(
        "search_pinyin_results.html",
        shengmu=shengmu,
        yunmu=yunmu,
        search_term=query_text,
        total=len(entries),
        entries=entries,
        groups=groups,
        tone_labels={"55": "一声", "35": "二声", "214": "三声", "51": "四声"},
    )


@app.route("/search/homophone")
def search_homophone():
    """
    同音字表 — 免登录开放（2026-10-19 起由"仅语料贡献人"改为公开）。

    按「韵母 → 声母 → 声调」三层结构展示同音字（不按拼音）：
      第一层：韵母（如 u/i/a/ie/uan...）—— 大组
      第二层：声母（如 b/p/m/f...）—— 一个声母占一行
      第三层：字前面用 [声调] 上标（如 [55][35][214][51]）区分同声母同韵母下的不同声调

    性能优化：顶部韵母导航（chip，带字数），每次只渲染选中的一个韵母，
    避免一次性渲染全部 3000+ 字导致页面卡顿。
    """
    entries = Entry.query.all()

    # 按 韵母 -> 声母 -> 声调 -> [字]
    yunmu_groups = {}
    for e in entries:
        sm = e.shengmu or ""
        ym = e.yunmu or ""
        sd = e.shengdiao or ""
        if not ym or not sd:
            continue
        ym_data = yunmu_groups.setdefault(ym, {})
        sd_data = ym_data.setdefault(sm, {})
        sd_data.setdefault(sd, []).append(e.word)

    tone_order = {"55": 0, "35": 1, "214": 2, "51": 3}
    tone_label = {"55": "阴平", "35": "阳平", "214": "上声", "51": "去声"}

    # 韵母列表：按包含字数降序，带字数（导航用）
    yunmu_list = sorted(
        yunmu_groups.items(),
        key=lambda kv: (-sum(len(words) for sm in kv[1].values()
                              for words in sm.values()), kv[0]),
    )
    nav = [
        {"yunmu": ym, "count": sum(len(words) for sm in sm_data.values()
                                    for words in sm.values())}
        for ym, sm_data in yunmu_list
    ]

    # 当前选中的韵母（默认字数最多的第一个）
    current = request.args.get("yunmu", "").strip()
    if current not in yunmu_groups:
        current = nav[0]["yunmu"] if nav else ""

    # 只构建当前韵母的行
    rows = []
    total_words = 0
    if current:
        sm_data = yunmu_groups[current]
        for sm, sd_data in sm_data.items():
            words_with_tone = []
            for sd in sorted(sd_data.keys(),
                             key=lambda t: (tone_order.get(t, 9), t)):
                for w in sorted(sd_data[sd]):
                    words_with_tone.append({
                        "word": w,
                        "tone": sd,
                        "tone_label": tone_label.get(sd, "其他"),
                    })
                    total_words += 1
            rows.append({
                "shengmu": sm if sm else "零声母",
                "is_null": not sm,
                "words": words_with_tone,
            })
        # 声母排序：空声母（零声母）置顶，其余按声母字母序
        rows.sort(key=lambda r: (0 if r["is_null"] else 1, r["shengmu"]))

    return render_template(
        "search_homophone.html",
        nav=nav,
        current_yunmu=current,
        rows=rows,
        total_words=total_words,
        total_yunmu=len(nav),
    )


@app.route("/search/ipa")
def search_ipa():
    """
    执行"国际音标（IPA）搜索" — 用于同音字研究。

    这是方言学中非常有用的功能：
      输入一个国际音标（比如 [i⁵⁵]），找到所有在某个方言中读这个音的字。
      这样就可以研究"同音字"，分析音系结构。

    支持两种模式：
      1. 同方言区内检索：指定一个或多个方言区，在该范围内查找
      2. 跨方言区检索：在全部方言区中查找

    支持精准匹配和模糊匹配：
      - 精准匹配：IPA 字符串完全相等
      - 模糊匹配：IPA 字符串包含关键词（比如搜"i"能匹配"[i⁵⁵]"）
    """
    ipa_keyword = request.args.get("ipa", "").strip()
    match_mode = request.args.get("match_mode", "fuzzy")       # fuzzy / exact
    search_scope = request.args.get("scope", "cross")           # cross / same_region
    regions = request.args.getlist("regions")                   # 如果是同方言区模式，用户选的方言区列表
    page = request.args.get("page", 1, type=int)

    if not ipa_keyword:
        flash("请输入国际音标。", "warning")
        return redirect(url_for("search", mode="ipa"))

    # 构建查询
    query = DialectRecord.query.filter(
        DialectRecord.ipa != "",  # 只查有 IPA 注音的记录
    )

    # 精准匹配 vs 模糊匹配
    if match_mode == "exact":
        query = query.filter(DialectRecord.ipa == ipa_keyword)
    else:
        query = query.filter(DialectRecord.ipa.contains(ipa_keyword))

    # 方言区范围
    if search_scope == "same_region" and regions:
        # 在指定方言区内搜索
        query = query.filter(DialectRecord.dialect_region.in_(regions))

    # 先按「字 + 方言点 + IPA」去重，再在内存中分页。
    # 底层同一条读音可能挂到多个同字词条上，直接按记录分页会出现重复卡片。
    record_rows = query.order_by(
        DialectRecord.dialect_region,
        DialectRecord.target_id,
        DialectRecord.ipa,
    ).all()
    entry_ids = {r.target_id for r in record_rows}
    entry_map = {
        entry.id: entry
        for entry in Entry.query.filter(Entry.id.in_(entry_ids)).all()
    } if entry_ids else {}

    unique_items = []
    seen_cards = set()
    for record in record_rows:
        entry = entry_map.get(record.target_id)
        if not entry:
            continue
        key = (entry.word, record.dialect_region, record.ipa)
        if key in seen_cards:
            continue
        seen_cards.add(key)
        unique_items.append({"record": record, "entry": entry})

    per_page = app.config["ITEMS_PER_PAGE"]
    total = len(unique_items)
    pages = max(1, (total + per_page - 1) // per_page)
    page = min(max(1, page), pages)
    start = (page - 1) * per_page
    ipa_items = unique_items[start:start + per_page]
    pagination = {
        "page": page,
        "pages": pages,
        "total": total,
        "per_page": per_page,
        "has_prev": page > 1,
        "has_next": page < pages,
        "prev_num": page - 1,
        "next_num": page + 1,
    }

    # 获取所有方言区列表（用于搜索界面的下拉选项）
    all_regions = [
        r[0]
        for r in db.session.query(DialectRecord.dialect_region)
        .distinct()
        .order_by(DialectRecord.dialect_region)
        .all()
    ]

    return render_template(
        "search_ipa_results.html",
        records=ipa_items,
        ipa_keyword=ipa_keyword,
        match_mode=match_mode,
        search_scope=search_scope,
        selected_regions=regions,
        all_regions=all_regions,
        pagination=pagination,
    )


# ============================================================================
# 路由六：词条详情页
# ============================================================================


def _back_to_search_url(fallback):
    """「返回搜索」的目标地址：优先回到来路，否则用 fallback。

    典型场景（用户 2026-10-16 提出）：按拼音检索 → 点某个字进词条详情 →
    点「返回搜索」应该回到**刚才的拼音检索结果页**，而不是跳到词条搜索表单。

    接受同源的搜索页或声母对比表明细页 Referer：
      · 同源校验 → 防止被利用做开放重定向；
      · /search* → 覆盖 /search/pinyin、/search/entry、/search?mode=... 等搜索页，
                    同时排除 /entry/<id>/edit 之类非搜索页面；
      · /mid-compare/<region>/detail → 从声母数字下钻进入单字后，返回按钮回到明细页。
    """
    ref = request.referrer or ""
    if ref:
        try:
            from urllib.parse import urlparse
            p = urlparse(ref)
        except ValueError:
            p = None
        is_search_source = p and p.path.startswith("/search")
        is_compare_detail_source = (
            p and p.path.startswith("/mid-compare/")
            and p.path.endswith("/detail")
        )
        if p and (not p.netloc or p.netloc == request.host) \
                and (is_search_source or is_compare_detail_source):
            return ref
    return fallback


@app.route("/entry/<int:entry_id>")
def entry_detail(entry_id):
    """
    词条详情页 — 显示某个词条在各方言区的全部读音信息（免登录）。

    URL 中的 <int:entry_id> 是动态参数：
      /entry/3  → entry_id = 3
      /entry/42 → entry_id = 42

    显示内容：
      - 词条基本信息（字/词、类别、来源）
      - 各地方言读音（按方言区分组，支持折叠展开）
      - 上古音音韵地位（6字段：摄、等、呼、调、韵、纽）
      - 中古音音韵地位（6字段：摄、等、呼、调、韵、纽）
      - 音频播放器（如果有录音的话）
      - 缺失信息标注（标注哪些字段还有待补充）
    """
    entry = Entry.query.get_or_404(entry_id)

    # 加载行政区→方言映射（详情页展示"行政区---方言区"）
    with open(os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "static", "js", "dialect_region_map.json"),
            encoding="utf-8") as fp:
        region_map = json.load(fp)

    # 获取该词条的全部方言记录
    records = DialectRecord.query.filter(
        DialectRecord.target_id == entry.id,
        DialectRecord.category == "single_char",
    ).order_by(DialectRecord.dialect_region).all()

    # 按方言区分组
    records_by_region = {}
    for rec in records:
        if rec.dialect_region not in records_by_region:
            records_by_region[rec.dialect_region] = []
        records_by_region[rec.dialect_region].append(rec)
    # 湘鄂渝过渡地带置顶 + 前缀标识（与搜索结果页一致；_test_detail_maps_to_search
    # 的 B2 断言要求两页分组条逐字相同，故这里同样传 show_xeyu_tag）
    records_by_region = sort_regions_xiang_e_yu_first(records_by_region)

    return render_template(
        "entry_detail.html",
        entry=entry,
        records_by_region=records_by_region,
        region_dialect_map={item["region"]: item["dialect"] for item in region_map},
        show_xeyu_tag=True,
        # 「返回搜索」：优先回到来路（如刚才的拼音检索结果页），来路不可用才回退到词条搜索
        back_url=_back_to_search_url(
            url_for("search", mode="entry", keyword=entry.word, category="single_char")),
    )


# ============================================================================
# 路由七：数据采集 / 录入
# ============================================================================

def _create_add_request(word, category, pinyin, shengmu, yunmu, shengdiao):
    """
    写入"添加申请"（第二个库 add_request）。
    返回 (是否成功, 提示消息)。
    """
    category = category.strip()
    if category not in ("single_char", "phrase", "sentence", "long_text"):
        category = "single_char"
    if not word:
        return False, "请输入词条内容。"
    # 防呆：展示库已存在该字时，应走修改申请
    if Entry.query.filter(Entry.word == word).first():
        return False, f"'{word}'已存在于展示库，请直接提交修改申请。"
    req = AddRequest(
        word=word,
        category=category,
        pinyin=pinyin.strip(),
        shengmu=shengmu.strip(),
        yunmu=yunmu.strip(),
        shengdiao=shengdiao.strip(),
        applicant_id=current_user.id,
    )
    db.session.add(req)
    db.session.commit()
    return True, f"已提交添加申请：'{word}'，等待管理员审核。"


def _create_modify_request(entry_id, word, category, form):
    """
    写入"修改申请"（第三个库 modify_request），存修改后的完整词条信息。
    返回 (是否成功, 提示消息)。

    判断修改逻辑：若修改后的内容与展示库当前值完全一致，
    则提示"请修改"（不允许提交无变化的申请）。
    """
    entry = Entry.query.get(entry_id)
    if not entry:
        return False, "目标词条不存在。"
    word = word.strip() or entry.word
    # entry 表现只存放单字，修改申请的类别固定为 single_char
    category = "single_char"

    # 收集本次申请将写入的完整字段
    fields = {
        "word": word,
        "category": category,
        "pinyin": form.get("pinyin", "").strip(),
        "old_niu": form.get("old_niu", "").strip(),
        "old_yun": form.get("old_yun", "").strip(),
        "mid_she": form.get("mid_she", "").strip(),
        "mid_deng": form.get("mid_deng", "").strip(),
        "mid_hu": form.get("mid_hu", "").strip(),
        "mid_diao": form.get("mid_diao", "").strip(),
        "mid_yun": form.get("mid_yun", "").strip(),
        "mid_niu": form.get("mid_niu", "").strip(),
        "fanqie_shang": form.get("fanqie_shang", "").strip(),
        "fanqie_xia": form.get("fanqie_xia", "").strip(),
        "shengmu": form.get("shengmu", "").strip(),
        "yunmu": form.get("yunmu", "").strip(),
        "shengdiao": form.get("shengdiao", "").strip(),
    }

    # 判断修改逻辑：修改前后完全一致 → 请修改
    if all(getattr(entry, key, "") == value for key, value in fields.items()):
        return False, f"修改后的内容与展示库中的「{word}」完全一致，请修改后再提交。"

    req = ModifyRequest(
        entry_id=entry.id,
        applicant_id=current_user.id,
        **fields,
    )
    db.session.add(req)
    db.session.commit()
    return True, f"已提交修改申请：'{word}'，等待管理员审核。"


@app.route("/collect", methods=["GET", "POST"])
@login_required
def collect():
    """
    数据采集页面（申请制）。

    核心流程：
      1. 用户输入词条内容搜索
      2. 展示库(entry)中【不存在】该字 → 跳转到"添加申请"页面（/collect/add）
      3. 展示库(entry)中【存在】该字 → 显示"方言录音"区（提交方言读音/音频）
         和"数据有问题/我要修改"按钮（跳转 /collect/modify/<id>）
      4. 所有申请等待管理员审核，审核通过后才写入展示库。
    """
    if request.method == "POST":
        action = request.form.get("action", "")

        # 情况1：添加申请（兼容直接 POST，页面提交走 /collect/add）
        if action == "apply_add":
            ok, msg = _create_add_request(
                request.form.get("word", ""),
                request.form.get("category", ""),
                request.form.get("pinyin", ""),
                request.form.get("shengmu", ""),
                request.form.get("yunmu", ""),
                request.form.get("shengdiao", ""),
            )
            flash(msg, "success" if ok else "warning")
            return redirect(url_for("collect", word=request.form.get("word", "")))

        # 情况2：修改申请（兼容直接 POST，页面提交走 /collect/modify/<id>）
        elif action == "apply_modify":
            entry_id = request.form.get("entry_id", type=int)
            ok, msg = _create_modify_request(
                entry_id,
                request.form.get("word", ""),
                request.form.get("category", ""),
                request.form,
            )
            flash(msg, "success" if ok else "warning")
            return redirect(url_for("collect", word=request.form.get("word", "")))

    # GET 请求 — 显示采集页面
    keyword = request.args.get("word", "").strip()
    # 方言点位候选：录音要落到具体点位上才有编号（存进索引库），
    # 所以输入框带一份候选清单（行政区全称 + 简称 + 方言类型）。
    try:
        region_points = idx_fetch_all(
            "select code, name, short_name, dialect, level from region "
            "order by code")
    except Exception:
        region_points = []
    return render_template("collect.html", keyword=keyword,
                           region_points=region_points)


@app.route("/collect/add", methods=["GET", "POST"])
@login_required
def apply_add_page():
    """添加申请页面 — 展示库中不存在的字，在此提交添加申请。"""
    if request.method == "POST":
        ok, msg = _create_add_request(
            request.form.get("word", ""),
            request.form.get("category", ""),
            request.form.get("pinyin", ""),
            request.form.get("shengmu", ""),
            request.form.get("yunmu", ""),
            request.form.get("shengdiao", ""),
        )
        flash(msg, "success" if ok else "warning")
        if ok:
            return redirect(url_for("collect", word=request.form.get("word", "")))
        return redirect(url_for("apply_add_page", word=request.form.get("word", "")))

    word = request.args.get("word", "").strip()
    return render_template("apply_add.html", word=word)


@app.route("/collect/modify/<int:entry_id>", methods=["GET", "POST"])
@login_required
def apply_modify_page(entry_id):
    """修改申请页面 — 展示库中已存在的字，在此提交修改申请。"""
    entry = Entry.query.get_or_404(entry_id)
    if request.method == "POST":
        ok, msg = _create_modify_request(
            entry.id,
            request.form.get("word", ""),
            request.form.get("category", ""),
            request.form,
        )
        flash(msg, "success" if ok else "warning")
        if ok:
            return redirect(url_for(
                "collect", word=request.form.get("word", "") or entry.word
            ))
        return redirect(url_for("apply_modify_page", entry_id=entry.id))

    return render_template("apply_modify.html", entry=entry)


@app.route("/collect/search_entry")
@login_required
def collect_search_entry():
    """
    采集流程中搜索词条 — AJAX 接口，返回 JSON 数据。

    返回结构：
      {
        "exists":  展示库中是否存在该字（word 完全匹配）,
        "entries": 该字的全部词条（多音字有多个拼音时是多个条目，每个含完整字段）,
        "matches": 模糊匹配到的其他词条列表（供参考，不含精确匹配项）,
      }

    前端据此决定显示"添加申请"还是"修改申请"表单；
    多音字（同一字多个拼音）会返回多个条目，前端逐一展示。
    """
    keyword = request.args.get("keyword", "").strip()

    if not keyword:
        return jsonify({"exists": False, "entries": [], "matches": []})

    # 精确匹配：word 完全相同（多音字可能有多个拼音条目）
    exact_entries = Entry.query.filter(Entry.word == keyword).all()
    exact_ids = {e.id for e in exact_entries}

    # 模糊匹配：包含关键词的其他词条（供参考）
    q = Entry.query.filter(Entry.word.contains(keyword))
    matches = [
        {"id": e.id, "word": e.word, "pinyin": e.pinyin, "category": "single_char"}
        for e in q.limit(10).all()
        if e.id not in exact_ids
    ]

    # 精确匹配命中时，返回每个条目的完整字段，供修改申请表单预填
    entries_data = []
    for e in exact_entries:
        entries_data.append({
            "id": e.id,
            "word": e.word,
            "category": "single_char",
            "pinyin": e.pinyin,
            "shengmu": e.shengmu,
            "yunmu": e.yunmu,
            "shengdiao": e.shengdiao,
            "old_niu": e.old_niu,
            "old_yun": e.old_yun,
            "mid_she": e.mid_she,
            "mid_deng": e.mid_deng,
            "mid_hu": e.mid_hu,
            "mid_diao": e.mid_diao,
            "mid_yun": e.mid_yun,
            "mid_niu": e.mid_niu,
            "fanqie_shang": e.fanqie_shang,
            "fanqie_xia": e.fanqie_xia,
        })

    return jsonify({
        "exists": len(exact_entries) > 0,
        "entries": entries_data,
        "matches": matches,
    })


# ============================================================================
# 路由八：审核后台（添加申请 / 修改申请）
# ============================================================================

@app.route("/review")
@login_required
@reviewer_required
def review_dashboard():
    """
    审核后台仪表盘 — 审核员登录后看到的页面。

    展示两个申请库的统计：
      - 添加申请（add_request，dialect_apply.db）
      - 修改申请（modify_request，dialect_modify.db）

    说明：展示库本身不再有审核状态，
    用户提交的添加/修改申请在此审核，通过后由审核员写入展示库。

    两栏各自可按状态筛选（?add_status= / ?modify_status=，空＝全部），
    每栏最多取 100 条交给卡片区自己滚动，不再需要翻页。
    """
    add_status = request.args.get("add_status", "").strip()
    modify_status = request.args.get("modify_status", "").strip()

    def _pick(model, status):
        q = model.query
        if status in ("pending", "approved", "rejected"):
            q = q.filter(model.status == status)
        return q.order_by(model.created_at.desc()).limit(100).all()

    add_items = [{
        "req": r,
        "applicant": _applicant_name(r.applicant_id),
        "status_label": _status_label(r.status),
    } for r in _pick(AddRequest, add_status)]

    modify_items = [{
        "req": r,
        "applicant": _applicant_name(r.applicant_id),
        "status_label": _status_label(r.status),
        "entry": Entry.query.get(r.entry_id) if r.entry_id else None,
    } for r in _pick(ModifyRequest, modify_status)]

    return render_template(
        "review_dashboard.html",
        add_items=add_items,
        modify_items=modify_items,
        add_status=add_status,
        modify_status=modify_status,
        add_pending=AddRequest.query.filter_by(status="pending").count(),
        add_approved=AddRequest.query.filter_by(status="approved").count(),
        add_rejected=AddRequest.query.filter_by(status="rejected").count(),
        modify_pending=ModifyRequest.query.filter_by(status="pending").count(),
        modify_approved=ModifyRequest.query.filter_by(status="approved").count(),
        modify_rejected=ModifyRequest.query.filter_by(status="rejected").count(),
    )


def _applicant_name(applicant_id):
    """根据申请人 id 反查用户名（跨库只存了 id）。"""
    if not applicant_id:
        return "未知"
    user = User.query.get(applicant_id)
    return user.username if user else f"用户#{applicant_id}"


def _status_label(status):
    return {
        "pending": "待审核",
        "approved": "已通过",
        "rejected": "已拒绝",
    }.get(status, status)


@app.route("/review/add")
@login_required
@reviewer_required
def review_add_requests():
    """
    添加申请列表（可审核）。

    支持 ?status=approved 只看已通过（对应仪表盘"已通过添加申请"入口）。
    """
    page = request.args.get("page", 1, type=int)
    status = request.args.get("status", "").strip()
    query = AddRequest.query
    if status in ("pending", "approved", "rejected"):
        query = query.filter(AddRequest.status == status)
    reqs_page = query.order_by(
        AddRequest.created_at.desc()
    ).paginate(page=page, per_page=app.config["ITEMS_PER_PAGE"], error_out=False)
    items = [{
        "req": r,
        "applicant": _applicant_name(r.applicant_id),
        "status_label": _status_label(r.status),
    } for r in reqs_page.items]
    return render_template("review_add.html", items=items, pagination=reqs_page,
                           filter_status=status)


@app.route("/review/modify")
@login_required
@reviewer_required
def review_modify_requests():
    """
    修改申请列表（可审核）。

    支持 ?status=approved 只看已通过（对应仪表盘"已通过修改申请"入口）。
    """
    page = request.args.get("page", 1, type=int)
    status = request.args.get("status", "").strip()
    query = ModifyRequest.query
    if status in ("pending", "approved", "rejected"):
        query = query.filter(ModifyRequest.status == status)
    reqs_page = query.order_by(
        ModifyRequest.created_at.desc()
    ).paginate(page=page, per_page=app.config["ITEMS_PER_PAGE"], error_out=False)
    items = [{
        "req": r,
        "applicant": _applicant_name(r.applicant_id),
        "status_label": _status_label(r.status),
        "entry": Entry.query.get(r.entry_id),
    } for r in reqs_page.items]
    return render_template("review_modify.html", items=items, pagination=reqs_page,
                           filter_status=status)


@app.route("/review/approve_add/<int:req_id>", methods=["POST"])
@login_required
@reviewer_required
def approve_add_request(req_id):
    """通过添加申请：把词条写入展示库 entry，申请状态置 approved。"""
    req = AddRequest.query.get_or_404(req_id)
    # 允许「重审通过」：被拒过的申请可以重新通过；已通过的不用重复点
    if req.status == "approved":
        flash(f"「{req.word}」已经是「已通过」，无需重复通过。", "warning")
        return redirect(url_for("review_dashboard"))

    # 防重复：(word, pinyin) 已存在于展示库则拒绝（多音字按拼音区分）
    if Entry.query.filter_by(word=req.word, pinyin=req.pinyin).first():
        flash(f"展示库中已有「{req.word}」（拼音 {req.pinyin or '空'}），请改走修改申请。", "warning")
        return redirect(url_for("review_dashboard"))

    entry = Entry(
        word=req.word,
        pinyin=req.pinyin,
        shengmu=req.shengmu,
        yunmu=req.yunmu,
        shengdiao=req.shengdiao,
        contributor_id=req.applicant_id,
        updated_by=req.applicant_id,
        updated_at=datetime.utcnow(),
    )
    db.session.add(entry)
    req.status = "approved"
    db.session.commit()
    flash(f"已通过添加申请：'{req.word}'已加入展示库。", "success")
    return redirect(url_for("review_dashboard"))


@app.route("/review/reject_add/<int:req_id>", methods=["POST"])
@login_required
@reviewer_required
def reject_add_request(req_id):
    """拒绝添加申请：置 rejected 并填写拒绝原因。"""
    req = AddRequest.query.get_or_404(req_id)
    # 允许「重审拒绝」：通过过的申请可以改判拒绝；已拒绝的不用重复点
    if req.status == "rejected":
        flash(f"「{req.word}」已经是「已拒绝」，无需重复拒绝。", "warning")
        return redirect(url_for("review_dashboard"))

    was_approved = (req.status == "approved")
    reason = request.form.get("reason", "").strip()
    req.status = "rejected"
    req.reject_reason = reason
    db.session.commit()
    msg = f"已拒绝添加申请：'{req.word}'。" + (f"原因：{reason}" if reason else "")
    if was_approved:
        msg += "（该词条之前已写入展示库，重审只改了申请状态，未自动下架——如需撤下请在「数据修正」里处理。）"
    flash(msg, "info")
    return redirect(url_for("review_dashboard"))


@app.route("/review/approve_modify/<int:req_id>", methods=["POST"])
@login_required
@reviewer_required
def approve_modify_request(req_id):
    """通过修改申请：把申请中的完整字段覆盖写入展示库 entry，申请置 approved。"""
    req = ModifyRequest.query.get_or_404(req_id)
    # 允许「重审通过」：被拒过的修改可以重新应用；已通过的不用重复点
    if req.status == "approved":
        flash(f"「{req.word}」的修改申请已经是「已通过」，无需重复通过。", "warning")
        return redirect(url_for("review_dashboard"))

    entry = Entry.query.get(req.entry_id)
    if not entry:
        flash("目标词条不存在，无法应用修改。", "danger")
        return redirect(url_for("review_dashboard"))

    entry.word = req.word
    entry.pinyin = req.pinyin
    entry.old_niu = req.old_niu
    entry.old_yun = req.old_yun
    entry.mid_she = req.mid_she
    entry.mid_deng = req.mid_deng
    entry.mid_hu = req.mid_hu
    entry.mid_diao = req.mid_diao
    entry.mid_yun = req.mid_yun
    entry.mid_niu = req.mid_niu
    entry.fanqie_shang = req.fanqie_shang
    entry.fanqie_xia = req.fanqie_xia
    entry.shengmu = req.shengmu
    entry.yunmu = req.yunmu
    entry.shengdiao = req.shengdiao
    # 防冲突：覆盖后 (word, pinyin) 不能与其他词条重复
    clash = Entry.query.filter(
        Entry.word == req.word,
        Entry.pinyin == req.pinyin,
        Entry.id != entry.id,
    ).first()
    if clash:
        flash(f"「{req.word}」（拼音 {req.pinyin or '空'}）已存在于展示库另一词条，无法应用此修改。", "warning")
        return redirect(url_for("review_dashboard"))
    # 记录最后修改人（申请者）与时间，体现"覆盖效果"
    entry.updated_by = req.applicant_id
    entry.updated_at = datetime.utcnow()
    req.status = "approved"
    db.session.commit()
    flash(f"已通过修改申请：'{entry.word}'的展示库数据已更新。", "success")
    return redirect(url_for("review_dashboard"))


@app.route("/review/reject_modify/<int:req_id>", methods=["POST"])
@login_required
@reviewer_required
def reject_modify_request(req_id):
    """拒绝修改申请：置 rejected 并填写拒绝原因。"""
    req = ModifyRequest.query.get_or_404(req_id)
    # 允许「重审拒绝」：通过过的修改可以改判拒绝；已拒绝的不用重复点
    if req.status == "rejected":
        flash(f"「{req.word}」的修改申请已经是「已拒绝」，无需重复拒绝。", "warning")
        return redirect(url_for("review_dashboard"))

    was_approved = (req.status == "approved")
    reason = request.form.get("reason", "").strip()
    req.status = "rejected"
    req.reject_reason = reason
    db.session.commit()
    msg = f"已拒绝修改申请：'{req.word}'。" + (f"原因：{reason}" if reason else "")
    if was_approved:
        msg += "（该修改之前已覆盖展示库，重审只改了申请状态，未回滚数据——如需还原请在「数据修正」里处理。）"
    flash(msg, "info")
    return redirect(url_for("review_dashboard"))


# ============================================================================
# 路由九：数据编辑与删除（仅管理员）
# ============================================================================

@app.route("/entry/<int:entry_id>/edit", methods=["GET", "POST"])
@login_required
@reviewer_required
def edit_entry(entry_id):
    """编辑词条及所有关联方言记录（仅审核员可操作）"""
    entry = Entry.query.get_or_404(entry_id)
    records = DialectRecord.query.filter_by(
        target_id=entry.id, category="single_char"
    ).order_by(
        DialectRecord.dialect_region
    ).all()

    if request.method == "POST":
        word = request.form.get("word", "").strip()
        pinyin = request.form.get("pinyin", "").strip()
        shengmu = request.form.get("shengmu", "").strip()
        yunmu = request.form.get("yunmu", "").strip()
        shengdiao = request.form.get("shengdiao", "").strip()
        old_niu = request.form.get("old_niu", "").strip()
        old_yun = request.form.get("old_yun", "").strip()
        mid_she = request.form.get("mid_she", "").strip()
        mid_deng = request.form.get("mid_deng", "").strip()
        mid_hu = request.form.get("mid_hu", "").strip()
        mid_diao = request.form.get("mid_diao", "").strip()
        mid_yun = request.form.get("mid_yun", "").strip()
        mid_niu = request.form.get("mid_niu", "").strip()
        fanqie_shang = request.form.get("fanqie_shang", "").strip()
        fanqie_xia = request.form.get("fanqie_xia", "").strip()

        if not word:
            flash("词条内容不能为空。", "warning")
            return render_template("edit_entry.html", entry=entry, records=records)

        entry.word = word
        entry.pinyin = pinyin
        entry.shengmu = shengmu
        entry.yunmu = yunmu
        entry.shengdiao = shengdiao
        if category == "single_char":
            entry.old_niu = old_niu
            entry.old_yun = old_yun
            entry.mid_she = mid_she
            entry.mid_deng = mid_deng
            entry.mid_hu = mid_hu
            entry.mid_diao = mid_diao
            entry.mid_yun = mid_yun
            entry.mid_niu = mid_niu
            entry.fanqie_shang = fanqie_shang
            entry.fanqie_xia = fanqie_xia
        else:
            entry.old_niu = ""
            entry.old_yun = ""
            entry.mid_she = ""
            entry.mid_deng = ""
            entry.mid_hu = ""
            entry.mid_diao = ""
            entry.mid_yun = ""
            entry.mid_niu = ""
            entry.fanqie_shang = ""
            entry.fanqie_xia = ""

        # 记录最后修改人（管理员编辑视为一次覆盖）
        entry.updated_by = current_user.id
        entry.updated_at = datetime.utcnow()

        # 更新每条方言记录
        for record in records:
            prefix = f"record_{record.id}_"
            record.dialect_region = request.form.get(prefix + "dialect_region", "").strip()
            # IPA 四字段（声/韵/调/完整）；完整留空时按 声+韵+调 自动拼装
            (
                record.ipa_sheng,
                record.ipa_yun,
                record.ipa_diao,
                record.ipa,
            ) = _read_ipa_fields(request.form, prefix)

            # 替换录音
            audio_file = request.files.get(prefix + "audio_file")
            if audio_file and audio_file.filename:
                if allowed_audio_file(audio_file.filename):
                    # single_audio/ 是导入的原始素材，不删除源文件
                    if record.audio_file and not (record.audio_file.startswith("single_audio/") or record.audio_file.startswith("passage_audio/")):
                        old_path = os.path.join(app.config["UPLOAD_FOLDER"], record.audio_file)
                        try:
                            os.remove(old_path)
                        except OSError:
                            pass
                    original_name = secure_filename(audio_file.filename)
                    ext = original_name.rsplit(".", 1)[1].lower()
                    new_filename = f"{uuid.uuid4().hex}.{ext}"
                    audio_path = os.path.join(app.config["UPLOAD_FOLDER"], new_filename)
                    audio_file.save(audio_path)
                    record.audio_file = new_filename

        db.session.commit()
        flash(f"词条'{word}'及所有方言记录已更新。", "success")
        return redirect(url_for("entry_detail", entry_id=entry.id))

    return render_template("edit_entry.html", entry=entry, records=records)


@app.route("/entry/<int:entry_id>/delete", methods=["POST"])
@login_required
@reviewer_required
def delete_entry(entry_id):
    """删除词条及其所有关联的方言记录和音频文件（仅审核员可操作）"""
    entry = Entry.query.get_or_404(entry_id)

    # 先删除所有关联的方言记录及其音频文件
    records = DialectRecord.query.filter_by(
        target_id=entry.id, category="single_char"
    ).all()
    for rec in records:
        # single_audio/ 是导入的原始素材，删除词条时不删除源文件
        if rec.audio_file and not (rec.audio_file.startswith("single_audio/") or rec.audio_file.startswith("passage_audio/")):
            audio_path = os.path.join(app.config["UPLOAD_FOLDER"], rec.audio_file)
            try:
                os.remove(audio_path)
            except OSError:
                pass
        db.session.delete(rec)

    db.session.delete(entry)
    db.session.commit()
    flash(f"词条'{entry.word}'及其所有方言记录已删除。", "info")
    return redirect(request.referrer or url_for("index"))


@app.route("/phrase/<int:phrase_id>/edit", methods=["GET", "POST"])
@login_required
@reviewer_required
def edit_phrase(phrase_id):
    """编辑短语（修改内容/拼音/变调拼音，仅审核员可操作）"""
    phrase = Phrase_Raw.query.get_or_404(phrase_id)

    if request.method == "POST":
        word = request.form.get("word", "").strip()
        pinyin = request.form.get("pinyin", "").strip()
        pinyin_trans = request.form.get("pinyin_trans", "").strip()

        if not word:
            flash("短语内容不能为空。", "warning")
            return render_template("edit_phrase.html", phrase=phrase)

        # (word, pinyin) 唯一约束冲突预检：排除自身后是否已有相同组合
        existing = Phrase_Raw.query.filter(
            Phrase_Raw.word == word,
            Phrase_Raw.pinyin == pinyin,
            Phrase_Raw.id != phrase.id
        ).first()
        if existing:
            flash(f"保存失败：已存在相同的「{word}」+ 拼音「{pinyin}」组合，请检查是否重复。", "warning")
            return render_template("edit_phrase.html", phrase=phrase)

        phrase.word = word
        phrase.pinyin = pinyin
        phrase.pinyin_trans = pinyin_trans
        phrase.updated_by = current_user.id
        phrase.updated_at = datetime.utcnow()

        db.session.commit()
        flash(f"短语「{word}」已更新。", "success")
        return redirect(request.referrer or url_for("search"))

    return render_template("edit_phrase.html", phrase=phrase)


@app.route("/record/<int:record_id>/edit", methods=["GET", "POST"])
@login_required
@reviewer_required
def edit_record(record_id):
    """编辑方言记录（仅审核员可操作）"""
    record = DialectRecord.query.get_or_404(record_id)
    # 关联词条（多态关联：按 category 查对应表；单字 → entry）
    entry = Entry.query.get(record.target_id) if record.category == "single_char" else None

    if request.method == "POST":
        dialect_region = request.form.get("dialect_region", "").strip()
        # IPA 四字段（声/韵/调/完整）；完整留空时按 声+韵+调 自动拼装
        ipa_sheng, ipa_yun, ipa_diao, ipa = _read_ipa_fields(request.form)

        if not dialect_region:
            flash("方言区不能为空。", "warning")
            return render_template("edit_record.html", record=record, entry=entry)

        # 处理音频文件替换
        audio_file = request.files.get("audio_file")
        if audio_file and audio_file.filename:
            if allowed_audio_file(audio_file.filename):
                # 删除旧音频文件（single_audio/ 为导入素材，不删除源文件）
                if record.audio_file and not (record.audio_file.startswith("single_audio/") or record.audio_file.startswith("passage_audio/")):
                    old_path = os.path.join(app.config["UPLOAD_FOLDER"], record.audio_file)
                    try:
                        os.remove(old_path)
                    except OSError:
                        pass
                # 保存新音频
                original_name = secure_filename(audio_file.filename)
                ext = original_name.rsplit(".", 1)[1].lower()
                new_filename = f"{uuid.uuid4().hex}.{ext}"
                audio_path = os.path.join(app.config["UPLOAD_FOLDER"], new_filename)
                audio_file.save(audio_path)
                record.audio_file = new_filename
            else:
                flash("音频文件格式不支持，仅支持 wav/mp3/m4a/ogg/webm/aac。", "warning")
                return render_template("edit_record.html", record=record, entry=entry)

        record.dialect_region = dialect_region
        record.ipa_sheng = ipa_sheng
        record.ipa_yun = ipa_yun
        record.ipa_diao = ipa_diao
        record.ipa = ipa
        db.session.commit()
        flash(f"方言记录（{dialect_region}）已更新。", "success")
        return redirect(url_for("entry_detail", entry_id=record.target_id))

    return render_template("edit_record.html", record=record, entry=entry)


@app.route("/record/<int:record_id>/delete", methods=["POST"])
@login_required
@reviewer_required
def delete_record(record_id):
    """删除单条方言记录及其音频文件（仅审核员可操作）"""
    record = DialectRecord.query.get_or_404(record_id)
    entry_id = record.target_id

    # single_audio/ 是导入的原始素材，删除记录时不删除源文件
    if record.audio_file and not (record.audio_file.startswith("single_audio/") or record.audio_file.startswith("passage_audio/")):
        audio_path = os.path.join(app.config["UPLOAD_FOLDER"], record.audio_file)
        try:
            os.remove(audio_path)
        except OSError:
            pass

    db.session.delete(record)
    db.session.commit()
    flash(f"方言记录（{record.dialect_region}）已删除。", "info")
    return redirect(request.referrer or url_for("entry_detail", entry_id=entry_id))


# ============================================================================
# 路由十：数据修正（仅管理员）
# ============================================================================

@app.route("/correction")
@login_required
@reviewer_required
def correction():
    """数据修正页面 — 搜索并修改已审核词条（仅审核员可访问）"""
    import random
    all_entries = Entry.query.all()
    random_entries = random.sample(all_entries, min(10, len(all_entries)))
    return render_template("correction.html", random_entries=random_entries)


# ============================================================================
# 路由十一：音频文件访问
# ============================================================================

@app.route("/audio/<path:filename>")
def serve_audio(filename):
    """
    提供音频文件访问（免登录播放 —— 2026-10-19 用户要求"不用登录也可以查看"，
    搜索结果/词条详情/首页选介的播放器都走这里，故不对匿名访客关闭）。

    支持两类路径：
      - single_audio/... / passage_audio/...（导入的单字/语篇音频，相对项目根目录）
      - 其它（普通上传的方言录音，位于 static/uploads/ 下）

    安全考虑：
      这里的音频都是方言调查录音，属于敏感个人信息（声纹）。
      在正式部署时，应该：
        1. 记录每次访问日志（谁、什么时候、听了什么）
        2. 考虑加上水印/签名防止滥用
      MVP 阶段为了开发调试方便，暂时不做限制。
    """
    if filename.startswith("single_audio/") or filename.startswith("passage_audio/"):
        return send_from_directory(
            os.path.dirname(os.path.abspath(__file__)), filename
        )
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


# ============================================================================
# 路由十二：API 接口
# ============================================================================

@app.route("/api/regions")
def api_regions():
    """
    提供方言区列表的 JSON API（免登录 —— 公开搜索页的方言区多选列表用它）。

    用途：
      前端 JavaScript 通过 AJAX 调用这个接口，
      动态获取所有已审核的方言区名称，用于填充搜索页的复选框。

    返回格式：
      ["北京官话", "粤语-广州话", "闽语-潮汕话", ...]

    前后端分离的简单示例：
      后端（这个函数）只负责提供数据，
      前端（JavaScript）负责渲染成用户看到的界面。
      两者通过 JSON 格式通信。
    """
    regions = [
        r[0]
        for r in db.session.query(DialectRecord.dialect_region)
        .distinct()
        .order_by(DialectRecord.dialect_region)
        .all()
    ]
    return jsonify(regions)


@app.route("/api/entry/<int:entry_id>/records")
@login_required
def api_entry_records(entry_id):
    """
    获取某词条的全部方言记录（查询界面"有多少条方言列多少条"）。

    返回 JSON 列表：
      [{"id": 1, "dialect_region": "北京官话", "ipa": "...",
        "ipa_sheng": "...", "ipa_yun": "...", "ipa_diao": "...",
        "audio_file": "xxx.webm", "audio_url": "/audio/xxx.webm"}, ...]
    """
    entry = Entry.query.get_or_404(entry_id)
    records = DialectRecord.query.filter_by(
        target_id=entry.id, category="single_char"
    ).order_by(
        DialectRecord.dialect_region
    ).all()
    return jsonify([
        {
            "id": rec.id,
            "dialect_region": rec.dialect_region,
            "region_code": rec.region_code or "",
            "word": rec.word or entry.word,
            "ipa": rec.ipa,
            "ipa_sheng": rec.ipa_sheng,
            "ipa_yun": rec.ipa_yun,
            "ipa_diao": rec.ipa_diao,
            "entry_code": rec.entry_code or "",
            "map_method": rec.map_method or "",
            "audio_file": rec.audio_file,
            "audio_url": url_for("serve_audio", filename=rec.audio_file) if rec.audio_file else "",
        }
        for rec in records
    ])


@app.route("/api/records", methods=["POST"])
@login_required
def api_create_record():
    """
    提交方言读音记录（采集界面"选择方言 + 录音/上传音频"）。

    表单参数：
      entry_id        必填，所属词条 id
      dialect_region  必填，方言区/方言点名称（行政区全称或简称都行）
      region_code     可选，方言点位编码（前端从候选列表里选中时带上，
                      带上就不再靠名称猜，最准）
      ipa_sheng/ipa_yun/ipa_diao/ipa  可选，声韵调与完整音标
      audio_file      可选，音频文件（浏览器录音或上传）

    入库落点（2026-11-01 修复，原来只会写 ipa + audio_file，录音挂不上库）：
      1. audio_record       —— 一行一条读音，带 region_code / word / 音频文件名；
      2. 编号挂接           —— 按 (点位, 字, IPA) 找到对应的 ZI 条目，
                              回填 entry_code，录音才会出现在检索与条目页；
      3. entry_index        —— 回填该编号的 audio_file / audio_count（派生索引）。

    返回 JSON：
      {"success": true, "record_id": 1687, "entry_code": "ZI-430700-000012",
       "region_code": "430700", "map_method": "精确", "audio_url": "/audio/x.webm",
       "message": "..."}
    """
    entry_id = request.form.get("entry_id", type=int)
    entry = Entry.query.get_or_404(entry_id)

    dialect_region = request.form.get("dialect_region", "").strip()
    # IPA 四字段（声/韵/调/完整）；完整留空时按 声+韵+调 自动拼装
    ipa_sheng, ipa_yun, ipa_diao, ipa = _read_ipa_fields(request.form)
    if not dialect_region:
        return jsonify({"success": False, "message": "请填写方言区/方言点名称。"}), 400

    # ---- 1. 解析方言点位编码 ----
    region_code = (request.form.get("region_code") or "").strip()
    if region_code:
        row = idx_fetch_one("select code from region where code = :c",
                            {"c": region_code})
        region_code = row["code"] if row else ""
    if not region_code:
        region_code = resolve_region_code(dialect_region)

    # ---- 2. 音频体检（格式 → 空文件 → 文件头 → 体积）----
    audio_filename = ""
    audio_file = request.files.get("audio_file")
    if audio_file and audio_file.filename:
        if not allowed_audio_file(audio_file.filename):
            return jsonify({"success": False,
                            "message": "音频格式不支持，仅支持 wav/mp3/m4a/ogg/webm/aac。"}), 400

        audio_file.stream.seek(0, os.SEEK_END)
        size = audio_file.stream.tell()
        audio_file.stream.seek(0)
        if size <= 0:
            return jsonify({"success": False,
                            "message": "音频文件是空的（0 字节），请重新录制。"}), 400
        max_bytes = app.config["MAX_CONTENT_LENGTH"]
        if max_bytes and size > max_bytes:
            return jsonify({"success": False,
                            "message": "音频超过 %d MB，请录短一点或压缩后再传。"
                                       % (max_bytes // (1024 * 1024))}), 400
        if not looks_like_audio(audio_file):
            return jsonify({"success": False,
                            "message": "这个文件不像音频（格式与内容不符），请换一个文件或重新录音。"}), 400

        ext = audio_file.filename.rsplit(".", 1)[1].lower()
        audio_filename = f"{uuid.uuid4().hex}.{ext}"
        audio_path = os.path.join(app.config["UPLOAD_FOLDER"], audio_filename)
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        audio_file.save(audio_path)

    # ---- 3. 写入 audio_record ----
    rec = DialectRecord(
        target_id=entry.id,
        category="single_char",
        region_code=region_code,
        word=entry.word,
        dialect_region=dialect_region,
        ipa_sheng=ipa_sheng,
        ipa_yun=ipa_yun,
        ipa_diao=ipa_diao,
        ipa=ipa,
        audio_file=audio_filename,
        contributor_id=current_user.id,
    )
    db.session.add(rec)
    db.session.commit()

    # ---- 4. 挂接条目编号 + 回填派生索引 ----
    entry_code, map_method = "", ""
    if audio_filename:
        try:
            entry_code, map_method = attach_audio_to_index(rec)
        except Exception as exc:  # 索引库异常不应让录音白丢
            app.logger.warning("录音编号挂接失败 record=%s: %s", rec.id, exc)

    # ---- 5. 回话（把落点讲清楚，用户才知道存哪了）----
    total = DialectRecord.query.filter_by(
        target_id=entry.id, category="single_char").count()
    parts = [f"已保存「{entry.word}」在{dialect_region}的方言读音，共 {total} 条。"]
    if not region_code:
        parts.append(f"注意：「{dialect_region}」没能对上系统里的方言点位，"
                     "这条读音暂时不会出现在检索页；请填行政区全称"
                     "（如「湖南省常德市」）或从输入框下拉候选里选一个。")
    elif audio_filename and entry_code:
        parts.append(f"录音已挂到编号 {entry_code}。")
    elif audio_filename:
        parts.append("录音已入库；该点位还没有这个字的记音条目，"
                     "所以暂时没有编号可挂，补录声韵调后重新提交即可对上。")
    if not audio_filename:
        parts.append("（本次未附音频）")

    return jsonify({
        "success": True,
        "record_id": rec.id,
        "region_code": region_code,
        "entry_code": entry_code,
        "map_method": map_method,
        "audio_file": audio_filename,
        "audio_url": url_for("serve_audio", filename=audio_filename) if audio_filename else "",
        "message": "".join(parts),
    })


@app.errorhandler(413)
def _payload_too_large(error):
    """上传体积超过 MAX_CONTENT_LENGTH 时给出人能看懂的提示。"""
    limit = app.config.get("MAX_CONTENT_LENGTH") or 0
    msg = "上传内容超过 %d MB 上限，请压缩音频或分段上传。" % (limit // (1024 * 1024))
    if request.path.startswith("/api/"):
        return jsonify({"success": False, "message": msg}), 413
    flash(msg, "danger")
    return redirect(request.referrer or url_for("index"))




# ============================================================================
# 路由十三：数据导出
# ============================================================================

@app.route("/export/csv")
@login_required
def export_csv():
    """
    导出搜索结果或词条数据为 CSV 文件。

    CSV（Comma-Separated Values，逗号分隔值）：
      一种通用的表格数据格式，可以用 Excel 直接打开。
      每一行是一条记录，每个字段用逗号分隔。

    工作流程：
      用户先在搜索页面输入条件，然后通过 URL 参数把条件传过来，
      我们根据这些条件生成 CSV 并让用户下载。
    """
    import csv
    from io import StringIO

    keyword = request.args.get("keyword", "").strip()
    category = request.args.get("category", "").strip()

    # 查询数据（方言记录已多态化：category 标注类型，target_id 指向词条表 id；
    # 导出目前只处理单字词条，即 category='single_char' 的方言记录）
    query = DialectRecord.query.filter(
        DialectRecord.category == "single_char"
    )
    if keyword:
        # 按词条名过滤：先查匹配的 entry id，再过滤方言记录
        entry_ids = [e.id for e in Entry.query.filter(
            Entry.word.contains(keyword)
        ).all()]
        query = query.filter(DialectRecord.target_id.in_(entry_ids))
    if category:
        query = query.filter(DialectRecord.category == category)
    records = query.order_by(DialectRecord.dialect_region).all()

    # 在内存中构建 CSV 内容
    # StringIO 是一个"假的文件对象"，数据存在内存里而非硬盘上
    output = StringIO()
    writer = csv.writer(output)

    # 写入表头（列数与下面的数据行严格一致）
    writer.writerow(
        ["词条", "类别", "方言区", "拼音", "声母", "韵母", "声调",
         "上古纽", "上古韵", "中古摄", "中古等", "中古呼", "中古调",
         "中古韵", "中古纽", "反切上字", "反切下字", "国际音标(IPA)", "音频文件"]
    )

    # 写入数据行
    for rec in records:
        entry = Entry.query.get(rec.target_id)
        cat_name = {"single_char": "单字", "phrase": "短语",
                    "sentence": "句子", "long_text": "长篇语料"}.get(
            rec.category, rec.category)
        writer.writerow(
            [
                entry.word if entry else "",
                cat_name,
                rec.dialect_region,
                entry.pinyin if entry else "",
                entry.shengmu if entry else "",
                entry.yunmu if entry else "",
                entry.shengdiao if entry else "",
                entry.old_niu if entry else "",
                entry.old_yun if entry else "",
                entry.mid_she if entry else "",
                entry.mid_deng if entry else "",
                entry.mid_hu if entry else "",
                entry.mid_diao if entry else "",
                entry.mid_yun if entry else "",
                entry.mid_niu if entry else "",
                entry.fanqie_shang if entry else "",
                entry.fanqie_xia if entry else "",
                rec.ipa,
                rec.audio_file,
            ]
        )

    # 构建 HTTP 响应，让浏览器下载文件
    from flask import Response
    output.seek(0)  # 把"读写指针"移到开头
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            # Content-Disposition 告诉浏览器"这是一个需要下载的文件"
            "Content-Disposition": "attachment; filename=方言数据导出.csv",
        },
    )


# ============================================================================
# 路由十四：批量导入（CSV / Excel）
# ============================================================================

def _parse_import_dataframe(df):
    """
    解析 pandas DataFrame，验证每一行数据。

    参数：
      df — pandas 从 CSV 或 Excel 文件中读取的数据框（DataFrame）

    返回结构：
      {
        "new_records": [...],    # 验证通过、数据库中没有的新记录
        "duplicates": [...],      # 数据库中已存在的重复词条
        "errors": [...],          # 验证失败的行
      }

    每一行的格式：
      {
        "row_number": 行号（Excel 行号，从2开始），
        "word": 词条内容,
        "category": 类别代码,
        "dialect_region": 方言区,
        "shengmu": 声母, "yunmu": 韵母, "shengdiao": 声调,
        "ipa": 国际音标,
        "old_niu": 上古纽, "old_yun": 上古韵,
        "mid_she": 中古摄, "mid_deng": 中古等, "mid_hu": 中古呼, "mid_diao": 中古调, "mid_yun": 中古韵, "mid_niu": 中古纽,
        "fanqie_shang": 反切上字,
        "fanqie_xia": 反切下字,
        "error": 错误消息（仅在 errors 列表中）
      }

    验证规则：
      1. 词条必须有内容
      2. 类别必须是有效值（支持中文输入，自动转为代码）
    """
    import pandas as pd

    # 有效的类别映射：中文名称 → 内部代码
    CATEGORY_MAP = {
        'single_char': 'single_char', '单字': 'single_char', '字': 'single_char',
        'phrase': 'phrase', '短语': 'phrase', '词': 'phrase',
        'sentence': 'sentence', '句子': 'sentence',
        'long_text': 'long_text', '长篇语料': 'long_text', '长篇': 'long_text',
    }

    # 列名映射：支持中英文列名，自动识别
    COLUMN_MAP = {
        '词条': 'word', 'word': 'word', '条目': 'word',
        '类别': 'category', 'category': 'category', '类型': 'category',
        '方言区': 'dialect_region', 'dialect_region': 'dialect_region',
        '方言点': 'dialect_region', '地区': 'dialect_region',
        '拼音': 'pinyin', 'pinyin': 'pinyin', '汉语拼音': 'pinyin',
        '声母': 'shengmu', 'shengmu': 'shengmu',
        '韵母': 'yunmu', 'yunmu': 'yunmu',
        '声调': 'shengdiao', 'shengdiao': 'shengdiao',
        '国际音标': 'ipa', 'ipa': 'ipa', 'IPA': 'ipa', '音标': 'ipa',
        '上古韵': 'old_yun', 'old_yun': 'old_yun', '上古韵部': 'old_yun',
        '上古纽': 'old_niu', 'old_niu': 'old_niu', '上古声纽': 'old_niu',
        '中古摄': 'mid_she', 'mid_she': 'mid_she',
        '中古等': 'mid_deng', 'mid_deng': 'mid_deng',
        '中古呼': 'mid_hu', 'mid_hu': 'mid_hu',
        '中古调': 'mid_diao', 'mid_diao': 'mid_diao',
        '中古韵': 'mid_yun', 'mid_yun': 'mid_yun',
        '中古纽': 'mid_niu', 'mid_niu': 'mid_niu',
        '反切上字': 'fanqie_shang', 'fanqie_shang': 'fanqie_shang',
        '反切下字': 'fanqie_xia', 'fanqie_xia': 'fanqie_xia',
    }

    # 统一列名为英文代码
    df.columns = [COLUMN_MAP.get(str(c).strip(), str(c).strip().lower()) for c in df.columns]

    new_records = []
    duplicates = []
    errors = []

    def safe_str(val):
        """把 pandas 的值安全转为字符串，NaN 转为空字符串"""
        if pd.isna(val):
            return ''
        return str(val).strip()

    for idx, row in df.iterrows():
        row_num = idx + 2  # 第1行是表头，数据从第2行开始

        try:
            word = safe_str(row.get('word', ''))
            category_raw = safe_str(row.get('category', ''))

            # 验证：词条不能为空
            if not word:
                errors.append({"row_number": row_num, "word": "", "error": "词条内容为空"})
                continue

            # 验证：类别必须是有效值
            category = CATEGORY_MAP.get(category_raw.lower() if category_raw else '', None)
            if category is None:
                errors.append({
                    "row_number": row_num, "word": word,
                    "error": f"无效的类别'{category_raw}'，请使用：单字/短语/句子/长篇语料"
                })
                continue

            row_data = {
                "row_number": row_num,
                "word": word,
                "category": category,
                "dialect_region": safe_str(row.get('dialect_region', '')),
                "pinyin": safe_str(row.get('pinyin', '')),
                "shengmu": safe_str(row.get('shengmu', '')),
                "yunmu": safe_str(row.get('yunmu', '')),
                "shengdiao": safe_str(row.get('shengdiao', '')),
                "fanqie_shang": safe_str(row.get('fanqie_shang', '')),
                "fanqie_xia": safe_str(row.get('fanqie_xia', '')),
                "old_niu": safe_str(row.get('old_niu', '')),
                "old_yun": safe_str(row.get('old_yun', '')),
                "mid_she": safe_str(row.get('mid_she', '')),
                "mid_deng": safe_str(row.get('mid_deng', '')),
                "mid_hu": safe_str(row.get('mid_hu', '')),
                "mid_diao": safe_str(row.get('mid_diao', '')),
                "mid_yun": safe_str(row.get('mid_yun', '')),
                "mid_niu": safe_str(row.get('mid_niu', '')),
                "ipa": safe_str(row.get('ipa', '')),
            }

            # 检查是否为重复词条（相同 word + category 组合）
            existing = Entry.query.filter_by(
                word=word, category=category
            ).first()

            if existing:
                duplicates.append({
                    **row_data,
                    "existing_entry_id": existing.id,
                })
            else:
                new_records.append(row_data)

        except Exception as e:
            errors.append({
                "row_number": row_num,
                "word": safe_str(row.get('word', '')),
                "error": f"解析错误：{str(e)}"
            })

    return {
        "new_records": new_records,
        "duplicates": duplicates,
        "errors": errors,
    }


@app.route("/import", methods=["GET", "POST"])
@login_required
def import_data():
    """
    批量导入数据页面。

    支持两种文件格式：
      - CSV（.csv）：逗号分隔文本文件，Excel/WPS 可直接导出
      - Excel（.xlsx）：原生 Excel 格式

    工作流程：
      1. 用户上传文件 → 2. 系统解析验证 → 3. 预览确认 → 4. 写入数据库

    技术说明：
      使用 pandas 库解析文件。pandas 是 Python 中最常用的数据处理库，
      可以自动处理 CSV 编码（UTF-8/GBK）和 Excel 格式。
      解析后的数据暂存到服务器临时 JSON 文件（不用 session，因为 session 有 4KB 限制）。
    """
    if request.method == "POST":
        file = request.files.get("import_file")

        if not file or not file.filename:
            flash("请选择一个文件。", "warning")
            return redirect(url_for("import_data"))

        filename = file.filename.lower()
        if not (filename.endswith('.csv') or filename.endswith('.xlsx')):
            flash("仅支持 CSV（.csv）和 Excel（.xlsx）格式。", "warning")
            return redirect(url_for("import_data"))

        try:
            import pandas as pd
            from io import BytesIO

            if filename.endswith('.csv'):
                # CSV 编码检测：先用 UTF-8 尝试，失败后尝试 GBK
                # GBK 是 Windows 中文系统的默认编码
                raw = file.read()
                try:
                    content = raw.decode('utf-8-sig')  # utf-8-sig 自动去掉 BOM 头
                except UnicodeDecodeError:
                    content = raw.decode('gbk')
                df = pd.read_csv(BytesIO(content.encode('utf-8')))
            else:
                df = pd.read_excel(BytesIO(file.read()), engine='openpyxl')

            # 解析验证
            parsed = _parse_import_dataframe(df)

            # 存到临时 JSON 文件（UUID 确保文件名唯一，不会冲突）
            batch_id = uuid.uuid4().hex
            temp_path = os.path.join(TEMP_FOLDER, f"import_{batch_id}.json")
            with open(temp_path, 'w', encoding='utf-8') as f:
                json.dump(parsed, f, ensure_ascii=False)

            return redirect(url_for("import_preview", batch_id=batch_id))

        except Exception as e:
            flash(f"文件解析失败：{str(e)}", "danger")
            return redirect(url_for("import_data"))

    return render_template("import.html")


@app.route("/import/preview/<batch_id>")
@login_required
def import_preview(batch_id):
    """
    导入预览页面。

    展示解析结果：
      - 绿色区：新记录（将被导入）
      - 黄色区：重复记录（自动跳过）
      - 红色区：错误行（需修正后重新上传）

    batch_id 是在上传步骤生成的唯一标识，用于查找临时 JSON 文件。
    """
    temp_path = os.path.join(TEMP_FOLDER, f"import_{batch_id}.json")
    if not os.path.exists(temp_path):
        flash("导入会话已过期，请重新上传文件。", "warning")
        return redirect(url_for("import_data"))

    with open(temp_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    return render_template(
        "import_preview.html",
        new_records=data.get("new_records", []),
        duplicates=data.get("duplicates", []),
        errors=data.get("errors", []),
        batch_id=batch_id,
    )


@app.route("/import/confirm/<batch_id>", methods=["POST"])
@login_required
def import_confirm(batch_id):
    """
    确认导入：将预览中的新记录写入展示库（管理员操作，直接生效）。

    每导入一行奖励积分（与手动录入一致的规则）。
    """
    temp_path = os.path.join(TEMP_FOLDER, f"import_{batch_id}.json")
    if not os.path.exists(temp_path):
        flash("导入会话已过期，请重新上传文件。", "warning")
        return redirect(url_for("import_data"))

    with open(temp_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    new_records = data.get("new_records", [])
    # 获取用户勾选的要导入的行索引
    selected_str = request.form.get("selected_indices", "")
    if selected_str:
        selected_indices = set(int(i) for i in selected_str.split(",") if i)
    else:
        selected_indices = set(range(len(new_records)))  # 没传则全部导入

    points_map = {
        "single_char": 1, "phrase": 2,
        "sentence": 3, "long_text": 5,
    }
    success_count = 0
    skip_count = 0

    for i, row in enumerate(new_records):
        if i not in selected_indices:
            skip_count += 1
            continue

        # 创建词条（导入为管理员操作，直接进入展示库；entry 表只存单字）
        entry = Entry(
            word=row["word"],
            pinyin=row.get("pinyin", ""),
            shengmu=row.get("shengmu", ""),
            yunmu=row.get("yunmu", ""),
            shengdiao=row.get("shengdiao", ""),
            fanqie_shang=row.get("fanqie_shang", ""),
            fanqie_xia=row.get("fanqie_xia", ""),
            old_niu=row.get("old_niu", ""),
            old_yun=row.get("old_yun", ""),
            mid_she=row.get("mid_she", ""),
            mid_deng=row.get("mid_deng", ""),
            mid_hu=row.get("mid_hu", ""),
            mid_diao=row.get("mid_diao", ""),
            mid_yun=row.get("mid_yun", ""),
            mid_niu=row.get("mid_niu", ""),
            contributor_id=current_user.id,
            updated_by=current_user.id,
            updated_at=datetime.utcnow(),
        )
        db.session.add(entry)
        db.session.flush()

        # 如果填了方言信息，同步创建方言记录
        if row.get("dialect_region") or row.get("ipa"):
            record = DialectRecord(
                entry_id=entry.id,
                dialect_region=row.get("dialect_region", ""),
                ipa=row.get("ipa", ""),
                contributor_id=current_user.id,
            )
            db.session.add(record)

        # 积分奖励（与手动录入一致）
        current_user.points += points_map.get(row["category"], 1)
        success_count += 1

    db.session.commit()

    # 清理临时文件
    try:
        os.remove(temp_path)
    except OSError:
        pass

    flash(f"导入完成！成功导入 {success_count} 个词条，跳过 {skip_count} 个。", "success")
    return render_template("import_result.html",
                          success_count=success_count, skip_count=skip_count)


# ============================================================================
# 路由十五：PDF 导出
# ============================================================================

@app.route("/export/pdf")
@login_required
def export_pdf():
    """
    导出搜索结果或词条数据为 PDF 文件。

    PDF 适合打印和学术交流，排版固定不会随设备变化。

    技术说明：
      使用 reportlab 库生成 PDF。reportlab 可以精确控制
      页面布局、字体、表格样式等。
      中文字体需要从系统中加载，不同操作系统字体路径不同。
    """
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import platform

    # 注册中文字体（探测不同操作系统的字体路径）
    font_name = 'ChineseFont'
    font_registered = False
    system = platform.system()
    font_paths = []

    if system == 'Windows':
        font_paths = [
            "C:/Windows/Fonts/simsun.ttc",
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simhei.ttf",
        ]
    elif system == 'Darwin':
        font_paths = [
            "/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/STHeiti Light.ttc",
            "/Library/Fonts/Arial Unicode.ttf",
        ]
    else:
        font_paths = [
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        ]

    for fp in font_paths:
        if os.path.exists(fp):
            try:
                pdfmetrics.registerFont(TTFont(font_name, fp))
                font_registered = True
                break
            except Exception:
                continue

    if not font_registered:
        flash("无法找到中文字体文件，PDF 导出暂不可用。请确保系统已安装中文字体。", "danger")
        return redirect(request.referrer or url_for("index"))

    # 复用 CSV 导出的查询逻辑
    keyword = request.args.get("keyword", "").strip()
    category = request.args.get("category", "").strip()

    # 查询数据（只导出单字词条的方言记录；多态关联后手动回查 entry）
    query = DialectRecord.query.filter(
        DialectRecord.category == "single_char"
    )
    if keyword:
        entry_ids = [e.id for e in Entry.query.filter(
            Entry.word.contains(keyword)
        ).all()]
        query = query.filter(DialectRecord.target_id.in_(entry_ids))
    if category:
        query = query.filter(DialectRecord.category == category)
    records = query.order_by(DialectRecord.dialect_region).all()

    if not records:
        flash("没有匹配的数据可供导出。", "warning")
        return redirect(request.referrer or url_for("search"))

    # 在内存中生成 PDF
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        rightMargin=15 * mm, leftMargin=15 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
    )

    cat_map = {
        'single_char': '单字', 'phrase': '短语',
        'sentence': '句子', 'long_text': '长篇语料'
    }

    # 表格数据（表头 + 数据行，列数严格一致）
    table_data = [["词条", "类别", "方言区", "拼音", "声母/韵母/声调",
                   "上古音(纽/韵)", "中古音(摄等呼调韵纽)", "反切", "国际音标"]]
    for rec in records:
        entry = Entry.query.get(rec.target_id)
        table_data.append([
            entry.word if entry else "",
            cat_map.get(rec.category, rec.category),
            rec.dialect_region,
            entry.pinyin if entry else "",
            "/".join(filter(None, [entry.shengmu, entry.yunmu, entry.shengdiao])) if entry else "",
            "/".join(filter(None, [entry.old_niu, entry.old_yun])) if entry else "",
            "/".join(filter(None, [entry.mid_she, entry.mid_deng, entry.mid_hu,
                                   entry.mid_diao, entry.mid_yun, entry.mid_niu])) if entry else "",
            "/".join(filter(None, [entry.fanqie_shang, entry.fanqie_xia])) if entry else "",
            rec.ipa,
        ])

    table = Table(table_data, repeatRows=1)
    table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), font_name),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a73e8')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#dadce0')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1),
         [colors.white, colors.HexColor('#f8f9fa')]),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))

    title_text = "方言数据导出"
    if keyword:
        title_text += f" — 搜索：{keyword}"

    title_style = ParagraphStyle(
        'ChineseTitle', fontName=font_name, fontSize=14,
        leading=20, spaceAfter=10, alignment=1
    )

    elements = [Paragraph(title_text, title_style), Spacer(1, 5 * mm), table]
    doc.build(elements)

    buf.seek(0)
    from flask import Response
    return Response(
        buf.getvalue(),
        mimetype="application/pdf",
        headers={"Content-Disposition": "attachment; filename=方言数据导出.pdf"},
    )


# ============================================================================
# 启动应用
# ============================================================================
if __name__ == "__main__":
    # debug=True 开启调试模式：
    #   1. 代码修改后自动重启服务器
    #   2. 出错时在网页上显示详细的错误信息
    # 正式上线时务必关闭 debug 模式！
    # host="0.0.0.0" 让同一 WiFi 下的其他设备（手机）也能访问
    # 【2026-11-01】HTTPS 开关：浏览器只允许 https:// 或 localhost 页面调用麦克风，
    # 手机用 http://192.168.x.x:5000 打开时录音必然失败。启动前设环境变量
    # HTTPS=1 且 instance/ 下有自签证书，就用 HTTPS 跑（首次访问点「继续前往」）。
    # 「启动服务器_HTTPS.bat」会自动生成证书并带上这个开关。
    _ssl_ctx = None
    if os.environ.get("HTTPS") == "1":
        _base = os.path.dirname(os.path.abspath(__file__))
        _cert = os.path.join(_base, "instance", "dev_cert.pem")
        _key = os.path.join(_base, "instance", "dev_key.pem")
        if os.path.exists(_cert) and os.path.exists(_key):
            _ssl_ctx = (_cert, _key)
            print("已启用 HTTPS（自签名证书），手机访问 https://<本机IP>:5000")
        else:
            print("没找到 instance/dev_cert.pem，仍以 HTTP 启动（手机将无法录音）")

    app.run(debug=True, host="0.0.0.0", port=5000, ssl_context=_ssl_ctx)
