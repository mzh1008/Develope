# -*- coding: utf-8 -*-
"""dialect_index.db v5 验证：条目对账 + 四类编号 + 音频迁移与映射。"""
import os
import re
import sqlite3
import random

BASE = "D:/projects/dialect_develop/Develope"
idx = sqlite3.connect(os.path.join(BASE, "dialect_index.db"))
idx.row_factory = sqlite3.Row
# 对账源：索引库内的写入侧源表（entry / dialect_ipa / phrase_raw ...）。
# 2026-10-14 起旧库 dialect.db 已退役，校验改为自包含（同库第三方连接）。
src = sqlite3.connect(os.path.join(BASE, "dialect_index.db"))
src.row_factory = sqlite3.Row

# 迁移基线（旧库 dialect_record 实测行数），用于音频迁移回归校验
AUDIO_BASELINE = 165743

ok = True


def check(name, cond, detail=""):
    global ok
    print("  [%s] %s%s" % ("PASS" if cond else "FAIL", name, (" — " + detail) if detail else ""))
    if not cond:
        ok = False


print("===== 1. 条目与源对账 =====")
n_zi = idx.execute("select count(*) from entry_index where category='ZI'").fetchone()[0]
n_src = src.execute("select count(*) from dialect_ipa where is_primary=1").fetchone()[0]
check("ZI 条目数 = dialect_ipa is_primary 行数", n_zi == n_src, "%d vs %d" % (n_zi, n_src))
for cat, tbl in [("CI", "phrase_raw"), ("JU", "sentence_raw"), ("YU", "passage_raw")]:
    n_a = idx.execute("select count(*) from entry_index where category=?", (cat,)).fetchone()[0]
    n_b = src.execute("select count(*) from %s" % tbl).fetchone()[0]
    check("%s 条目数 = %s 行数" % (cat, tbl), n_a == n_b, "%d vs %d" % (n_a, n_b))

print("\n===== 2. 编号唯一性 / 格式 / 流水连续 =====")
n_all = idx.execute("select count(*) from entry_index").fetchone()[0]
n_code = idx.execute("select count(distinct code) from entry_index").fetchone()[0]
check("编号全局唯一", n_all == n_code, "%d 行 / %d 个编号" % (n_all, n_code))
bad_fmt = idx.execute(r"select count(*) from entry_index where code not glob "
                      r"'[A-Z][A-Z]-[0-9]*-[0-9][0-9][0-9][0-9][0-9][0-9]'").fetchone()[0]
check("编号格式合规", bad_fmt == 0, "不合规 %d 条" % bad_fmt)
for cat in ["CI", "JU", "YU"]:
    rows = idx.execute("select code from entry_index where category=?", (cat,)).fetchall()
    seqs = sorted(int(r["code"].rsplit("-", 1)[1]) for r in rows)
    cont = seqs == list(range(1, len(seqs) + 1))
    check("%s 流水连续" % cat, cont, "%d 条" % len(seqs))
    wrong = sum(1 for r in rows if r["code"].split("-")[1] != "000000")
    check("%s 地区段均为 000000" % cat, wrong == 0, "异常 %d 条" % wrong)
# ZI 流水按点位分段连续（每个点位从 000001 起）
zi_by_reg = idx.execute("select region_code, code from entry_index "
                        "where category='ZI'").fetchall()
regs = {}
for r in zi_by_reg:
    regs.setdefault(r["region_code"], []).append(int(r["code"].rsplit("-", 1)[1]))
bad_reg = [rc for rc, seqs in regs.items() if sorted(seqs) != list(range(1, len(seqs) + 1))]
check("ZI 流水按点位连续（%d 个点位）" % len(regs), not bad_reg, "异常点位: %s" % bad_reg[:5])

print("\n===== 3. region 与外键 =====")
n_reg = idx.execute("select count(*) from region").fetchone()[0]
check("region 95 行（94 点位 + 普通话）", n_reg == 95, str(n_reg))
orphan = idx.execute("select count(*) from entry_index e where not exists "
                     "(select 1 from region r where r.code = e.region_code)").fetchone()[0]
check("entry_index.region_code 全部有 region 行", orphan == 0, "孤立 %d 条" % orphan)

print("\n===== 4. 音频迁移对账 =====")
n_ar = idx.execute("select count(*) from audio_record").fetchone()[0]
check("audio_record 行数 = 迁移基线", n_ar == AUDIO_BASELINE, "%d vs %d" % (n_ar, AUDIO_BASELINE))
n_sc = idx.execute("select count(*) from audio_record where category='single_char'").fetchone()[0]
check("single_char 对账", n_sc == AUDIO_BASELINE - 8, str(n_sc))
n_pg = idx.execute("select count(*) from audio_record where category='passage'").fetchone()[0]
check("passage 对账", n_pg == 8, str(n_pg))
# id 唯一（主键天然唯一，双保险）
id_bad = idx.execute("select count(*) from audio_record").fetchone()[0] - \
    idx.execute("select count(distinct id) from audio_record").fetchone()[0]
check("audio_record.id 唯一", id_bad == 0, "重复 %d 条" % id_bad)
# entry_code 必须指向真实条目
bad_ec = idx.execute("select count(*) from audio_record a where a.entry_code is not null "
                     "and not exists (select 1 from entry_index e where e.code=a.entry_code)"
                     ).fetchone()[0]
check("audio_record.entry_code 全部指向真实条目", bad_ec == 0, "悬空 %d 条" % bad_ec)

print("\n===== 5. 录音文件存在性（抽查已映射 2000 条）=====")
sample = idx.execute("select audio_file from audio_record where audio_file != '' "
                     "order by random() limit 2000").fetchall()
missing = [r["audio_file"] for r in sample
           if not os.path.exists(os.path.join(BASE, r["audio_file"].replace("/", os.sep)))]
check("录音文件全部存在于磁盘", len(missing) == 0, "缺失 %d 个" % len(missing))

print("\n===== 6. entry_index.audio_count 与 audio_record 一致 =====")
bad_cnt = idx.execute("""
    select count(*) from entry_index e where e.audio_count !=
    (select count(*) from audio_record a where a.entry_code = e.code)""").fetchone()[0]
check("audio_count 逐条一致", bad_cnt == 0, "不一致 %d 条" % bad_cnt)
n_with = idx.execute("select count(*) from entry_index where audio_count > 0").fetchone()[0]
print("     有录音条目: %d 个（ZI %d / YU %d）" % (
    n_with,
    idx.execute("select count(*) from entry_index where audio_count>0 and category='ZI'").fetchone()[0],
    idx.execute("select count(*) from entry_index where audio_count>0 and category='YU'").fetchone()[0]))

print("\n===== 7. 映射方法正确性 =====")
methods = dict(idx.execute("select map_method, count(*) from audio_record "
                           "group by map_method").fetchall())
print("     方法分布:", methods)
# 7a. 精确映射：录音 ipa 必须等于条目 ipa；精确(归一化) 允许送气符写法差异
bad_exact = idx.execute("""
    select count(*) from audio_record a join entry_index e on e.code = a.entry_code
    where a.map_method = '精确' and a.ipa != e.ipa""").fetchone()[0]
check("精确映射的录音 IPA = 条目 IPA", bad_exact == 0, "不符 %d 条" % bad_exact)
bad_norm = idx.execute("""
    select count(*) from audio_record a join entry_index e on e.code = a.entry_code
    where a.map_method = '精确(归一化)'
      and replace(a.ipa, '''', 'ʰ') != e.ipa""").fetchone()[0]
check("精确(归一化)映射去送气符差异后一致", bad_norm == 0, "不符 %d 条" % bad_norm)
# 7b. 唯一/满射/随机：录音必须挂在该 (点位,字) 的某个条目上
bad_scope = idx.execute("""
    select count(*) from audio_record a join entry_index e on e.code = a.entry_code
    where a.map_method in ('唯一','满射','随机')
      and not exists (select 1 from entry_index e2
                      where e2.region_code = e.region_code
                        and e2.word = e.word and e2.category = 'ZI')""").fetchone()[0]
check("随机/满射录音挂在同点同字的条目上", bad_scope == 0, "越界 %d 条" % bad_scope)
# 7c. 满射验证：每个满射组的每个候选条目至少一条录音
surj_groups = idx.execute("""
    select a.region_code, e.word w, count(distinct e.code) nc, count(*) nr
    from audio_record a join entry_index e on e.code = a.entry_code
    where a.map_method = '满射' group by a.region_code, e.word""").fetchall()
bad_surj = 0
for g in surj_groups:
    n_cand = idx.execute("select count(*) from entry_index where region_code=? and word=? "
                         "and category='ZI'", (g["region_code"], g["w"])).fetchone()[0]
    if g["nc"] < n_cand:
        bad_surj += 1
check("满射组每个候选读音都有录音", bad_surj == 0, "未覆盖 %d 组" % bad_surj)
print("     满射组: %d 组（例: %s）" % (len(surj_groups),
      [(g["region_code"], g["w"], g["nc"], g["nr"]) for g in surj_groups[:4]]))
# 7d. 无映射的录音不得挂 entry_code
bad_unmapped = idx.execute("select count(*) from audio_record "
                           "where map_method like '无映射%' and entry_code is not null").fetchone()[0]
check("无映射录音不挂条目", bad_unmapped == 0, "违规 %d 条" % bad_unmapped)
n_unmapped = idx.execute("select count(*) from audio_record "
                         "where map_method like '无映射%'").fetchone()[0]
print("     无映射（纯音频点位/无区域码）: %d 条" % n_unmapped)

print("\n===== 8. YU 按篇名映射 =====")
yu_map = idx.execute("""
    select a.dialect_region, a.word, e.code from audio_record a
    join entry_index e on e.code = a.entry_code
    where a.category='passage'""").fetchall()
check("8 条篇章录音全部挂到 YU 条目", len(yu_map) == 8, str(len(yu_map)))
for r in yu_map[:3]:
    print("     %s | %s → %s" % (r["dialect_region"], r["word"], r["code"]))

print("\n===== 9. 音韵地位与拼音抽查 =====")
r = random.Random(7)
bad_pos = 0
for _ in range(300):
    row = idx.execute("select * from entry_index where category='ZI' "
                      "order by random() limit 1").fetchone()
    if not row["legacy_entry_id"]:
        continue
    e = src.execute("select * from entry where id=?", (row["legacy_entry_id"],)).fetchone()
    if e and e["mid_niu"] and row["mid_niu"] != e["mid_niu"]:
        bad_pos += 1
check("随机 300 行音韵地位与旧库一致", bad_pos == 0, "不一致 %d 行" % bad_pos)
bad_py = 0
for _ in range(300):
    row = idx.execute("select pinyin, pinyin_no_tone from entry_index "
                      "where category='ZI' and pinyin != '' order by random() limit 1").fetchone()
    if row["pinyin"] and not row["pinyin_no_tone"]:
        bad_py += 1
check("随机 300 行去调拼音非空", bad_py == 0, "空 %d 行" % bad_py)

print("\n===== 10. 抽样溯源（ZI → 源行逐字段）=====")
bad_src = 0
for _ in range(200):
    row = idx.execute("select * from entry_index where category='ZI' "
                      "order by random() limit 1").fetchone()
    hit = src.execute("select * from dialect_ipa where region=? and word=? and seq=? "
                      "and rec_id=?", (row["region_name"], row["word"],
                                       row["seq"], row["rec_id"])).fetchone()
    if not hit:
        bad_src += 1
check("随机 200 行可回到 dialect_ipa 源行", bad_src == 0, "失败 %d 行" % bad_src)

print("\n===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
idx.close()
src.close()
