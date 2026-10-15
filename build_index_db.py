# -*- coding: utf-8 -*-
r"""
build_index_db.py — 构建新索引数据库 dialect_index.db（v5：音频迁移 + IPA↔录音映射）

依据《20261012：编码系统说明.docx》三段式编号：
  词条编号 ZI/CI/JU/YU — 地区编号(GB/T 2260 到县，县以下加两位) — 条目编号(六位流水)

版本沿革：
  v3 拼音回归（仅展示，不当主键）+ 四表导入
  v4 四类词条全覆盖（ZI/CI/JU/YU）
  v5 本次（用户 2026-10-14 要求「将可导入的音频导入进去，多音字多映射行为随机或满射」）：
  · 新增 audio_record 表：dialect_record 165,743 条录音全量迁入（region_name→region_code，
    word 经 target_id 解析），作为录音总库存；
  · IPA↔录音映射：仅「IPA 数据点 ∩ 音频点位」的 3 个点位（邯郸 130400 / 武冈 430581 /
    常德 430700）存在 ZI 条目，可建立映射：
      - 录音行自带 ipa 且精确命中某 ZI 条目的 IPA → 精确映射；
      - ipa 为空或不匹配（多音字多映射）→ 在该 (点位,字) 候选条目中随机映射或满射
        （候选数 M、待映射录音数 R：M=1 唯一；R>=M 满射（每个候选至少一条）；R<M 随机）；
  · 其余 41 个纯音频点位（约 16 万条）无 IPA 转写，entry_code 留空仅入库存——
    这是「可导入」的边界：没有 IPA 就没有 ZI 条目可挂；
  · passage 类 8 条录音按 topic → passage_raw.id → YU-000000-xxxxxx 编号挂到长篇条目；
  · entry_index 补 shengmu/yunmu/shengdiao（普通话拼音派生，供同音字检索）与 audio_count；
  · entry_index.audio_file 填主录音路径（完整录音清单在 audio_record，按 entry_code 可查）。

主表 entry_index：一行 = 一个发音条目，编号+字+拼音+IPA+音韵地位全部内联。
"""
import json
import os
import random
import sqlite3
import sys
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))


def _parse_args():
    """用法：build_index_db.py [--src 外部源库] [目标库]（从外部源库全量重建）。"""
    target, src = "dialect_index.db", "dialect.db"
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--src" and i + 1 < len(args):
            src = args[i + 1]
            i += 2
        else:
            target = args[i]
            i += 1
    return src, target


SRC_NAME, TARGET_NAME = _parse_args()
SRC = os.path.join(BASE, SRC_NAME)
TARGET = os.path.join(BASE, TARGET_NAME)
CODES_JSON = os.path.join(BASE, "region_codes_2260.json")

IPA_SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
ZERO_ONSET = {"ø", "Ø", "∅", "Φ", "\\", ""}

# 拼音去声调（与 models.py 的 strip_tone 相同规则；本脚本独立运行不依赖 Flask）
_TONE_MAP = {
    "ā": "a", "á": "a", "ǎ": "a", "à": "a",
    "ē": "e", "é": "e", "ě": "e", "è": "e",
    "ī": "i", "í": "i", "ǐ": "i", "ì": "i",
    "ō": "o", "ó": "o", "ǒ": "o", "ò": "o",
    "ū": "u", "ú": "u", "ǔ": "u", "ù": "u",
    "ǖ": "ü", "ǘ": "ü", "ǚ": "ü", "ǜ": "ü",
    "ń": "n", "ň": "n", "ḿ": "m",
}
RANDOM_SEED = 20261014          # 随机/满射分配种子，保证同一份源数据重建结果一致


def strip_tone(py):
    return "".join(_TONE_MAP.get(ch, ch) for ch in (py or ""))


def compose_ipa(s, y, d):
    s = (s or "").strip()
    y = (y or "").strip()
    d = (d or "").strip()
    tone = d.translate(IPA_SUP) if d.isdigit() else d
    if s in ZERO_ONSET:
        return y + tone
    return s + y + tone


DDL = """
CREATE TABLE entry_index (
    code         TEXT PRIMARY KEY,
    category     TEXT NOT NULL DEFAULT 'ZI',
    word         TEXT NOT NULL,
    pinyin       TEXT,
    pinyin_no_tone TEXT,
    shengmu      TEXT,
    yunmu        TEXT,
    shengdiao    TEXT,
    ipa          TEXT,
    ipa_sheng    TEXT,
    ipa_yun      TEXT,
    ipa_diao     TEXT,
    region_code  TEXT,
    region_name  TEXT,
    region_short TEXT,
    dialect      TEXT,
    mid_she TEXT, mid_deng TEXT, mid_hu TEXT, mid_diao TEXT, mid_yun TEXT, mid_niu TEXT,
    old_niu TEXT, old_yun TEXT,
    gu_shengmu TEXT, gu_yunmu TEXT,
    fanqie_shang TEXT, fanqie_xia TEXT,
    pos_status   TEXT,
    audio_file   TEXT,
    audio_count  INTEGER DEFAULT 0,
    legacy_entry_id INTEGER,
    seq TEXT, rec_id TEXT, sheng_raw TEXT,
    source TEXT, created_at DATETIME
);
CREATE INDEX idx_ei_region ON entry_index(region_code);
CREATE INDEX idx_ei_category ON entry_index(category);
CREATE INDEX idx_ei_word ON entry_index(word);
CREATE INDEX idx_ei_pinyin ON entry_index(pinyin);
CREATE INDEX idx_ei_pinyin_nt ON entry_index(pinyin_no_tone);
CREATE INDEX idx_ei_ipa ON entry_index(ipa);
CREATE INDEX idx_ei_status ON entry_index(pos_status);
CREATE INDEX idx_ei_smym ON entry_index(shengmu, yunmu);
CREATE TABLE region (
    code TEXT PRIMARY KEY, name TEXT NOT NULL,
    province_code TEXT, province_name TEXT,
    city_code TEXT, county_code TEXT, sub_code TEXT,
    level TEXT, dialect TEXT, type TEXT, short_name TEXT,
    in_ipa INTEGER DEFAULT 0, in_audio INTEGER DEFAULT 0
);
CREATE TABLE phrase_raw (
    id INTEGER PRIMARY KEY, word TEXT NOT NULL,
    pinyin TEXT, pinyin_trans TEXT,
    contributor_id INTEGER, updated_by INTEGER, updated_at DATETIME, created_at DATETIME
);
CREATE TABLE sentence_raw (
    id INTEGER PRIMARY KEY, word TEXT NOT NULL,
    contributor_id INTEGER, updated_by INTEGER, updated_at DATETIME, created_at DATETIME
);
CREATE TABLE passage_raw (
    id INTEGER PRIMARY KEY, topic TEXT NOT NULL, content TEXT NOT NULL,
    contributor_id INTEGER, updated_by INTEGER, updated_at DATETIME, created_at DATETIME
);
CREATE TABLE user (
    id INTEGER PRIMARY KEY,
    username TEXT, account TEXT, password_hash TEXT, phone TEXT, email TEXT, real_name TEXT,
    birth_month TEXT, native_place TEXT, native_place_detail TEXT, occupation TEXT,
    education TEXT, childhood_language TEXT, childhood_caregiver TEXT,
    lived_places TEXT, languages_spoken TEXT, profile_completed INTEGER,
    is_reviewer INTEGER, points INTEGER, created_at DATETIME
);
CREATE TABLE audio_record (
    id           INTEGER PRIMARY KEY,
    category     TEXT NOT NULL,
    region_code  TEXT,
    dialect_region TEXT NOT NULL,
    word         TEXT,
    ipa          TEXT,
    ipa_sheng    TEXT, ipa_yun TEXT, ipa_diao TEXT,
    audio_file   TEXT,
    entry_code   TEXT,
    map_method   TEXT,
    contributor_id INTEGER,
    target_id    INTEGER,
    created_at   DATETIME
);
CREATE INDEX idx_ar_region ON audio_record(region_code);
CREATE INDEX idx_ar_entry ON audio_record(entry_code);
CREATE INDEX idx_ar_word ON audio_record(word);
CREATE INDEX idx_ar_cat ON audio_record(category);
-- 写入侧源表（原 dialect.db / 三个附属库，一并迁入新库，旧库文件即可退役）
CREATE TABLE entry (
    id INTEGER PRIMARY KEY, word TEXT NOT NULL,
    old_niu TEXT, old_yun TEXT,
    mid_she TEXT, mid_deng TEXT, mid_hu TEXT, mid_diao TEXT, mid_yun TEXT, mid_niu TEXT,
    fanqie_shang TEXT, fanqie_xia TEXT,
    pinyin TEXT, pinyin_no_tone TEXT, shengmu TEXT, yunmu TEXT, shengdiao TEXT,
    contributor_id INTEGER, updated_by INTEGER, updated_at DATETIME, created_at DATETIME,
    gu_shengmu TEXT, gu_yunmu TEXT
);
CREATE TABLE dialect_ipa (
    id INTEGER PRIMARY KEY, region TEXT NOT NULL,
    seq TEXT, rec_id TEXT, word TEXT, sheng TEXT, sheng_raw TEXT, yun TEXT, diao TEXT,
    is_primary INTEGER DEFAULT 1, created_at DATETIME
);
CREATE INDEX idx_dipa_region ON dialect_ipa(region);
CREATE INDEX idx_dipa_word ON dialect_ipa(word);
CREATE TABLE add_request (
    id INTEGER PRIMARY KEY, word TEXT NOT NULL, category TEXT NOT NULL,
    pinyin TEXT, shengmu TEXT, yunmu TEXT, shengdiao TEXT,
    applicant_id INTEGER, created_at DATETIME, status TEXT, reject_reason TEXT
);
CREATE TABLE modify_request (
    id INTEGER PRIMARY KEY, entry_id INTEGER, word TEXT NOT NULL, category TEXT NOT NULL,
    old_niu TEXT, old_yun TEXT,
    mid_she TEXT, mid_deng TEXT, mid_hu TEXT, mid_diao TEXT, mid_yun TEXT, mid_niu TEXT,
    fanqie_shang TEXT, fanqie_xia TEXT,
    pinyin TEXT, shengmu TEXT, yunmu TEXT, shengdiao TEXT,
    applicant_id INTEGER, created_at DATETIME, status TEXT, reject_reason TEXT
);
CREATE TABLE contributor_apply (
    id INTEGER PRIMARY KEY, applicant_id INTEGER, reason TEXT NOT NULL,
    status TEXT, created_at DATETIME
);
CREATE TABLE contributor_vote (
    id INTEGER PRIMARY KEY, apply_id INTEGER, voter_id INTEGER, vote TEXT,
    created_at DATETIME, UNIQUE(apply_id, voter_id)
);
CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);
"""

POS_FIELDS = ["mid_she", "mid_deng", "mid_hu", "mid_diao", "mid_yun", "mid_niu",
              "old_niu", "old_yun", "gu_shengmu", "gu_yunmu",
              "fanqie_shang", "fanqie_xia"]

# entry_index 插入列数（DDL 顺序）
EI_COLS = 37


def main():
    # ---- 护栏：源库缺失 / 源=目标 都拒绝 ----
    if os.path.abspath(SRC) == os.path.abspath(TARGET):
        print("⚠️ 源库与目标库相同（%s）——本脚本会先 DROP 全部表再重建，"
              "源即目标会自毁数据。" % os.path.basename(SRC))
        print("   如要在索引库内重建 entry_index，请用："
              "python index_sync.py [地区码|CI|JU|YU]（不带参数=全量）")
        sys.exit(2)
    if not os.path.exists(SRC):
        print("⚠️ 外部源库不存在：%s" % SRC)
        print("   本脚本用于「从外部源库一次性迁移建库」。")
        print("   日常重建索引（源表已在 dialect_index.db 内）请用：python index_sync.py")
        sys.exit(2)

    # 直接在目标库上原地重建：BEGIN IMMEDIATE 先取写锁（失败即原样退出，
    # 不会留下半成品），全部 DDL+DML 在一个事务里，COMMIT 才生效。
    dst = sqlite3.connect(TARGET)
    dst.row_factory = sqlite3.Row                  # 供 migrate_audio 按列名取数
    dst.isolation_level = None                      # 手动事务控制
    try:
        dst.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as e:
        print("⚠️ 目标库被其他程序占用（%s），未做任何修改。" % str(e)[:50])
        print("   请关闭占用 %s 的程序（编辑器/预览/笔记本）后重试。"
              % os.path.basename(TARGET))
        sys.exit(1)
    try:
        for (name,) in dst.execute(
                "select name from sqlite_master where type='table' "
                "and name not like 'sqlite_%'").fetchall():
            dst.execute('DROP TABLE IF EXISTS "%s"' % name)
        for stmt in [s.strip() for s in DDL.split(";") if s.strip()]:
            dst.execute(stmt)
        return _fill(dst)
    except Exception:
        try:
            dst.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        dst.close()
        raise


def _fill(dst):
    # ---- 省名表（region.province_name 用）----
    codes = json.load(open(CODES_JSON, encoding="utf-8"))
    prov_names = sorted({r["name"] for r in codes if r["code"].endswith("0000")},
                        key=len, reverse=True)

    def province_of(region_name):
        for p in prov_names:
            if region_name.startswith(p):
                return p
        return ""

    # ---- region 表 ----
    rmap = json.load(open(os.path.join(BASE, "region_map.json"), encoding="utf-8"))
    dst.executemany(
        "insert into region values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(r["code"], r["name"], r["province_code"], province_of(r["name"]),
          r["city_code"], r["county_code"], r["sub_code"], r["level"], r["dialect"],
          r["type"], r["short_name"], int(r["in_ipa"]), int(r["in_audio"])) for r in rmap])
    dst.execute(
        "insert into region values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("000000", "普通话（国家通用语言）", "00", "普通话", "", "", "", "virtual",
         "普通话", "普通话", "普通话", 0, 0))
    region_by_name = {r["name"]: r for r in rmap}

    # ---- 源数据 ----
    src = sqlite3.connect(SRC)
    src.row_factory = sqlite3.Row
    entries = src.execute("select * from entry order by id").fetchall()
    entries_by_word = {}
    for e in entries:
        entries_by_word.setdefault(e["word"], []).append(e)
    entry_by_id = {e["id"]: e for e in entries}
    ipa_rows = src.execute(
        "select * from dialect_ipa where is_primary=1 "
        "order by region, word, sheng, yun, diao").fetchall()

    # ---- entry_index：编号 + 拼音 + IPA + 音韵地位内联 ----
    rows = []
    seq_by_region = {}
    stat = {"已映射": 0, "多音字待对齐": 0, "无中古音数据": 0}
    n_pinyin = 0
    for r in ipa_rows:
        reg = region_by_name.get(r["region"])
        if not reg:
            continue
        rc = reg["code"]
        seq_by_region[rc] = seq_by_region.get(rc, 0) + 1
        code = "ZI-%s-%06d" % (rc, seq_by_region[rc])

        ents = entries_by_word.get(r["word"], [])
        target, status = None, "无中古音数据"
        if len(ents) == 1:
            target = ents[0]
            status = "已映射" if (target["mid_niu"] or "") else "无中古音数据"
        elif len(ents) > 1:
            with_pos = [e for e in ents if (e["mid_niu"] or "")]
            if len(with_pos) == 1:
                target = with_pos[0]
                status = "已映射"
            else:
                status = "多音字待对齐"
        stat[status] += 1

        pinyin = (target["pinyin"] or "") if target is not None else ""
        if pinyin:
            n_pinyin += 1
        pos = {f: (target[f] if target is not None else "") for f in POS_FIELDS}
        rows.append((
            code, "ZI", r["word"], pinyin, strip_tone(pinyin),
            (target["shengmu"] or "") if target is not None else "",
            (target["yunmu"] or "") if target is not None else "",
            (target["shengdiao"] or "") if target is not None else "",
            compose_ipa(r["sheng"], r["yun"], r["diao"]),
            r["sheng"], r["yun"], r["diao"],
            rc, r["region"], reg["short_name"], reg["dialect"],
            *[pos[f] for f in POS_FIELDS],
            status, None, 0,
            target["id"] if target is not None else None,
            r["seq"], r["rec_id"], r["sheng_raw"],
            "dialect_ipa", datetime.now(timezone.utc).isoformat()))

    dst.executemany("insert into entry_index values (%s)" % ",".join(["?"] * EI_COLS), rows)

    # ---- CI/JU/YU：词/句/长篇语料编码（尚无方言读音数据，按普通话点位 000000 发放）----
    # 规则：与 ZI 同一套三段式；地区段暂用普通话虚拟点位，待某语料录入方言读音后，
    # 再按对应方言点补发新编号（如 CI-422827-xxxxxx），本条普通话编码保留。
    # YU（长篇语料）：word 存篇名 topic（作为唯一映射键），content 不内联——
    # 详情页按 topic 到 passage_raw 表查找篇章内容（用户 2026-10-14 定）。
    now = datetime.now(timezone.utc).isoformat()
    corpus_rows = []
    for cat, table, cols, get_word in [
            ("CI", "phrase_raw", "id, word, pinyin", lambda row: row["word"]),
            ("JU", "sentence_raw", "id, word", lambda row: row["word"]),
            ("YU", "passage_raw", "id, topic", lambda row: row["topic"])]:
        data = src.execute("select %s from %s order by id" % (cols, table)).fetchall()
        for i, row in enumerate(data, start=1):
            code = "%s-000000-%06d" % (cat, i)
            pinyin = (row["pinyin"] or "") if cat == "CI" else ""
            corpus_rows.append((
                code, cat, get_word(row), pinyin, strip_tone(pinyin),
                "", "", "",
                None, "", "", "",
                "000000", "普通话（国家通用语言）", "普通话", "普通话",
                *["" for _ in POS_FIELDS],
                "待录方言读音", None, 0,
                row["id"], "", "", "", table, now))
    dst.executemany("insert into entry_index values (%s)" % ",".join(["?"] * EI_COLS), corpus_rows)

    # ---- 导入词表 / 句表 / 长篇语料表 / user（原样，id 保留）----
    def copy_table(name, cols):
        data = src.execute("select %s from %s order by id" % (",".join(cols), name)).fetchall()
        dst.executemany(
            "insert into %s values (%s)" % (name, ",".join(["?"] * len(cols))),
            [tuple(row) for row in data])
        return len(data)

    n_phrase = copy_table("phrase_raw", ["id", "word", "pinyin", "pinyin_trans",
                                         "contributor_id", "updated_by", "updated_at", "created_at"])
    n_sentence = copy_table("sentence_raw", ["id", "word", "contributor_id",
                                             "updated_by", "updated_at", "created_at"])
    n_passage = copy_table("passage_raw", ["id", "topic", "content", "contributor_id",
                                           "updated_by", "updated_at", "created_at"])
    n_user = copy_table("user", ["id", "username", "account", "password_hash", "phone",
                                 "email", "real_name", "birth_month", "native_place",
                                 "native_place_detail", "occupation", "education",
                                 "childhood_language", "childhood_caregiver", "lived_places",
                                 "languages_spoken", "profile_completed", "is_reviewer",
                                 "points", "created_at"])
    # 写入侧源表（原 dialect.db）
    n_entry = copy_table("entry", ["id", "word", "old_niu", "old_yun", "mid_she", "mid_deng",
                                   "mid_hu", "mid_diao", "mid_yun", "mid_niu", "fanqie_shang",
                                   "fanqie_xia", "pinyin", "pinyin_no_tone", "shengmu", "yunmu",
                                   "shengdiao", "contributor_id", "updated_by", "updated_at",
                                   "created_at", "gu_shengmu", "gu_yunmu"])
    n_dipa = copy_table("dialect_ipa", ["id", "region", "seq", "rec_id", "word", "sheng",
                                        "sheng_raw", "yun", "diao", "is_primary", "created_at"])

    # 三个附属库的四张表 → 新库（旧库文件即可退役）
    def copy_aux(dbname, table, cols):
        if not os.path.exists(os.path.join(BASE, dbname)):
            print("  (跳过 %s：文件不存在)" % dbname)
            return 0
        con = sqlite3.connect(os.path.join(BASE, dbname))
        con.row_factory = sqlite3.Row
        data = con.execute("select %s from %s order by id" % (",".join(cols), table)).fetchall()
        con.close()
        dst.executemany(
            "insert into %s values (%s)" % (table, ",".join(["?"] * len(cols))),
            [tuple(row) for row in data])
        return len(data)

    n_addreq = copy_aux("dialect_apply.db", "add_request",
                        ["id", "word", "category", "pinyin", "shengmu", "yunmu", "shengdiao",
                         "applicant_id", "created_at", "status", "reject_reason"])
    n_modreq = copy_aux("dialect_modify.db", "modify_request",
                        ["id", "entry_id", "word", "category", "old_niu", "old_yun", "mid_she",
                         "mid_deng", "mid_hu", "mid_diao", "mid_yun", "mid_niu", "fanqie_shang",
                         "fanqie_xia", "pinyin", "shengmu", "yunmu", "shengdiao", "applicant_id",
                         "created_at", "status", "reject_reason"])
    n_capply = copy_aux("dialect_contributor.db", "contributor_apply",
                        ["id", "applicant_id", "reason", "status", "created_at"])
    n_cvote = copy_aux("dialect_contributor.db", "contributor_vote",
                       ["id", "apply_id", "voter_id", "vote", "created_at"])

    # =====================================================================
    # 音频迁移：dialect_record → audio_record + IPA↔录音映射
    # =====================================================================
    audio_stat = migrate_audio(dst, src, region_by_name)

    src.close()

    # ---- meta ----
    cat_stat = {}
    for r in dst.execute("select category, count(*) from entry_index group by category"):
        cat_stat[r[0]] = r[1]
    dst.executemany("insert into meta values (?,?)", [
        ("db_name", "dialect_index.db"),
        ("version", "v5 音频迁移+IPA↔录音映射"),
        ("spec", "20261012：编码系统说明.docx"),
        ("code_format", "词条编号(ZI单字/CI短语/JU句子/YU长篇)-地区编号(GB/T 2260-2007 到县级；县以下加两位词序码)-条目编号(六位流水)，一流水=一个条目在一个方言点的一个读音"),
        ("main_table", "entry_index：一行=一个条目（category 区分 ZI/CI/JU/YU）；ZI 行含 IPA+音韵地位，CI/JU/YU 行暂为普通话文本"),
        ("corpus_codes", "CI/JU/YU 暂按普通话虚拟点位 000000 发放：CI %d 条 / JU %d 条 / YU %d 条；录入方言读音后按对应点位补发新编号" %
         (cat_stat.get("CI", 0), cat_stat.get("JU", 0), cat_stat.get("YU", 0))),
        ("yu_content", "长篇语料(YU)：word 存篇名 topic 作为唯一映射键，content 不内联；详情页按 topic 到 passage_raw 查找篇章内容"),
        ("pinyin", "现代汉语拼音回归为展示列（不再作为 ID 主键）；shengmu/yunmu/shengdiao 为拼音派生列（供同音字检索）；pinyin_no_tone 为去调形式"),
        ("pos_status", "已映射 %d / 多音字待对齐 %d（AI 对应+人工核查）/ 无中古音数据 %d" %
         (stat["已映射"], stat["多音字待对齐"], stat["无中古音数据"])),
        ("pinyin_filled", "%d / %d 行有拼音" % (n_pinyin, len(rows))),
        ("imported_tables", "phrase_raw %d / sentence_raw %d / passage_raw %d / user %d（自 dialect.db 原样导入，id 保留）" %
         (n_phrase, n_sentence, n_passage, n_user)),
        ("write_side_tables", "写入侧源表一并迁入新库（旧库文件退役）：entry %d / dialect_ipa %d；附属库四表 add_request %d / modify_request %d / contributor_apply %d / contributor_vote %d" %
         (n_entry, n_dipa, n_addreq, n_modreq, n_capply, n_cvote)),
        ("architecture", "entry_index = 由 entry(音韵地位) + dialect_ipa(记音) 派生的只读索引（编号+IPA+音韵地位内联）；entry/dialect_ipa 为写入侧源表。写入后需 resync 索引（index_sync.py）"),
        ("audio", "audio_record 表：dialect_record 全量迁入 %d 条（single_char %d / passage %d）；映射方法分布 %s；entry_index.audio_file 为主录音，audio_count 为录音数" %
         (audio_stat["total"], audio_stat["single_char"], audio_stat["passage"],
          json.dumps(audio_stat["methods"], ensure_ascii=False))),
        ("audio_mapping", "仅 IPA 点位∩音频点位的 3 个点位（邯郸130400/武冈430581/常德430700）可映射：行自带 ipa 精确命中→精确；ipa 空或不匹配（多音字多映射）→随机或满射（M=1 唯一；R>=M 满射；R<M 随机；种子 %d）；其余 41 个纯音频点位无 IPA 转写，entry_code 留空仅入库存" % RANDOM_SEED),
        ("region_source", "GB/T 2260—2007（2260-2007-gbt-cd-300.pdf 解析）；2007 后改名别名回查"),
        ("ipa_source", "dialect.db: dialect_ipa (is_primary=1)，零声母记 ø"),
        ("mandarin", "普通话为虚拟点位 region.code=000000，发音条目待拼音→IPA 规则确定后灌入"),
        ("note", "word=□ 为调查字表‘有音无字’条目（源表如此，149 行）"),
        ("built_at", datetime.now(timezone.utc).isoformat()),
    ])

    # ---- 汇总 ----
    cat_rows = dst.execute(
        "select category, count(*) from entry_index group by category order by category").fetchall()
    print("entry_index 各类条目数:", dict(cat_rows))
    print("  其中 ZI 与源对账 %d vs %d" % (
        dict(cat_rows).get("ZI", 0), len(ipa_rows)))
    for k, v in stat.items():
        print("  pos_status=%-12s %d" % (k, v))
    print("  有拼音行: %d" % n_pinyin)
    print("导入: phrase_raw %d / sentence_raw %d / passage_raw %d / user %d"
          % (n_phrase, n_sentence, n_passage, n_user))
    print("写入侧源表: entry %d / dialect_ipa %d" % (n_entry, n_dipa))
    print("附属库四表: add_request %d / modify_request %d / contributor_apply %d / contributor_vote %d"
          % (n_addreq, n_modreq, n_capply, n_cvote))
    print("region: %d 行（含普通话虚拟点位）" % dst.execute("select count(*) from region").fetchone()[0])
    print("\n音频迁移: 共 %d 条（single_char %d / passage %d）"
          % (audio_stat["total"], audio_stat["single_char"], audio_stat["passage"]))
    print("  映射方法分布:", audio_stat["methods"])
    print("  已挂到 ZI/YU 条目的录音: %d 条；纯库存(无 ZI 条目): %d 条"
          % (audio_stat["mapped"], audio_stat["unmapped"]))
    print("  有录音的 ZI 条目: %d 个；YU 条目: %d 个"
          % (audio_stat["zi_with_audio"], audio_stat["yu_with_audio"]))
    print("\n词/句/长篇编码示例:")
    for row in dst.execute(
            "select code, category, word, pinyin, pos_status from entry_index "
            "where category != 'ZI' order by category, code limit 8"):
        print("  %s | %s | %s | %s | %s" % tuple(row))
    print("\n编号示例（来凤县，含拼音）:")
    for row in dst.execute(
            "select code, word, pinyin, ipa, mid_niu, mid_diao, pos_status from entry_index "
            "where region_code='422827' order by code limit 6"):
        print("  %s | %s | %s | %s | %s%s | %s" % tuple(row))
    print("\n多音字「和」（恩施市，拼音待对齐后补）:")
    for row in dst.execute(
            "select code, word, pinyin, ipa, pos_status from entry_index "
            "where region_code='422801' and word='和' order by code"):
        print("  %s | %s | %s | %s | %s" % tuple(row))
    print("\n常德市带录音条目示例:")
    for row in dst.execute(
            "select code, word, ipa, audio_file, audio_count from entry_index "
            "where region_code='430700' and audio_count > 0 order by code limit 6"):
        print("  %s | %s | %s | %s | x%d" % tuple(row))
    dst.execute("COMMIT")
    dst.close()
    print("\n已写入:", TARGET, "（事务式原地重建，无暂存文件）")


def migrate_audio(dst, src, region_by_name):
    """dialect_record → audio_record，并建立 IPA↔录音映射回填 entry_index。"""
    rng = random.Random(RANDOM_SEED)
    entry_by_id = {e["id"]: e for e in src.execute("select * from entry")}
    zi_by_rw = {}
    ipa2code = {}
    for r in dst.execute(
            "select code, region_code, word, ipa from entry_index where category='ZI'"):
        zi_by_rw.setdefault((r["region_code"], r["word"]), []).append(r["code"])
        ipa2code[(r["region_code"], r["word"], r["ipa"] or "")] = r["code"]
    for k in zi_by_rw:
        zi_by_rw[k].sort()

    # ---- YU 条目索引：passage topic → code ----
    yu_by_topic = {}
    for r in dst.execute(
            "select code, word, legacy_entry_id from entry_index where category='YU'"):
        yu_by_topic[r["word"]] = r["code"]

    # ---- 逐行迁移 ----
    recs = src.execute("select * from dialect_record order by id").fetchall()
    out_rows = []                 # audio_record 插入行
    row_by_id = {}                # rec_id → 行对象（可变，回填映射用）
    pending = {}                  # (region_code, word) → [(rec_id, audio_file)] 待随机/满射
    stat = {"total": len(recs), "single_char": 0, "passage": 0,
            "mapped": 0, "unmapped": 0, "zi_with_audio": 0, "yu_with_audio": 0,
            "methods": {}}

    for rec in recs:
        cat = rec["category"]
        stat["single_char" if cat == "single_char" else "passage"] += 1
        region_name = rec["dialect_region"] or ""
        reg = region_by_name.get(region_name)
        rc = reg["code"] if reg else None
        word = None
        entry_code = None
        method = None

        if cat == "single_char":
            ent = entry_by_id.get(rec["target_id"])
            word = ent["word"] if ent else None
            if rc and word and (rc, word) in zi_by_rw:
                ipa = (rec["ipa"] or "").strip()
                if ipa and (rc, word, ipa) in ipa2code:
                    entry_code = ipa2code[(rc, word, ipa)]
                    method = "精确"
                else:
                    # 归一化重试：送气符 k' → kʰ（武冈市等旧写法）
                    if ipa:
                        norm = ipa.replace("'", "ʰ")
                        if (rc, word, norm) in ipa2code:
                            entry_code = ipa2code[(rc, word, norm)]
                            method = "精确(归一化)"
                    if entry_code is None:
                        pending.setdefault((rc, word), []).append(
                            (rec["id"], rec["audio_file"]))
                        method = None       # 暂记，随机/满射后回填
            else:
                method = "无映射(纯音频点位)" if (rc and word) else "无映射(无区域码)"
        else:  # passage
            topic = None
            row = src.execute("select topic from passage_raw where id=?", (rec["target_id"],)).fetchone()
            if row:
                topic = row["topic"]
            word = topic
            if topic and topic in yu_by_topic:
                entry_code = yu_by_topic[topic]
                method = "按篇名"

        out_rows.append([
            rec["id"], cat, rc, region_name, word,
            rec["ipa"] or "", rec["ipa_sheng"] or "", rec["ipa_yun"] or "",
            rec["ipa_diao"] or "", rec["audio_file"] or "",
            entry_code, method, rec["contributor_id"], rec["target_id"], rec["created_at"]])
        row_by_id[rec["id"]] = out_rows[-1]
        if entry_code:
            stat["mapped"] += 1
        else:
            stat["unmapped"] += 1

    # ---- 随机映射 / 满射：处理多音字多映射的待定录音 ----
    for (rc, word), items in pending.items():
        candidates = zi_by_rw[(rc, word)]
        M = len(candidates)
        R = len(items)
        rng.shuffle(items)
        if M == 1:
            for rid, _f in items:
                row_by_id[rid][10] = candidates[0]
                row_by_id[rid][11] = "唯一"
        elif R >= M:
            # 满射：先保证每个候选至少一条，其余随机
            for i, (rid, _f) in enumerate(items):
                row_by_id[rid][10] = (candidates[i] if i < M
                                      else candidates[rng.randrange(M)])
                row_by_id[rid][11] = "满射"
        else:
            for rid, _f in items:
                row_by_id[rid][10] = candidates[rng.randrange(M)]
                row_by_id[rid][11] = "随机"
        stat["mapped"] += R
        stat["unmapped"] -= R

    # ---- 映射方法分布（按行最终状态统一统计）----
    for row in out_rows:
        m = row[11] or "(待定)"
        stat["methods"][m] = stat["methods"].get(m, 0) + 1

    dst.executemany(
        "insert into audio_record values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", out_rows)

    # ---- 回填 entry_index.audio_file / audio_count ----
    first_file = {}
    count = {}
    for row in out_rows:
        ec, af = row[10], row[9]
        if not ec or not af:
            continue
        count[ec] = count.get(ec, 0) + 1
        if ec not in first_file or af < first_file[ec]:
            first_file[ec] = af
    dst.executemany(
        "update entry_index set audio_file=?, audio_count=? where code=?",
        [(f, count[c], c) for c, f in first_file.items()])
    stat["zi_with_audio"] = sum(
        1 for c in first_file if c.startswith("ZI-"))
    stat["yu_with_audio"] = sum(
        1 for c in first_file if c.startswith("YU-"))
    return stat


def entry_by_id_get(src, tid):
    row = src.execute("select * from entry where id=?", (tid,)).fetchone()
    return row


if __name__ == "__main__":
    main()
