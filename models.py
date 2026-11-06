"""
=============================================================================
models.py — 数据库模型定义
=============================================================================
这个文件定义了整个系统的"数据结构"。

对中文系同学的理解指南：
  如果把整个软件比作一个图书馆，那 models.py 就是在定义
  "图书卡片"上要写哪些项目（书名、作者、ISBN…），
  以及"借书卡"上要写哪些项目（借书人、借阅日期…）。
  每一张卡片就是一个"模型"（Model），对应数据库中的一张"表"（Table）。

核心概念 — ORM（Object-Relational Mapping，对象关系映射）：
  传统上操作数据库需要写 SQL 语句，比如：
    SELECT * FROM user WHERE account = 'zhangsan';
  但 SQLAlchemy 让我们可以用 Python 的"类"和"对象"来操作数据库：
    User.query.filter_by(account='zhangsan').first()
  这样我们全程用 Python 思维，不需要学 SQL 语法。

核心概念 — 数据库关系：
  数据库中有三种基本关系：
  1. 一对一（One-to-One）：一个用户对应一个身份证号
  2. 一对多（One-to-Many）：一个用户可以贡献多条方言记录
  3. 多对多（Many-to-Many）：一个词条可以出现在多个方言区，一个方言区有多个词条
=============================================================================
"""

# ---------------------------------------------------------------------------
# 导入必要的库
# ---------------------------------------------------------------------------
# Flask-SQLAlchemy 是 Flask 框架的数据库扩展
# 它把 Python 对象（类的实例）和数据库的记录（行）关联起来
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import validates

# Flask-Login 中的 UserMixin 提供了用户登录所需的默认方法
# 比如 is_authenticated（是否已登录）、is_active（账号是否激活）等
from flask_login import UserMixin

# datetime 用于记录时间（如用户注册时间、数据提交时间）
from datetime import datetime

# ---------------------------------------------------------------------------
# 创建数据库对象
# ---------------------------------------------------------------------------
# db 是整个应用操作数据库的"入口"，所有增删改查都通过它
# 在 app.py 中会调用 db.init_app(app) 来把它和 Flask 绑定
db = SQLAlchemy()


def strip_tone(py):
    """
    把带声调的拼音转成无调拼音：wǒ -> wo、lǜ -> lü。

    用于维护 entry.pinyin_no_tone 冗余列（按拼音检索的快速匹配）。
    """
    tone_map = {
        "ā": "a", "á": "a", "ǎ": "a", "à": "a",
        "ē": "e", "é": "e", "ě": "e", "è": "e",
        "ī": "i", "í": "i", "ǐ": "i", "ì": "i",
        "ō": "o", "ó": "o", "ǒ": "o", "ò": "o",
        "ū": "u", "ú": "u", "ǔ": "u", "ù": "u",
        "ǖ": "ü", "ǘ": "ü", "ǚ": "ü", "ǜ": "ü",
        "ń": "n", "ň": "n", "ḿ": "m",
    }
    return "".join(tone_map.get(ch, ch) for ch in (py or ""))


# ============================================================================
# 模型一：用户表（User）
# ============================================================================
class User(UserMixin, db.Model):
    """
    用户模型 — 存储所有注册用户的信息。

    类比理解：就像图书馆的"读者证"，每个读者一个编号，记录基本信息。

    继承关系说明：
      - db.Model：表示这是一个数据库模型，会自动映射为数据库中的一张表
      - UserMixin：Flask-Login 提供的混入类，让这个模型具备登录所需的方法
    """

    # __tablename__ 指定数据库中这个表的名字
    # 如果不写，Flask 会自动用小写的类名 user 作为表名
    __tablename__ = "user"

    # ------------------------------------------------------------------
    # 下面是表的列（字段）定义
    # db.Column() 的第一个参数是数据类型，后面的参数是约束条件
    # ------------------------------------------------------------------

    # id：主键（Primary Key）
    # 每个用户有一个唯一的数字编号，从 1 开始自动递增
    # 就像学号一样，唯一标识一个人
    id = db.Column(db.Integer, primary_key=True, comment="用户唯一编号")

    # username：用户名（昵称），可重复
    # String(64) 表示最多存 64 个字符
    # nullable=False 表示必填，不能为空
    username = db.Column(
        db.String(64), nullable=False, comment="用户名（昵称，可重复）"
    )

    # account：登录账号，必须唯一
    # unique=True 保证数据库里不会出现两个相同的账号
    # 就像邮箱地址一样，每人独一份
    account = db.Column(
        db.String(64), unique=True, nullable=False, comment="登录账号（唯一）"
    )

    # password_hash：密码的哈希值（不是明文密码！）
    # 安全原理：
    #   绝对不能把用户的真实密码直接存数据库！
    #   如果数据库泄露，所有用户的密码就全暴露了。
    #   我们用一种叫"哈希"（Hash）的算法，把密码变成一串不可逆的乱码：
    #     "123456" → "pbkdf2:sha256:600000$xxx$yyy"
    #   登录时，把用户输入的密码同样哈希一次，比较结果是否一致。
    #   这样即使黑客拿到数据库，也无法反推出原始密码。
    #   就好比：你知道 3+5=8，但看到"8"你不知道是 3+5 还是 4+4。
    password_hash = db.Column(
        db.String(256), nullable=False, comment="密码哈希值（非明文）"
    )

    # phone：手机号码
    phone = db.Column(db.String(11), default="", comment="手机号码")

    # 邮箱：与手机号"必填其一"（信息验证用）
    email = db.Column(db.String(128), default="", comment="邮箱")

    # 姓名（选填，信息验证用）
    real_name = db.Column(db.String(64), default="", comment="姓名（选填）")

    # ------------------------------------------------------------------
    # 详细信息（注册第二步 /register/profile 填写）
    # ------------------------------------------------------------------
    # 出生年月（如 2000-01）
    birth_month = db.Column(db.String(16), default="", comment="出生年月（如2000-01）")
    # 籍贯：下拉区县 + 自填街道/镇
    native_place = db.Column(db.String(128), default="", comment="籍贯（省市区县）")
    native_place_detail = db.Column(db.String(128), default="", comment="籍贯街道/镇（选填）")
    # 职业（自填）
    occupation = db.Column(db.String(128), default="", comment="职业")
    # 受教育程度（下拉六档）
    education = db.Column(db.String(32), default="", comment="受教育程度")
    # 幼年语言环境（选填）
    childhood_language = db.Column(db.String(255), default="", comment="幼年语言环境（选填）")
    # 小时候和谁一起长大（选填）
    childhood_caregiver = db.Column(db.String(128), default="", comment="小时候和谁一起长大（选填）")
    # 居住过3年以上的地方（选填，JSON 数组 [{region, detail}]）
    lived_places = db.Column(db.Text, default="", comment="居住过3年以上地点（JSON）")
    # 能说的语言（选填，JSON 数组 [{region, detail}]）
    languages_spoken = db.Column(db.Text, default="", comment="能说的语言（JSON）")
    # 详细信息是否已填写（注册第二步完成 = True）
    profile_completed = db.Column(db.Boolean, default=False, comment="详细信息是否已填写")

    # is_reviewer：是否为审核员/语料贡献人
    # Boolean 类型，默认 False（普通用户）
    # 审核员可以看到审核后台，审核用户提交的方言数据
    is_reviewer = db.Column(db.Boolean, default=False, comment="是否拥有审核权限")

    # points：积分
    # 默认 0，每贡献一个词条加相应分数
    points = db.Column(db.Integer, default=0, comment="用户积分")

    # created_at：注册时间
    # datetime.utcnow 是 UTC 时间（世界标准时间），比北京时间慢8小时
    # 为什么用 UTC？因为如果将来有海外用户，统一用 UTC 避免时区混乱
    # 显示时再转成当地时间
    created_at = db.Column(
        db.DateTime, default=datetime.utcnow, comment="注册时间"
    )

    # last_login_at：最近一次登录时间
    # 用户要求"后台把已经登录的人记录下来"——登录/注册成功时写入，
    # 既是登录存证，也便于排查"谁最近用过"。
    last_login_at = db.Column(db.DateTime, comment="最近登录时间")

    # ------------------------------------------------------------------
    # 关系定义
    # ------------------------------------------------------------------
    # 以下是 SQLAlchemy 的"关系"（relationship）功能
    # 通过 relationship，可以直接用 Python 语法访问关联的数据
    # 比如：user.dialect_records 就能获取该用户提交的所有方言记录
    # 而不需要手动去另一个表里查

    # 一个用户可以提交多条方言记录（一对多关系）
    # backref='contributor' 表示在 DialectRecord 那边可以用 record.contributor 反查用户
    dialect_records = db.relationship(
        "DialectRecord", backref="contributor", lazy="dynamic"
    )

    # 一个用户可以创建多个词条（一对多关系）
    entries = db.relationship("Entry", backref="creator", lazy="dynamic")

    def __repr__(self):
        """
        对象的"自我介绍"，调试时方便打印查看。
        比如 print(user) 会显示 <User 张三>
        """
        return f"<User {self.username}>"


# ============================================================================
# 模型二：词条表（Entry）
# ============================================================================
class Entry(db.Model):
    """
    词条模型 — 每个词条代表一个"被调查的语言单位"。

    类比理解：就像字典的"词头"（headword）。
    一部《新华字典》有几万个词头（字），每个词头下面有注音、释义。
    这里的 Entry 就是那些词头（单字、短语、句子、长篇语料）。

    注意：Entry 只存词条本身的信息（是什么字/词、什么类型），
    具体每个方言区怎么读、音韵地位是什么，存在 DialectRecord 表里。
    这样把"词条"和"读音"分开的设计叫"数据库规范化"。
    """

    __tablename__ = "entry"

    # (word, pinyin) 唯一：多音字保留多个拼音，每个拼音一条记录
    __table_args__ = (
        db.UniqueConstraint("word", "pinyin", name="uq_entry_word_pinyin"),
    )

    id = db.Column(db.Integer, primary_key=True, comment="词条唯一编号")
    word = db.Column(
        db.String(512), nullable=False, comment="词条内容（单字）"
    )

    # 上古音音韵地位 - 2个字段：纽（声纽）、韵（韵部）
    old_niu = db.Column(db.String(32), default="", comment="上古音-纽（声纽）")
    old_yun = db.Column(db.String(32), default="", comment="上古音-韵（韵部）")

    # 古音声母/韵母（来自 D3 古今字音对照手册：按 字+音调 对应导入）
    # 注意与 old_niu/old_yun 区分：古音声韵母是拼音式拆分（如 声母 b、韵母 a）
    gu_shengmu = db.Column(db.String(32), default="", comment="古音声母（D3手册）")
    gu_yunmu = db.Column(db.String(32), default="", comment="古音韵母（D3手册）")

    # 中古音音韵地位 - 6个字段：摄、等、呼、调、韵、纽
    mid_she = db.Column(db.String(32), default="", comment="中古音-摄")
    mid_deng = db.Column(db.String(16), default="", comment="中古音-等")
    mid_hu = db.Column(db.String(16), default="", comment="中古音-呼")
    mid_diao = db.Column(db.String(16), default="", comment="中古音-调")
    mid_yun = db.Column(db.String(32), default="", comment="中古音-韵")
    mid_niu = db.Column(db.String(32), default="", comment="中古音-纽")

    # 反切
    fanqie_shang = db.Column(db.String(16), default="", comment="反切上字")
    fanqie_xia = db.Column(db.String(16), default="", comment="反切下字")

    # 拼音 -> 完整拼音 + 拆分（声母、韵母、声调）
    # 注意：default=None（而非 ''）——没有现代拼音的条目（如 D3 古音手册补入的字）
    # 存 NULL，避免 (word, pinyin) 唯一约束把多个 NULL 当 '' 冲突
    pinyin = db.Column(db.String(128), default=None, comment="完整拼音（如 wǒ）")
    # 冗余列：去声调后的拼音（如 wǒ -> wo），供"按拼音检索"快速匹配，加索引
    pinyin_no_tone = db.Column(db.String(128), default="", comment="去声调拼音（如 wǒ->wo）")
    shengmu = db.Column(db.String(32), default=None, comment="声母")
    yunmu = db.Column(db.String(32), default=None, comment="韵母")
    shengdiao = db.Column(db.String(8), default="", comment="声调")

    # 维护 pinyin_no_tone：每次给 pinyin 赋值时自动同步（ORM 所有写点生效）
    @validates("pinyin")
    def _sync_pinyin_no_tone(self, key, value):
        self.pinyin_no_tone = strip_tone(value or "")
        return value

    contributor_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), comment="提交者编号"
    )

    # 最后修改信息：谁最后一次通过审核/编辑覆盖了这条数据（体现"覆盖效果"）
    updated_by = db.Column(db.Integer, comment="最后修改人 id（对应 user 表）")
    updated_at = db.Column(db.DateTime, comment="最后修改时间")

    created_at = db.Column(
        db.DateTime, default=datetime.utcnow, comment="创建时间"
    )

    # 注意：方言记录不再通过 ORM relationship 关联（dialect_record 已是多态关联，
    # 通过 target_id + category 指向 entry / phrase_raw / sentence_raw，
    # 查询时按 category 手动查对应表，见 app 层逻辑）。

    @property
    def updated_by_name(self):
        """最后修改人姓名（模板中直接使用：{{ entry.updated_by_name }}）"""
        if not self.updated_by:
            return ""
        user = User.query.get(self.updated_by)
        return user.username if user else f"用户#{self.updated_by}"

    def __repr__(self):
        return f"<Entry {self.word} ({self.category})>"

class Phrase_Raw(db.Model):
    """短语模型 — 存短语本身的内容与拼音（独立于单字的 entry 表）。

    注意：短语的方言读音记录不通过 ORM relationship 关联，
    方言记录表（DialectRecord）后续通过 category + 通用 id 列与短语关联，
    查询时按类型手动查对应表（见 app 层逻辑）。
    """
    __tablename__ = "phrase_raw"
    __table_args__ = (
        db.UniqueConstraint("word", "pinyin", name="uq_phrase_raw_word_pinyin"),
    )
    id = db.Column(db.Integer, primary_key=True, comment="短语唯一编号")
    word = db.Column(db.String(512), nullable=False, comment="短语内容")
    pinyin = db.Column(db.String(512), default="", comment="完整拼音")
    pinyin_trans = db.Column(db.String(512), default="", comment="变调拼音")

    contributor_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), comment="提交者编号"
    )

    updated_by = db.Column(db.Integer, comment="最后修改人 id（对应 user 表）")
    updated_at = db.Column(db.DateTime, comment="最后修改时间")

    created_at = db.Column(
        db.DateTime, default=datetime.utcnow, comment="创建时间"
    )

    @property
    def updated_by_name(self):
        """最后修改人姓名（模板中直接使用：{{ phrase.updated_by_name }}）"""
        if not self.updated_by:
            return ""
        user = User.query.get(self.updated_by)
        return user.username if user else f"用户#{self.updated_by}"

    def __repr__(self):
        return f"<Phrase_Raw {self.word}>"

class Sentence_Raw(db.Model):

    __tablename__ = "sentence_raw"
    # 句子不使用拼音（与单字/短语格式不同），仅内容唯一约束
    __table_args__ = (
        db.UniqueConstraint("word", name="uq_sentence_raw_word"),
    )

    id = db.Column(db.Integer, primary_key=True, comment="句子唯一编号")
    word = db.Column(db.String(512), nullable=False, comment="句子内容")

    contributor_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), comment="提交者编号"
    )

    updated_by = db.Column(db.Integer, comment="最后修改人 id（对应 user 表）")
    updated_at = db.Column(db.DateTime, comment="最后修改时间")

    created_at = db.Column(
        db.DateTime, default=datetime.utcnow, comment="创建时间"
    )

    @property
    def updated_by_name(self):
        """最后修改人姓名（模板中直接使用：{{ sentence.updated_by_name }}）"""
        if not self.updated_by:
            return ""
        user = User.query.get(self.updated_by)
        return user.username if user else f"用户#{self.updated_by}"

    def __repr__(self):
        return f"<Sentence_Raw {self.word}>"

class Passage_Raw(db.Model):
    """长篇语料模型 — 存篇章的标题与内容（独立于单字的 entry 表）。

    注意：篇章的方言读音记录不通过 ORM relationship 关联，
    方言记录表（DialectRecord）后续通过 category + 通用 id 列与篇章关联，
    查询时按类型手动查对应表（见 app 层逻辑）。
    """
    __tablename__ = "passage_raw"
    __table_args__ = (
        db.UniqueConstraint("content", name="uq_passage_raw_content"),
    )
    id = db.Column(db.Integer, primary_key=True, comment="篇章唯一编号")
    topic = db.Column(db.String(512), nullable=False, comment="篇章标题/主题")
    content = db.Column(db.Text, nullable=False, comment="篇章内容")
    contributor_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), comment="提交者编号"
    )

    updated_by = db.Column(db.Integer, comment="最后修改人 id（对应 user 表）")
    updated_at = db.Column(db.DateTime, comment="最后修改时间")

    created_at = db.Column(
        db.DateTime, default=datetime.utcnow, comment="创建时间"
    )

    @property
    def updated_by_name(self):
        """最后修改人姓名（模板中直接使用：{{ passage.updated_by_name }}）"""
        if not self.updated_by:
            return ""
        user = User.query.get(self.updated_by)
        return user.username if user else f"用户#{self.updated_by}"

    def __repr__(self):
        return f"<Passage_Raw {self.topic}>"

# ============================================================================
# 模型三：方言记录表（DialectRecord）
# ============================================================================
class DialectRecord(db.Model):
    """
    方言记录模型 — 存一个词条在一个方言区里的具体读音信息。

    类比理解：如果 Entry 是字典的"词头"，DialectRecord 就是词头下面的
    "具体注音条目"。同一词头在不同方言里有不同的注音，一个方言里也可能
    有多个读音（多音字/文白异读），所以词条和方言记录是"一对多"。

    举个例子：
      词条："一"
        ├─ 方言记录1：北京话，pinyin=yī，IPA=i⁵⁵，中古音：影母质韵…
        ├─ 方言记录2：广州话，pinyin=yat1，IPA=jɐt⁵，中古音：影母质韵…
        └─ 方言记录3：上海话，pinyin=yih，IPA=iɪʔ⁵，中古音：影母质韵…
    """

    __tablename__ = "audio_record"   # 音频记录表已迁入 dialect_index.db（原 dialect_record）

    id = db.Column(db.Integer, primary_key=True, comment="记录唯一编号")

    # 多态关联：一条方言记录可以指向 单字(entry)/短语(phrase_raw)/句子(sentence_raw)
    # category 标注指向哪张表，target_id 存对应表里的记录 id（不设外键约束，
    # 因为 target_id 可能指向三张不同表的 id）。
    category = db.Column(
        db.String(20), default="single_char",
        comment="指向类型：single_char/phrase/sentence"
    )
    target_id = db.Column(
        db.Integer, nullable=False, comment="指向词条 id（按 category 查对应表）"
    )

    # dialect_region：方言区/方言点名称
    # 比如"北京官话"、"粤语-广州话"、"闽语-潮汕话"等
    # 将来可以扩展为省/市/区/街道的层级结构
    dialect_region = db.Column(
        db.String(128), nullable=False, comment="方言区或方言点名称"
    )

    # ---- 索引体系字段（2026-11-01 补齐模型定义）----
    # 数据库里 audio_record 早已有这四列（由 index_sync 回填），但 ORM 模型
    # 之前没声明，导致采集页上传的录音写不进点位/编号，永远挂不上索引。
    # region_code：方言点位编码（GB/T 2260—2007 到县），对应 region.code
    # word      ：该录音对应的字目（与 entry_index.word 对齐，映射要用）
    # entry_code：录音挂到的条目编号（ZI-地区码-流水），由映射算法回填
    # map_method：映射方式（精确 / 精确(归一化) / 唯一 / 随机 / 满射 …）
    region_code = db.Column(
        db.String(16), default="", index=True, comment="方言点位编码（region.code）"
    )
    word = db.Column(db.String(32), default="", index=True, comment="录音对应的字目")
    entry_code = db.Column(
        db.String(32), default="", index=True, comment="挂接到的条目编号（ZI-…）"
    )
    map_method = db.Column(
        db.String(32), default="", comment="映射方式（精确/唯一/随机…）"
    )

    # ipa：国际音标注音（完整形式，如"我"uo³¹、"帮"pɑŋ⁵⁵）
    # 国际音标（IPA, International Phonetic Alphabet）
    # 是语言学家用来精确记录发音的一套符号系统
    ipa = db.Column(db.String(128), default="", comment="国际音标（IPA）注音")

    # ---- IPA 拆分（来自 ipas/ 记音表的三列：声 / 韵 / 调）----
    # 拆开存便于按声母、韵母、声调分别检索与统计
    # ★ 零声母约定：ipa_sheng 记作 ø（表示"没有声母"）；
    #   而完整的 ipa 字段不写 ø，只写"韵母+声调"。
    #   例："我" → ipa_sheng=ø, ipa_yun=uo, ipa_diao=31, ipa=uo³¹
    ipa_sheng = db.Column(db.String(32), default="", comment="IPA-声母（零声母记 ø）")
    ipa_yun = db.Column(db.String(32), default="", comment="IPA-韵母")
    ipa_diao = db.Column(db.String(16), default="", comment="IPA-声调（调值，如 55）")

    # audio_file：音频文件名
    # 只存文件名，实际文件存在 static/uploads/ 目录下
    # 这样数据库中存轻量级的文本引用，而不是重量级的二进制音频数据
    audio_file = db.Column(db.String(256), default="", comment="方言读音音频文件名")

    contributor_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), comment="提交者编号"
    )

    created_at = db.Column(
        db.DateTime, default=datetime.utcnow, comment="创建时间"
    )

    def __repr__(self):
        return f"<DialectRecord {self.dialect_region}: {self.ipa}>"


# ============================================================================
# 模型：方言 IPA 记音表（DialectIpa）— 与音频展示完全独立
# ============================================================================
class DialectIpa(db.Model):
    """
    方言 IPA 记音表 — 逐条存放各地方言调查表里的记音数据。

    与 DialectRecord 的区别（重要）：
      · DialectRecord 是「音频展示」用的，一行 = 一段录音，多音字会让同一段录音
        被登记多次（一个多音字的音频要展示该字所有 IPA）。
      · DialectIpa 是「古今音对比统计」用的，一行 = 调查字表里的一个条目，
        粒度天然对齐「一个音韵地位 + 一个读音」，不受多音字影响。

    数据来源：ipas/<行政区名>.xls，Sheet「记音数据」
      列 = 编号1 | 编号2 | 简化字字头 | 声 | 韵 | 调

    举例（湖南省常德市）：
      region=湖南省常德市  seq=7    word=大  sheng=t  yun=a   diao=22
      region=湖南省常德市  seq=611  word=大  sheng=t  yun=ai  diao=22
      ↑ 同一个字的两条记录 = 两个字表条目，本来就该分开存
    """

    __tablename__ = "dialect_ipa"

    id = db.Column(db.Integer, primary_key=True, comment="记录唯一编号")

    region = db.Column(
        db.String(128), nullable=False, index=True,
        comment="行政区/方言点名称（取自 xls 文件名）"
    )

    # 源表的两列编号，保留下来便于追溯与人工核对
    seq = db.Column(db.String(16), default="", comment="源表「编号1」条目序号")
    rec_id = db.Column(db.String(64), default="", comment="源表「编号2」录音 ID")

    word = db.Column(db.String(32), default="", index=True, comment="简化字字头")

    # 同 DialectRecord 的约定：零声母统一记 ø
    # sheng 存**归一化后**的声母（送气符统一为 ʰ），sheng_raw 保留源表原始写法，
    # 便于日后审计/回溯（如武冈市原用 ' ʼ 记送气）。
    sheng = db.Column(db.String(32), default="", comment="声母（送气符已归一化为 ʰ，零声母记 ø）")
    sheng_raw = db.Column(db.String(32), default="", comment="源表原始声母写法（审计用）")
    yun = db.Column(db.String(64), default="", comment="韵母")
    diao = db.Column(db.String(16), default="", comment="声调（调值，如 55）")

    # ★ 去重标记：源表里同一个字可能出现多行（多音字/异读），
    #   但偶尔也会有「同字 + 声韵调完全相同」的纯重复行。
    #   is_primary=1 表示该 (region, word, sheng, yun, diao) 组合的首次出现；
    #   is_primary=0 表示后续完全相同的重复行。
    #   原始行全部保留（可追溯），统计时按 is_primary=1 过滤即可。
    is_primary = db.Column(
        db.Integer, default=1, comment="同字同读音是否首次出现：1=是，0=重复行"
    )

    created_at = db.Column(
        db.DateTime, default=datetime.utcnow, comment="导入时间"
    )

    def __repr__(self):
        return f"<DialectIpa {self.region} {self.word}: {self.sheng}{self.yun}{self.diao}>"


# ============================================================================
# 模型四：添加申请记录表（AddRequest）— 第二个数据库
# ============================================================================
class AddRequest(db.Model):
    """
    添加申请模型 — 用户在前台申请"添加"某个字/词条时，申请信息记在这里。

    申请流程（审核通过后才入库）：
      用户提交申请 → 状态 pending（待审核）
      → 管理员审核通过 → 状态 approved，词条由管理员写入展示库(entry)
      → 管理员拒绝     → 状态 rejected，并填写拒绝原因

    与展示库（dialect.db）的关系：
      - 本表存放在独立的数据库文件 dialect_apply.db 中（__bind_key__="apply"）
      - 申请人记录的是展示库 user 表的 id（applicant_id）；
        SQLite 不支持跨文件外键，所以这里不设外键约束，
        查询时由 app.py 用 User.query.get(applicant_id) 反查用户名。
    """

    # __bind_key__ 指定这张表存到哪个数据库文件（对应 config.py 的 SQLALCHEMY_BINDS）
    # 已并入 dialect_index.db（原 dialect_apply.db 退役）
    __tablename__ = "add_request"

    id = db.Column(db.Integer, primary_key=True, comment="申请唯一编号")

    # word：申请添加的词条内容（单字/短语/句子/篇名）
    word = db.Column(
        db.String(512), nullable=False, comment="申请添加的词条内容（单字/短语/句子/篇名）"
    )

    # category：词条类别，四种取值，与展示库一致
    category = db.Column(
        db.String(20), nullable=False,
        comment="词条类别：single_char/phrase/sentence/long_text"
    )

    # 拼音 -> 完整拼音 + 声母、韵母、声调
    pinyin = db.Column(db.String(128), default="", comment="完整拼音（如 wǒ）")
    shengmu = db.Column(db.String(32), default="", comment="声母")
    yunmu = db.Column(db.String(32), default="", comment="韵母")
    shengdiao = db.Column(db.String(8), default="", comment="声调")

    # applicant_id：申请人 id（对应展示库 user 表的 id，跨库不设外键）
    applicant_id = db.Column(db.Integer, comment="申请人 id（对应 user 表）")

    # created_at：申请时间
    created_at = db.Column(db.DateTime, default=datetime.utcnow, comment="申请时间")

    # status：审核状态，三种取值
    # pending（待审核）→ approved（已通过，词条已加入展示库）或 rejected（已拒绝）
    status = db.Column(
        db.String(20), default="pending",
        comment="审核状态：pending/approved/rejected"
    )

    # reject_reason：拒绝原因（仅管理员拒绝时填写，rejected 状态下使用）
    reject_reason = db.Column(
        db.String(500), default="", comment="拒绝原因（管理员拒绝时填写）"
    )

    def __repr__(self):
        return f"<AddRequest {self.word} ({self.status})>"


# ============================================================================
# 模型五：修改申请记录表（ModifyRequest）— 第三个数据库
# ============================================================================
class ModifyRequest(db.Model):
    """
    修改申请模型 — 用户在前台申请"修改"某个已有词条时，申请信息记在这里。

    与添加申请（AddRequest）的区别：
      - AddRequest 是申请"添加"新词条，只填少量字段（word/拼音/类别）；
      - ModifyRequest 是申请"修改"展示库中已存在的词条，
        所以申请表里存的是修改后的【完整词条信息】（含上古音、中古音、
        反切、拼音等全部字段），审核通过后由管理员覆盖写入展示库 entry。

    申请流程（与第二个库一致）：
      用户提交申请 → 状态 pending
      → 管理员审核通过 → 状态 approved，修改应用到展示库 entry
      → 管理员拒绝     → 状态 rejected，并填写拒绝原因

    说明：
      - entry_id 指明要修改展示库中的哪一条词条（对应 entry.id）；
        SQLite 不支持跨文件外键，故不设外键约束，
        审核时用 Entry.query.get(entry_id) 反查原词条做对照。
      - 其余字段与展示库 entry 完全一致，存的是"修改后的目标值"。
    """

    # __bind_key__ 指定这张表存到哪个数据库文件（对应 config.py 的 SQLALCHEMY_BINDS）
    # 已并入 dialect_index.db（原 dialect_modify.db 退役）
    __tablename__ = "modify_request"

    id = db.Column(db.Integer, primary_key=True, comment="申请唯一编号")

    # entry_id：要修改的展示库词条 id（对应 entry 表，跨库不设外键）
    entry_id = db.Column(db.Integer, comment="目标词条 id（对应展示库 entry 表）")

    # word / category：修改后的词条内容与类别
    word = db.Column(
        db.String(512), nullable=False, comment="词条内容（修改后的值）"
    )
    category = db.Column(
        db.String(20), nullable=False,
        comment="词条类别：single_char/phrase/sentence/long_text"
    )

    # 上古音音韵地位 - 2个字段：纽（声纽）、韵（韵部）
    old_niu = db.Column(db.String(32), default="", comment="上古音-纽（声纽）")
    old_yun = db.Column(db.String(32), default="", comment="上古音-韵（韵部）")

    # 中古音音韵地位 - 6个字段：摄、等、呼、调、韵、纽
    mid_she = db.Column(db.String(32), default="", comment="中古音-摄")
    mid_deng = db.Column(db.String(16), default="", comment="中古音-等")
    mid_hu = db.Column(db.String(16), default="", comment="中古音-呼")
    mid_diao = db.Column(db.String(16), default="", comment="中古音-调")
    mid_yun = db.Column(db.String(32), default="", comment="中古音-韵")
    mid_niu = db.Column(db.String(32), default="", comment="中古音-纽")

    # 反切
    fanqie_shang = db.Column(db.String(16), default="", comment="反切上字")
    fanqie_xia = db.Column(db.String(16), default="", comment="反切下字")

    # 拼音 -> 完整拼音 + 声母、韵母、声调
    pinyin = db.Column(db.String(128), default="", comment="完整拼音（如 wǒ）")
    shengmu = db.Column(db.String(32), default="", comment="声母")
    yunmu = db.Column(db.String(32), default="", comment="韵母")
    shengdiao = db.Column(db.String(8), default="", comment="声调")

    # applicant_id：申请人 id（对应展示库 user 表的 id，跨库不设外键）
    applicant_id = db.Column(db.Integer, comment="申请人 id（对应 user 表）")

    # created_at：申请时间
    created_at = db.Column(db.DateTime, default=datetime.utcnow, comment="申请时间")

    # status：审核状态，三种取值
    # pending（待审核）→ approved（已通过，修改已应用到展示库）或 rejected（已拒绝）
    status = db.Column(
        db.String(20), default="pending",
        comment="审核状态：pending/approved/rejected"
    )

    # reject_reason：拒绝原因（仅管理员拒绝时填写，rejected 状态下使用）
    reject_reason = db.Column(
        db.String(500), default="", comment="拒绝原因（管理员拒绝时填写）"
    )

    def __repr__(self):
        return f"<ModifyRequest entry={self.entry_id} -> {self.word} ({self.status})>"


# ============================================================================
# 第四个库：语料贡献者申请（ContributorApply / ContributorVote · dialect_contributor.db）
# ============================================================================
class ContributorApply(db.Model):
    """
    语料贡献者申请模型 — 普通用户申请成为语料贡献人（is_reviewer 0→1）。

    流程：
      1. 普通用户在首页点击"我要成为语料贡献人！"，填写申请原因/个人自述（≥100字）
      2. 申请记入本库（pending），申请人的全部信息（积分、贡献统计、详细信息等）
         发送给所有语料贡献者投票
      3. 语料贡献者投票（同意/拒绝），同意票 ≥ 当前贡献者总数的一半 → approved，
         申请人 is_reviewer 置为 1；全部投完仍未过半 → rejected

    存放于独立数据库文件 dialect_contributor.db（__bind_key__="contributor"）。
    """
    # 已并入 dialect_index.db（原 dialect_contributor.db 退役）
    __tablename__ = "contributor_apply"

    id = db.Column(db.Integer, primary_key=True, comment="申请编号")
    applicant_id = db.Column(db.Integer, comment="申请人 id（对应展示库 user 表）")
    reason = db.Column(db.Text, nullable=False, comment="申请原因/个人自述（≥100字）")
    status = db.Column(
        db.String(20), default="pending",
        comment="审核状态：pending/approved/rejected"
    )
    created_at = db.Column(db.DateTime, default=datetime.utcnow, comment="申请时间")

    # 关联投票记录（同库）
    votes = db.relationship(
        "ContributorVote", backref="apply",
        lazy="dynamic", cascade="all, delete-orphan"
    )

    @property
    def approve_count(self):
        """同意票数"""
        return self.votes.filter_by(vote="approve").count()

    @property
    def reject_count(self):
        """拒绝票数"""
        return self.votes.filter_by(vote="reject").count()

    @property
    def vote_count(self):
        """已投票数"""
        return self.votes.count()

    def __repr__(self):
        return f"<ContributorApply user={self.applicant_id} ({self.status})>"


class ContributorVote(db.Model):
    """
    贡献者投票记录 — 每个语料贡献人对某条申请投一次票。

    唯一约束 (apply_id, voter_id)：同一人不能重复投票。
    """
    # 已并入 dialect_index.db（原 dialect_contributor.db 退役）
    __tablename__ = "contributor_vote"
    __table_args__ = (
        db.UniqueConstraint("apply_id", "voter_id", name="uq_apply_voter"),
    )

    id = db.Column(db.Integer, primary_key=True, comment="投票编号")
    apply_id = db.Column(
        db.Integer, db.ForeignKey("contributor_apply.id"), comment="对应申请 id"
    )
    voter_id = db.Column(db.Integer, comment="投票者 id（语料贡献人）")
    vote = db.Column(db.String(10), comment="approve=同意 / reject=拒绝")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, comment="投票时间")

    def __repr__(self):
        return f"<ContributorVote apply={self.apply_id} voter={self.voter_id} {self.vote}>"


# ============================================================================
# 辅助函数：初始化数据库
# ============================================================================
def init_db(app):
    """
    初始化数据库。
    在 app.py 中，Flask 应用启动时会调用这个函数。

    做的事：
      1. 把 db 对象和 Flask 应用绑定
      2. 创建所有表（如果它们还不存在的话）
      3. 为已存在的表补齐模型里新增的列（SQLite 的 create_all 不会加列）

    注意：这个函数不会覆盖已有的数据，只会创建"缺失"的表。
    """
    db.init_app(app)
    with app.app_context():
        # create_all() 检查所有用 db.Model 定义的类，
        # 把它们映射为数据库表，如果表不存在就创建。
        # 配置了 SQLALCHEMY_BINDS 后，会分别在三个库文件中建表：
        #   dialect.db          → user / entry / dialect_record（展示库）
        #   dialect_apply.db    → add_request（添加申请）
        #   dialect_modify.db   → modify_request（修改申请）
        db.create_all()
        _ensure_missing_columns(app)


def _ensure_missing_columns(app):
    """
    列补齐迁移：模型新增列后，对已存在的 SQLite 表执行 ALTER TABLE ADD COLUMN。

    背景：db.create_all() 只建新表，不会给旧表加列；而项目现在全部数据都在
    dialect_index.db 里，直接改库有风险。这里启动时对比「模型列 ↔ 表现有列」，
    只补缺失的列（幂等，可重复执行；不做任何删除/修改，保证数据安全）。
    """
    from sqlalchemy import inspect as sa_inspect, text

    inspector = sa_inspect(db.engine)
    existing_tables = set(inspector.get_table_names())
    for table in db.metadata.tables.values():
        if table.name not in existing_tables:
            continue
        existing_cols = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing_cols:
                continue
            col_type = column.type.compile(db.engine.dialect)
            db.session.execute(text(
                'ALTER TABLE "%s" ADD COLUMN "%s" %s'
                % (table.name, column.name, col_type)
            ))
            db.session.commit()
            app.logger.info(
                "已为表 %s 补齐新列 %s（%s）",
                table.name, column.name, col_type)
