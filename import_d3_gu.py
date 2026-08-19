# -*- coding: utf-8 -*-
"""
import_d3_gu.py — 导入《D3 古今字音对照手册》到 entry 表

数据源：D3古今字音对照手册-繁体版（已替换）.xls
  - 声母/韵母 列 → 古音声母/韵母（entry.gu_shengmu / gu_yunmu，migrate_v11 新增列）
  - 聲调 1/2/3/4 → 现代调值 55/35/214/51（entry.shengdiao）
  - 反切上字/下字 → entry.fanqie_shang / fanqie_xia
  - 攝/呼/等/調/韻/紐 → entry.mid_she / mid_hu / mid_deng / mid_diao / mid_yun / mid_niu（中古音六项）

匹配规则（用户要求：严格字对应 + 音调对应）：
  1. 表中字（繁体转简体）存在于 entry 且声调映射后一致 → 更新该行（导入古音声韵母 + 中古音六项 + 反切）
  2. 字不存在 或 声调不一致 → 新增 entry 行（补字 + 导入相关信息）
  contributor_id / updated_by = 1（小马）

运行：/d/Anaconda/envs/Dialect/python.exe import_d3_gu.py
"""
import os
import sys
import datetime

import xlrd
from zhconv import convert

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from app import app, db            # noqa: E402
from models import Entry           # noqa: E402

XLS = r"C:/Users/92151/Documents/xwechat_files/wxid_e8918k2mi6gw32_0210/msg/file/2026-08/D3古今字音对照手册-繁体版（已替换）.xls"

# xls 声调 → 现代调值
TONE_MAP = {1.0: "55", 2.0: "35", 3.0: "214", 4.0: "51"}

# ORM 写时间需用 datetime 对象（SQLAlchemy DateTime 不接受字符串）
NOW = datetime.datetime.now()


def read_xls_rows():
    """读取 xls 全部数据行（跳过表头），返回每行 14 个单元格值。"""
    wb = xlrd.open_workbook(XLS)
    sh = wb.sheet_by_index(0)
    rows = []
    for r in range(1, sh.nrows):
        rows.append([sh.cell_value(r, c) for c in range(sh.ncols)])
    return rows


def cell_str(v):
    """单元格转字符串（去首尾空白；None/空返回 ''）。"""
    if v is None:
        return ""
    s = str(v).strip()
    return s if s.lower() != "none" else ""


def main():
    rows = read_xls_rows()
    print(f"xls 数据行数: {len(rows)}")

    with app.app_context():
        # 建索引：word -> {shengdiao: Entry}
        db_map = {}
        for e in Entry.query.all():
            db_map.setdefault(e.word, {})[e.shengdiao] = e

        updated = 0      # 命中更新
        inserted = 0     # 新增行
        skipped = 0      # 跳过（空字/无有效声调）
        new_words = set()

        for v in rows:
            word_orig = cell_str(v[1])
            if not word_orig:
                skipped += 1
                continue
            # 繁体 → 简体（D3 手册为繁体版，entry 存简体）
            word = convert(word_orig, "zh-cn")
            gu_shengmu = cell_str(v[2])   # 声母
            gu_yunmu = cell_str(v[3])     # 韵母
            tone = TONE_MAP.get(v[4])     # 声调映射
            if tone is None:
                skipped += 1
                continue

            # 中古音六项（xls 列序：7攝 8呼 9等 10調 11韻 12紐）
            mid_she = cell_str(v[7])
            mid_hu = cell_str(v[8])
            mid_deng = cell_str(v[9])
            mid_diao = cell_str(v[10])
            mid_yun = cell_str(v[11])
            mid_niu = cell_str(v[12])
            fanqie_shang = cell_str(v[5])  # 反切上字
            fanqie_xia = cell_str(v[6])    # 反切下字

            entry = db_map.get(word, {}).get(tone)
            if entry:
                # 命中：更新古音声韵母 + 中古音六项 + 反切
                entry.gu_shengmu = gu_shengmu
                entry.gu_yunmu = gu_yunmu
                entry.mid_she = mid_she
                entry.mid_hu = mid_hu
                entry.mid_deng = mid_deng
                entry.mid_diao = mid_diao
                entry.mid_yun = mid_yun
                entry.mid_niu = mid_niu
                entry.fanqie_shang = fanqie_shang
                entry.fanqie_xia = fanqie_xia
                entry.updated_by = 1
                entry.updated_at = NOW
                updated += 1
            else:
                # 未命中：新增行（补字 + 导入相关信息）
                # pinyin 不填（NULL）：① 避免 (word,pinyin) 唯一约束对同字多音冲突；
                # ② xls 的声母/韵母是"古音"注音（韵母 y 即 ü 等不规范写法），
                #    不宜用来推导现代拼音。shengdiao 仍按用户要求映射填写。
                e = Entry(
                    word=word,
                    gu_shengmu=gu_shengmu,
                    gu_yunmu=gu_yunmu,
                    shengdiao=tone,
                    mid_she=mid_she,
                    mid_hu=mid_hu,
                    mid_deng=mid_deng,
                    mid_diao=mid_diao,
                    mid_yun=mid_yun,
                    mid_niu=mid_niu,
                    fanqie_shang=fanqie_shang,
                    fanqie_xia=fanqie_xia,
                    pinyin=None,
                    shengmu=None,
                    yunmu=None,
                    contributor_id=1,
                    updated_by=1,
                    created_at=NOW,
                    updated_at=NOW,
                )
                db.session.add(e)
                db_map.setdefault(word, {})[tone] = e  # 防同字同调重复
                inserted += 1
                new_words.add(word)

        db.session.commit()

        total = Entry.query.count()
        print(f"更新命中: {updated} 条")
        print(f"新增行: {inserted} 条（不同新字 {len(new_words)} 个）")
        print(f"跳过: {skipped} 条")
        print(f"entry 总数: {total}")


if __name__ == "__main__":
    main()
