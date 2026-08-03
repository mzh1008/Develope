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
import uuid                         # 生成唯一标识符（UUID，用于防止文件名冲突）
import json                         # JSON 数据处理（用于批量导入的临时存储）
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
from models import db, User, Entry, DialectRecord, init_db  # 数据库模型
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
        # 记住登录状态（勾了"记住我"则为 True）
        remember = request.form.get("remember") == "on"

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
        # login_user() 会设置浏览器的 cookie，让后续请求都能识别这个用户
        login_user(user, remember=remember)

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
# 路由二：注册
# ============================================================================

@app.route("/register", methods=["GET", "POST"])
def register():
    """用户注册页面"""
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        account = request.form.get("account", "").strip()
        password = request.form.get("password", "").strip()
        phone = request.form.get("phone", "").strip()
        sms_code = request.form.get("sms_code", "").strip()

        # =================================================================
        # 数据验证
        # 永远不要信任用户输入！所有来自用户的数据都要验证。
        # 这是防止"垃圾进，垃圾出"（GIGO, Garbage In Garbage Out）原则。
        # =================================================================

        # 用户名必填
        if not username:
            flash("请输入用户名。", "warning")
            return render_template("register.html")

        # 至少要有一种登录方式：账号密码 或 手机号
        # 如果填了账号，则需要同时填密码
        if account and not password:
            flash("请输入密码。", "warning")
            return render_template("register.html")

        # 如果填了手机号，则需要验证码
        if phone and not sms_code:
            flash("请输入短信验证码。", "warning")
            return render_template("register.html")

        # 账号和手机号至少填一个
        if not account and not phone:
            flash("请至少填写账号密码或手机号码中的一种。", "warning")
            return render_template("register.html")

        # 验证码校验（MVP阶段使用模拟验证码 1234）
        if phone:
            if sms_code != Config.SMS_MOCK_CODE:
                flash("验证码错误。", "danger")
                return render_template("register.html")

        # 检查账号是否已被注册
        if account:
            existing_user = User.query.filter_by(account=account).first()
            if existing_user:
                flash(f"账号 '{account}' 已被注册，请换一个。", "danger")
                return render_template("register.html")

        # =================================================================
        # 创建新用户
        # =================================================================
        user = User()
        user.username = username
        user.account = account if account else f"phone_{phone}"  # 纯手机号注册时自动生成账号
        user.phone = phone
        # generate_password_hash() 把明文密码变成不可逆的哈希值
        # 参数 method='pbkdf2:sha256' 是哈希算法
        # PBKDF2 是目前业界标准，比老旧的 MD5/SHA1 安全得多
        user.password_hash = generate_password_hash(
            password if password else phone  # 纯手机号注册，密码默认等于手机号
        )
        db.session.add(user)
        db.session.commit()

        flash("注册成功！请使用您的账号密码登录。", "success")
        return redirect(url_for("login"))

    # GET 请求 — 显示注册页面
    return render_template("register.html")


# ============================================================================
# 路由三：主页面
# ============================================================================

@app.route("/")
@app.route("/index")
@login_required
def index():
    """
    主页面 — 用户登录后看到的第一个页面。

    包含两个核心入口：
      - "我要查询" → 搜索已有方言数据
      - "我要采集" → 录入新的方言数据

    也展示一些基本统计信息。
    """
    # 统计数据库中的信息量（用于首页展示）
    stats = {
        "entry_count": Entry.query.filter_by(status="approved").count(),
        "user_count": User.query.count(),
        "pending_count": Entry.query.filter_by(status="pending").count(),
    }
    return render_template("index.html", stats=stats)


# ============================================================================
# 路由四：个人信息
# ============================================================================

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """个人信息页面 — 查看和修改个人信息"""
    if request.method == "POST":
        # 处理信息修改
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
        "profile.html", my_entries=my_entries, my_records=my_records
    )


# ============================================================================
# 路由五：搜索与查询（核心功能）
# ============================================================================

@app.route("/search", methods=["GET", "POST"])
@login_required
def search():
    """
    搜索页面 — 方言数据的核心查询入口。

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
    return render_template("search.html", search_mode=search_mode)


@app.route("/search/entry")
@login_required
def search_entry():
    """
    执行"条目搜索"。

    搜索逻辑：
      1. 获取用户选择的类别和输入的关键词
      2. 在 Entry 表中模糊搜索（LIKE 查询）
      3. 找到匹配的词条后，连带查出每个词条在各方言区的读音信息
      4. 按方言区分组展示（方便折叠浏览）

    技术说明 — 模糊搜索：
      SQL 的 LIKE '%关键词%' 表示只要包含关键词就匹配
      比如搜"一"，会匹配到"一"、"一百"、"一一对应"等
    """
    # 获取搜索参数
    category = request.args.get("category", "").strip()      # 词条类别
    keyword = request.args.get("keyword", "").strip()         # 搜索关键词
    dialect_filter = request.args.get("dialect", "").strip()  # 方言区筛选（可选）
    page = request.args.get("page", 1, type=int)              # 当前页码

    if not keyword:
        flash("请输入要搜索的内容。", "warning")
        return redirect(url_for("search"))

    # 构建查询
    # Entry.query 是 SQLAlchemy 的查询对象
    # filter() 相当于 SQL 的 WHERE，可以链式调用
    query = Entry.query.filter(
        Entry.word.contains(keyword),  # 词条包含关键词（模糊匹配）
        Entry.status.in_(["approved", "pending"])  # 显示已审核和待审核的
    )

    # 如果用户选了类别，进一步过滤
    if category:
        query = query.filter(Entry.category == category)

    # 分页
    # paginate() 把结果分成多页
    # page: 第几页
    # per_page: 每页多少条
    # error_out=False: 如果页码超出范围不报错，返回空列表
    entries_page = query.order_by(Entry.word).paginate(
        page=page,
        per_page=app.config["ITEMS_PER_PAGE"],
        error_out=False,
    )

    # 组织数据：为每个词条查出它在各方言区的读音记录
    results = []
    for entry in entries_page.items:
        records_query = DialectRecord.query.filter(
            DialectRecord.entry_id == entry.id,
            DialectRecord.status.in_(["approved", "pending"])
        )
        if dialect_filter:
            records_query = records_query.filter(
                DialectRecord.dialect_region.contains(dialect_filter)
            )
        records = records_query.all()

        # 按方言区分组
        # 例如：{"北京官话": [record1, record2], "粤语-广州话": [record3]}
        records_by_region = {}
        for rec in records:
            if rec.dialect_region not in records_by_region:
                records_by_region[rec.dialect_region] = []
            records_by_region[rec.dialect_region].append(rec)

        results.append({
            "entry": entry,
            "records_by_region": records_by_region,
        })

    return render_template(
        "search_results.html",
        results=results,
        keyword=keyword,
        category=category,
        pagination=entries_page,
    )


@app.route("/search/ipa")
@login_required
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
        DialectRecord.status.in_(["approved", "pending"]),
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

    # 分页
    records_page = query.order_by(DialectRecord.dialect_region).paginate(
        page=page,
        per_page=app.config["ITEMS_PER_PAGE"],
        error_out=False,
    )

    # 获取所有方言区列表（用于搜索界面的下拉选项）
    all_regions = [
        r[0]
        for r in db.session.query(DialectRecord.dialect_region)
        .filter(DialectRecord.status.in_(["approved", "pending"]))
        .distinct()
        .order_by(DialectRecord.dialect_region)
        .all()
    ]

    return render_template(
        "search_ipa_results.html",
        records=records_page.items,
        ipa_keyword=ipa_keyword,
        match_mode=match_mode,
        search_scope=search_scope,
        selected_regions=regions,
        all_regions=all_regions,
        pagination=records_page,
    )


# ============================================================================
# 路由六：词条详情页
# ============================================================================

@app.route("/entry/<int:entry_id>")
@login_required
def entry_detail(entry_id):
    """
    词条详情页 — 显示某个词条在各方言区的全部读音信息。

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

    # 只显示已审核的数据
    records = DialectRecord.query.filter(
        DialectRecord.entry_id == entry.id,
        DialectRecord.status.in_(["approved", "pending"])
    ).order_by(DialectRecord.dialect_region).all()

    # 按方言区分组
    records_by_region = {}
    for rec in records:
        if rec.dialect_region not in records_by_region:
            records_by_region[rec.dialect_region] = []
        records_by_region[rec.dialect_region].append(rec)

    return render_template(
        "entry_detail.html",
        entry=entry,
        records_by_region=records_by_region,
    )


# ============================================================================
# 路由七：数据采集 / 录入
# ============================================================================

@app.route("/collect", methods=["GET", "POST"])
@login_required
def collect():
    """
    数据采集页面 — 用户搜索或新建词条，然后补充方言数据。

    这是"用户贡献"的核心入口。

    工作流程：
      1. 用户选择词条类型（单字/短语/句子/长篇语料）
      2. 输入词条名称搜索
      3. 如果词条存在 → 在缺失字段处显示"录入"按钮
      4. 如果词条不存在 → 引导用户创建新词条，并填写相关信息
      5. 所有提交的数据进入审核表（status=pending），而不是直接进正式库
    """
    # 获取当前用户所在地区（从个人信息中读取，默认空）
    user_region = request.args.get("region", "").strip()

    if request.method == "POST":
        action = request.form.get("action", "")

        # ----------------------------------------------------------------
        # 情况1：创建新词条
        # ----------------------------------------------------------------
        if action == "create_entry":
            word = request.form.get("word", "").strip()
            category = request.form.get("category", "").strip()

            if not word:
                flash("请输入词条内容。", "warning")
                return redirect(url_for("collect"))

            # 检查是否已存在相同的词条
            existing = Entry.query.filter_by(word=word, category=category).first()
            if existing:
                flash(f"词条'{word}'已存在，请直接搜索后补充数据。", "info")
                return redirect(
                    url_for("fill_record", entry_id=existing.id)
                )

            # 创建新词条（状态为 pending，等待审核）
            entry = Entry(
                word=word,
                category=category,
                contributor_id=current_user.id,
                status="pending",
            )
            db.session.add(entry)
            db.session.commit()
            flash(f"词条'{word}'创建成功，请补充方言数据。", "success")
            return redirect(url_for("fill_record", entry_id=entry.id))

        # ----------------------------------------------------------------
        # 情况2：为已有词条补充方言数据
        # ----------------------------------------------------------------
        elif action == "add_record":
            entry_id = request.form.get("entry_id", type=int)
            entry = Entry.query.get_or_404(entry_id)

            dialect_region = request.form.get("dialect_region", "").strip()
            ipa = request.form.get("ipa", "").strip()

            if not dialect_region:
                flash("请填写方言区/方言点名称。", "warning")
                return redirect(url_for("fill_record", entry_id=entry_id))

            # 处理音频文件上传
            audio_filename = ""
            audio_file = request.files.get("audio_file")
            if audio_file and audio_file.filename:
                if allowed_audio_file(audio_file.filename):
                    original_name = secure_filename(audio_file.filename)
                    ext = original_name.rsplit(".", 1)[1].lower()
                    audio_filename = f"{uuid.uuid4().hex}.{ext}"
                    audio_path = os.path.join(
                        app.config["UPLOAD_FOLDER"], audio_filename
                    )
                    audio_file.save(audio_path)
                else:
                    flash("音频文件格式不支持，仅支持 wav/mp3/m4a/ogg/webm/aac。", "warning")
                    return redirect(url_for("fill_record", entry_id=entry_id))

            # 无条件更新词条的声母、韵母、声调（即使清空也保存）
            entry.shengmu = request.form.get("shengmu", "").strip()
            entry.yunmu = request.form.get("yunmu", "").strip()
            entry.shengdiao = request.form.get("shengdiao", "").strip()
            # 修改后需重新审核
            if entry.status == "approved":
                entry.status = "pending"

            # 无条件更新词条的音韵信息（即使清空也保存）
            if entry.category == 'single_char':
                entry.old_she = request.form.get("old_she", "").strip()
                entry.old_deng = request.form.get("old_deng", "").strip()
                entry.old_hu = request.form.get("old_hu", "").strip()
                entry.old_diao = request.form.get("old_diao", "").strip()
                entry.old_yun = request.form.get("old_yun", "").strip()
                entry.old_niu = request.form.get("old_niu", "").strip()
                entry.mid_she = request.form.get("mid_she", "").strip()
                entry.mid_deng = request.form.get("mid_deng", "").strip()
                entry.mid_hu = request.form.get("mid_hu", "").strip()
                entry.mid_diao = request.form.get("mid_diao", "").strip()
                entry.mid_yun = request.form.get("mid_yun", "").strip()
                entry.mid_niu = request.form.get("mid_niu", "").strip()
                entry.fanqie_shang = request.form.get("fanqie_shang", "").strip()
                entry.fanqie_xia = request.form.get("fanqie_xia", "").strip()

            # 修改音韵信息后需重新审核
            if entry.status == "approved":
                entry.status = "pending"

            # 检查是否已存在同词条+同方言区的记录，存在则更新，不存在则新建
            existing_record = DialectRecord.query.filter_by(
                entry_id=entry_id,
                dialect_region=dialect_region
            ).first()
            if existing_record:
                existing_record.ipa = ipa
                existing_record.audio_file = audio_filename
                existing_record.dialect_region = dialect_region
                # 修改后重置为待审核，保证数据经过审核流程
                existing_record.status = "pending"
                # 显式加入 session，确保修改被追踪
                db.session.add(existing_record)
            else:
                record = DialectRecord(
                    entry_id=entry_id,
                    dialect_region=dialect_region,
                    ipa=ipa,
                    audio_file=audio_filename,
                    contributor_id=current_user.id,
                    status="pending",
                )
                db.session.add(record)
                # 新建记录才奖励积分
                points_map = {
                    "single_char": 1,
                    "phrase": 2,
                    "sentence": 3,
                    "long_text": 5,
                }
                current_user.points += points_map.get(entry.category, 1)

            db.session.commit()
            flash("方言数据提交成功！等待审核通过后即可在搜索中查询到。", "success")
            return redirect(url_for("entry_detail", entry_id=entry_id))


        elif action == "update_record":
            record_id = request.form.get("record_id", type=int)
            record = DialectRecord.query.get_or_404(record_id)
            record.dialect_region = request.form.get("dialect_region", "").strip()
            record.ipa = request.form.get("ipa", "").strip()
            # 更新音频
            audio_file = request.files.get("audio_file")
            if audio_file and audio_file.filename:
                if allowed_audio_file(audio_file.filename):
                    original_name = secure_filename(audio_file.filename)
                    ext = original_name.rsplit(".", 1)[1].lower()
                    audio_filename = f"{uuid.uuid4().hex}.{ext}"
                    audio_path = os.path.join(app.config["UPLOAD_FOLDER"], audio_filename)
                    audio_file.save(audio_path)
                    if record.audio_file:
                        try:
                            os.remove(os.path.join(app.config["UPLOAD_FOLDER"], record.audio_file))
                        except OSError:
                            pass
                    record.audio_file = audio_filename
            record.status = "pending"
            db.session.add(record)
            db.session.commit()
            flash("方言记录已更新，等待审核。", "success")
            return redirect(url_for("fill_record", entry_id=record.entry_id))
    # GET 请求 — 显示采集页面
    return render_template("collect.html")


@app.route("/collect/search_entry")
@login_required
def collect_search_entry():
    """
    在采集流程中搜索词条 — AJAX 接口，返回 JSON 数据。

    AJAX（Asynchronous JavaScript And XML）：
      传统的网页交互是"点击 → 跳转 → 整个页面刷新"。
      AJAX 可以"后台悄悄请求数据 → 局部更新页面"，不刷新整页。
      这样用户体验更流畅，尤其在手机上。

    这个接口前端用 JavaScript 的 fetch() 调用。
    """
    keyword = request.args.get("keyword", "").strip()
    category = request.args.get("category", "").strip()

    if not keyword:
        return jsonify([])

    query = Entry.query.filter(Entry.word.contains(keyword))
    if category:
        query = query.filter(Entry.category == category)

    entries = query.limit(10).all()

    # 把查询结果转换为 JSON 格式返回
    return jsonify(
        [
            {
                "id": e.id,
                "word": e.word,
                "category": e.category,
                "status": e.status,
            }
            for e in entries
        ]
    )


@app.route("/collect/fill/<int:entry_id>", methods=["GET", "POST"])
@login_required
def fill_record(entry_id):
    """
    为词条补充方言数据页面。

    根据词条类别（单字/短语等），显示不同的表单字段：
      - 单字：条目名 + 方言区 + 声母 + 韵母 + 声调 + 反切 + 上古音韵(6字段) + 中古音韵(6字段) + IPA + 音频
      - 短语/句子/长篇：条目名 + 方言区 + 拼音 + IPA + 音频
    """
    entry = Entry.query.get_or_404(entry_id)

    # 获取该词条已有的（已通过的）方言记录，展示在页面上作为参考
    existing_records = DialectRecord.query.filter(
        DialectRecord.entry_id == entry_id,
        DialectRecord.status.in_(["approved", "pending"])
    ).all()
    records_by_region = {}
    for rec in existing_records:
        if rec.dialect_region not in records_by_region:
            records_by_region[rec.dialect_region] = []
        records_by_region[rec.dialect_region].append(rec)

    return render_template(
        "fill_record.html",
        entry=entry,
        records_by_region=records_by_region,
    )


# ============================================================================
# 路由八：审核后台
# ============================================================================

@app.route("/review")
@login_required
@reviewer_required
def review_dashboard():
    """
    审核后台仪表盘 — 审核员登录后看到的页面。

    显示统计数据：待审核数、今日通过数、累计通过/拒绝数。
    """
    from sqlalchemy import func
    pending_entries = Entry.query.filter_by(status="pending").count()
    pending_records = DialectRecord.query.filter_by(status="pending").count()
    # 今日通过数：帮助审核员了解当天工作量
    approved_today = DialectRecord.query.filter(
        DialectRecord.status.in_(["approved", "pending"]),
        func.date(DialectRecord.created_at) == func.date(datetime.utcnow())
    ).count()
    total_approved = Entry.query.filter_by(status="approved").count()
    total_rejected = Entry.query.filter_by(status="rejected").count()
    return render_template(
        "review_dashboard.html",
        pending_entries=pending_entries,
        pending_records=pending_records,
        approved_today=approved_today,
        total_approved=total_approved,
        total_rejected=total_rejected,
    )


@app.route("/review/entries")
@login_required
@reviewer_required
def review_entries():
    """审核词条列表"""
    page = request.args.get("page", 1, type=int)
    entries = Entry.query.filter_by(status="pending").order_by(
        Entry.created_at.desc()
    ).paginate(
        page=page,
        per_page=app.config["ITEMS_PER_PAGE"],
        error_out=False,
    )
    return render_template("review_entries.html", pagination=entries)


@app.route("/review/records")
@login_required
@reviewer_required
def review_records():
    """审核方言记录列表"""
    page = request.args.get("page", 1, type=int)
    records = DialectRecord.query.filter_by(status="pending").order_by(
        DialectRecord.created_at.desc()
    ).paginate(
        page=page,
        per_page=app.config["ITEMS_PER_PAGE"],
        error_out=False,
    )
    return render_template("review_records.html", pagination=records)


@app.route("/review/approve_entry/<int:entry_id>", methods=["POST"])
@login_required
@reviewer_required
def approve_entry(entry_id):
    """审核通过某个词条"""
    entry = Entry.query.get_or_404(entry_id)
    entry.status = "approved"
    db.session.commit()
    flash(f"词条'{entry.word}'已审核通过。", "success")
    return redirect(url_for("review_entries"))


@app.route("/review/reject_entry/<int:entry_id>", methods=["POST"])
@login_required
@reviewer_required
def reject_entry(entry_id):
    """拒绝某个词条，可选填写拒绝原因"""
    entry = Entry.query.get_or_404(entry_id)
    entry.status = "rejected"
    reason = request.form.get("reason", "").strip()
    if reason:
        entry.reject_reason = reason
    db.session.commit()
    if reason:
        flash(f"词条'{entry.word}'已被拒绝。原因：{reason}", "info")
    else:
        flash(f"词条'{entry.word}'已被拒绝。", "info")
    return redirect(url_for("review_entries"))


@app.route("/review/approve_all_entries", methods=["POST"])
@login_required
@reviewer_required
def approve_all_entries():
    """
    一键通过所有待审核的词条。

    与 approve_all_records 对称，
    批量将所有 pending 状态的词条改为 approved。
    """
    count = Entry.query.filter_by(status="pending").update(
        {"status": "approved"}
    )
    db.session.commit()
    flash(f"已一键通过 {count} 个词条。", "success")
    return redirect(url_for("review_entries"))


@app.route("/review/approve_record/<int:record_id>", methods=["POST"])
@login_required
@reviewer_required
def approve_record(record_id):
    """审核通过某条方言记录"""
    record = DialectRecord.query.get_or_404(record_id)
    record.status = "approved"
    db.session.commit()
    flash(f"方言记录（{record.dialect_region}）已审核通过。", "success")
    return redirect(url_for("review_records"))


@app.route("/review/reject_record/<int:record_id>", methods=["POST"])
@login_required
@reviewer_required
def reject_record(record_id):
    """拒绝某条方言记录，可选填写拒绝原因"""
    record = DialectRecord.query.get_or_404(record_id)
    record.status = "rejected"
    reason = request.form.get("reason", "").strip()
    if reason:
        record.reject_reason = reason
    db.session.commit()
    if reason:
        flash(f"方言记录（{record.dialect_region}）已被拒绝。原因：{reason}", "info")
    else:
        flash(f"方言记录（{record.dialect_region}）已被拒绝。", "info")
    return redirect(url_for("review_records"))


@app.route("/review/approve_all_records", methods=["POST"])
@login_required
@reviewer_required
def approve_all_records():
    """一键通过所有待审核的方言记录"""
    count = DialectRecord.query.filter_by(status="pending").update(
        {"status": "approved"}
    )
    db.session.commit()
    flash(f"已一键通过 {count} 条方言记录。", "success")
    return redirect(url_for("review_records"))


# ============================================================================
# 路由九：数据编辑与删除（仅管理员）
# ============================================================================

@app.route("/entry/<int:entry_id>/edit", methods=["GET", "POST"])
@login_required
@reviewer_required
def edit_entry(entry_id):
    """编辑词条及所有关联方言记录（仅审核员可操作）"""
    entry = Entry.query.get_or_404(entry_id)
    records = DialectRecord.query.filter_by(entry_id=entry.id).order_by(
        DialectRecord.dialect_region
    ).all()

    if request.method == "POST":
        word = request.form.get("word", "").strip()
        category = request.form.get("category", "").strip()
        shengmu = request.form.get("shengmu", "").strip()
        yunmu = request.form.get("yunmu", "").strip()
        shengdiao = request.form.get("shengdiao", "").strip()
        old_she = request.form.get("old_she", "").strip()
        old_deng = request.form.get("old_deng", "").strip()
        old_hu = request.form.get("old_hu", "").strip()
        old_diao = request.form.get("old_diao", "").strip()
        old_yun = request.form.get("old_yun", "").strip()
        old_niu = request.form.get("old_niu", "").strip()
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

        if category not in ("single_char", "phrase", "sentence", "long_text"):
            flash("无效的类别。", "warning")
            return render_template("edit_entry.html", entry=entry, records=records)

        entry.word = word
        entry.category = category
        entry.shengmu = shengmu
        entry.yunmu = yunmu
        entry.shengdiao = shengdiao
        if category == "single_char":
            entry.old_she = old_she
            entry.old_deng = old_deng
            entry.old_hu = old_hu
            entry.old_diao = old_diao
            entry.old_yun = old_yun
            entry.old_niu = old_niu
            entry.mid_she = mid_she
            entry.mid_deng = mid_deng
            entry.mid_hu = mid_hu
            entry.mid_diao = mid_diao
            entry.mid_yun = mid_yun
            entry.mid_niu = mid_niu
            entry.fanqie_shang = fanqie_shang
            entry.fanqie_xia = fanqie_xia
        else:
            entry.old_she = ""
            entry.old_deng = ""
            entry.old_hu = ""
            entry.old_diao = ""
            entry.old_yun = ""
            entry.old_niu = ""
            entry.mid_she = ""
            entry.mid_deng = ""
            entry.mid_hu = ""
            entry.mid_diao = ""
            entry.mid_yun = ""
            entry.mid_niu = ""
            entry.fanqie_shang = ""
            entry.fanqie_xia = ""

        # 更新每条方言记录
        for record in records:
            prefix = f"record_{record.id}_"
            record.dialect_region = request.form.get(prefix + "dialect_region", "").strip()
            record.ipa = request.form.get(prefix + "ipa", "").strip()

            # 替换录音
            audio_file = request.files.get(prefix + "audio_file")
            if audio_file and audio_file.filename:
                if allowed_audio_file(audio_file.filename):
                    if record.audio_file:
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
    records = DialectRecord.query.filter_by(entry_id=entry.id).all()
    for rec in records:
        if rec.audio_file:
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


@app.route("/record/<int:record_id>/edit", methods=["GET", "POST"])
@login_required
@reviewer_required
def edit_record(record_id):
    """编辑方言记录（仅审核员可操作）"""
    record = DialectRecord.query.get_or_404(record_id)

    if request.method == "POST":
        dialect_region = request.form.get("dialect_region", "").strip()
        ipa = request.form.get("ipa", "").strip()

        if not dialect_region:
            flash("方言区不能为空。", "warning")
            return render_template("edit_record.html", record=record)

        # 处理音频文件替换
        audio_file = request.files.get("audio_file")
        if audio_file and audio_file.filename:
            if allowed_audio_file(audio_file.filename):
                # 删除旧音频文件
                if record.audio_file:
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
                return render_template("edit_record.html", record=record)

        record.dialect_region = dialect_region
        record.ipa = ipa
        db.session.commit()
        flash(f"方言记录（{dialect_region}）已更新。", "success")
        return redirect(url_for("entry_detail", entry_id=record.entry_id))

    return render_template("edit_record.html", record=record)


@app.route("/record/<int:record_id>/delete", methods=["POST"])
@login_required
@reviewer_required
def delete_record(record_id):
    """删除单条方言记录及其音频文件（仅审核员可操作）"""
    record = DialectRecord.query.get_or_404(record_id)
    entry_id = record.entry_id

    if record.audio_file:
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
    all_entries = Entry.query.filter(Entry.status.in_(["approved", "pending"])).all()
    random_entries = random.sample(all_entries, min(10, len(all_entries)))
    return render_template("correction.html", random_entries=random_entries)


# ============================================================================
# 路由十一：音频文件访问
# ============================================================================

@app.route("/audio/<filename>")
@login_required
def serve_audio(filename):
    """
    提供音频文件访问。

    安全考虑：
      这里的音频都是方言调查录音，属于敏感个人信息（声纹）。
      在正式部署时，应该：
        1. 加上登录验证（@login_required）
        2. 记录每次访问日志（谁、什么时候、听了什么）
        3. 考虑加上水印/签名防止滥用
      MVP 阶段为了开发调试方便，暂时不做限制。
    """
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


# ============================================================================
# 路由十二：API 接口
# ============================================================================

@app.route("/api/regions")
@login_required
def api_regions():
    """
    提供方言区列表的 JSON API。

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
        .filter(DialectRecord.status.in_(["approved", "pending"]))
        .distinct()
        .order_by(DialectRecord.dialect_region)
        .all()
    ]
    return jsonify(regions)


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

    # 查询数据
    query = DialectRecord.query.filter(DialectRecord.status.in_(["approved", "pending"]))
    if keyword:
        # 通过关联查询：找到词条名包含关键词的方言记录
        query = query.join(Entry).filter(Entry.word.contains(keyword))
    if category:
        query = query.join(Entry).filter(Entry.category == category)
    records = query.order_by(Entry.word, DialectRecord.dialect_region).all()

    # 在内存中构建 CSV 内容
    # StringIO 是一个"假的文件对象"，数据存在内存里而非硬盘上
    output = StringIO()
    writer = csv.writer(output)

    # 写入表头
    writer.writerow(
        ["词条", "类别", "方言区", "汉语拼音", "国际音标(IPA)",
         "上古音", "中古音", "音频文件"]
    )

    # 写入数据行
    for rec in records:
        writer.writerow(
            [
                rec.entry.word if rec.entry else "",
                rec.entry.category if rec.entry else "",
                rec.dialect_region,
                rec.entry.shengmu if rec.entry else "",
                rec.entry.yunmu if rec.entry else "",
                rec.entry.shengdiao if rec.entry else "",
                rec.entry.fanqie_shang if rec.entry else "",
                rec.entry.fanqie_xia if rec.entry else "",
                rec.entry.old_she if rec.entry else "",
                rec.entry.old_deng if rec.entry else "",
                rec.entry.old_hu if rec.entry else "",
                rec.entry.old_diao if rec.entry else "",
                rec.entry.old_yun if rec.entry else "",
                rec.entry.old_niu if rec.entry else "",
                rec.entry.mid_she if rec.entry else "",
                rec.entry.mid_deng if rec.entry else "",
                rec.entry.mid_hu if rec.entry else "",
                rec.entry.mid_diao if rec.entry else "",
                rec.entry.mid_yun if rec.entry else "",
                rec.entry.mid_niu if rec.entry else "",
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
        "pinyin": 拼音,
        "ipa": 国际音标,
        "old_she": 上古摄, "old_deng": 上古等, "old_hu": 上古呼, "old_diao": 上古调, "old_yun": 上古韵, "old_niu": 上古纽,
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
        '国际音标': 'ipa', 'ipa': 'ipa', 'IPA': 'ipa', '音标': 'ipa',
        '上古摄': 'old_she', 'old_she': 'old_she',
        '上古等': 'old_deng', 'old_deng': 'old_deng',
        '上古呼': 'old_hu', 'old_hu': 'old_hu',
        '上古调': 'old_diao', 'old_diao': 'old_diao',
        '上古韵': 'old_yun', 'old_yun': 'old_yun',
        '上古纽': 'old_niu', 'old_niu': 'old_niu',
        '中古摄': 'mid_she', 'mid_she': 'mid_she',
        '中古等': 'mid_deng', 'mid_deng': 'mid_deng',
        '中古呼': 'mid_hu', 'mid_hu': 'mid_hu',
        '中古调': 'mid_diao', 'mid_diao': 'mid_diao',
        '中古韵': 'mid_yun', 'mid_yun': 'mid_yun',
        '中古纽': 'mid_niu', 'mid_niu': 'mid_niu',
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
                "shengmu": safe_str(row.get('shengmu', '')),
                "yunmu": safe_str(row.get('yunmu', '')),
                "shengdiao": safe_str(row.get('shengdiao', '')),
                "fanqie_shang": safe_str(row.get('fanqie_shang', '')),
                "fanqie_xia": safe_str(row.get('fanqie_xia', '')),
                "old_she": safe_str(row.get('old_she', '')),
                "old_deng": safe_str(row.get('old_deng', '')),
                "old_hu": safe_str(row.get('old_hu', '')),
                "old_diao": safe_str(row.get('old_diao', '')),
                "old_yun": safe_str(row.get('old_yun', '')),
                "old_niu": safe_str(row.get('old_niu', '')),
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
                    "existing_status": existing.status,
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
    确认导入：将预览中的新记录写入数据库。

    所有导入的数据状态为 pending（待审核），
    与用户手动录入的数据走相同的审核流程。

    每导入一行奖励积分（和手动录入一致的规则）。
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

        # 创建词条（状态为 pending，等待审核）
        entry = Entry(
            word=row["word"],
            category=row["category"],
            shengmu=row.get("shengmu", ""),
            yunmu=row.get("yunmu", ""),
            shengdiao=row.get("shengdiao", ""),
            fanqie_shang=row.get("fanqie_shang", ""),
            fanqie_xia=row.get("fanqie_xia", ""),
            old_she=row.get("old_she", ""),
            old_deng=row.get("old_deng", ""),
            old_hu=row.get("old_hu", ""),
            old_diao=row.get("old_diao", ""),
            old_yun=row.get("old_yun", ""),
            old_niu=row.get("old_niu", ""),
            mid_she=row.get("mid_she", ""),
            mid_deng=row.get("mid_deng", ""),
            mid_hu=row.get("mid_hu", ""),
            mid_diao=row.get("mid_diao", ""),
            mid_yun=row.get("mid_yun", ""),
            mid_niu=row.get("mid_niu", ""),
            contributor_id=current_user.id,
            status="pending",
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
                status="pending",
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

    flash(f"导入完成！成功导入 {success_count} 个词条，跳过 {skip_count} 个。数据需审核后才能在搜索中查到。", "success")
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

    query = DialectRecord.query.filter(DialectRecord.status.in_(["approved", "pending"]))
    if keyword:
        query = query.join(Entry).filter(Entry.word.contains(keyword))
    if category:
        query = query.join(Entry).filter(Entry.category == category)
    records = query.order_by(Entry.word, DialectRecord.dialect_region).all()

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

    # 表格数据（表头 + 数据行）
    table_data = [["词条", "类别", "方言区", "拼音", "国际音标", "上古音", "中古音"]]
    for rec in records:
        table_data.append([
            rec.entry.word if rec.entry else "",
            cat_map.get(rec.entry.category, "") if rec.entry else "",
            rec.dialect_region,
            rec.entry.shengmu if rec.entry else "",
            rec.entry.yunmu if rec.entry else "",
            rec.entry.shengdiao if rec.entry else "",
            rec.entry.fanqie_shang if rec.entry else "",
            rec.entry.fanqie_xia if rec.entry else "",
            rec.entry.old_she if rec.entry else "",
            rec.entry.old_deng if rec.entry else "",
            rec.entry.old_hu if rec.entry else "",
            rec.entry.old_diao if rec.entry else "",
            rec.entry.old_yun if rec.entry else "",
            rec.entry.old_niu if rec.entry else "",
            rec.entry.mid_she if rec.entry else "",
            rec.entry.mid_deng if rec.entry else "",
            rec.entry.mid_hu if rec.entry else "",
            rec.entry.mid_diao if rec.entry else "",
            rec.entry.mid_yun if rec.entry else "",
            rec.entry.mid_niu if rec.entry else "",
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
    app.run(debug=True, host="0.0.0.0", port=5000)
