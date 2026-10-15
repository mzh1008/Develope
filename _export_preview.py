# -*- coding: utf-8 -*-
"""导出 dialect_index.db 的 Excel 速览：编号+字+IPA 示例、点位统计、待对齐字清单。"""
import os
import sqlite3

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = "D:/projects/dialect_develop/Develope/"
OUT = os.path.join(BASE, "编号速览_汉语方言索引表示例.xlsx")

con = sqlite3.connect(BASE + "dialect_index.db")
con.row_factory = sqlite3.Row

wb = Workbook()

# ---- Sheet1 编号示例（前 300 行，按编号）----
ws = wb.active
ws.title = "编号示例"
hdr = ["编号", "字", "拼音", "IPA", "方言点", "方言归类", "中古纽", "中古调", "中古韵",
       "摄", "等", "呼", "上古纽", "上古韵", "反切上", "反切下", "音韵地位状态", "录音数"]
ws.append(hdr)
for c in ws[1]:
    c.font = Font(bold=True)
    c.fill = PatternFill("solid", fgColor="F2E8D5")
for r in con.execute(
        "select code, word, pinyin, ipa, region_short, dialect, mid_niu, mid_diao, mid_yun, "
        "mid_she, mid_deng, mid_hu, old_niu, old_yun, fanqie_shang, fanqie_xia, pos_status, "
        "audio_count from entry_index order by code limit 300"):
    ws.append(list(r))
widths = [20, 6, 8, 12, 22, 20, 7, 7, 8, 6, 5, 5, 7, 7, 7, 7, 14, 8]
for i, w in enumerate(widths, start=1):
    ws.column_dimensions[get_column_letter(i)].width = w
ws.freeze_panes = "A2"
warn = PatternFill("solid", fgColor="FCEBEB")
for row in ws.iter_rows(min_row=2):
    if row[15].value and "待对齐" in str(row[15].value):
        for c in row:
            c.fill = warn

# ---- Sheet2 点位统计 ----
ws2 = wb.create_sheet("点位统计")
ws2.append(["地区码", "方言点", "层级", "方言归类", "条目数", "已映射", "多音字待对齐",
            "无中古音数据", "录音条数", "已挂载录音", "有录音条目"])
for c in ws2[1]:
    c.font = Font(bold=True)
    c.fill = PatternFill("solid", fgColor="F2E8D5")
for r in con.execute(
        "select r.code, r.name, r.level, r.dialect, "
        "(select count(*) from entry_index e where e.region_code=r.code), "
        "(select count(*) from entry_index e where e.region_code=r.code and pos_status='已映射'), "
        "(select count(*) from entry_index e where e.region_code=r.code and pos_status='多音字待对齐'), "
        "(select count(*) from entry_index e where e.region_code=r.code and pos_status='无中古音数据'), "
        "(select count(*) from audio_record a where a.region_code=r.code), "
        "(select count(*) from audio_record a where a.region_code=r.code and a.entry_code is not null), "
        "(select count(*) from entry_index e where e.region_code=r.code and e.audio_count>0) "
        "from region r where r.in_ipa=1 order by r.code"):
    ws2.append(list(r))
for i, w in enumerate([12, 40, 8, 22, 9, 9, 13, 13, 10, 11, 11], start=1):
    ws2.column_dimensions[get_column_letter(i)].width = w
ws2.freeze_panes = "A2"

# ---- Sheet3 多音字待对齐清单（按字汇总，供 AI+人工核查）----
ws3 = wb.create_sheet("多音字待对齐")
ws3.append(["字", "涉及条目数", "旧库 entry 行数", "各读音 IPA 示例"])
for c in ws3[1]:
    c.font = Font(bold=True)
    c.fill = PatternFill("solid", fgColor="FCEBEB")
# 旧库 dialect.db 已于 2026-10-14 退役（归档到 _retired_dbs/）；entry 表已并入索引库，
# 这里改连同库的 entry 表，避免再在根目录生成一个空的 dialect.db。
src = sqlite3.connect(BASE + "dialect_index.db")
for r in con.execute(
        "select word, count(*) c from entry_index where pos_status='多音字待对齐' "
        "group by word order by c desc"):
    ipas = [x[0] for x in con.execute(
        "select distinct ipa from entry_index where word=? and pos_status='多音字待对齐' limit 6",
        (r["word"],))]
    n_ent = src.execute("select count(*) from entry where word=?", (r["word"],)).fetchone()[0]
    ws3.append([r["word"], r["c"], n_ent, " ".join(ipas)])
src.close()
ws3.column_dimensions["A"].width = 10
ws3.column_dimensions["B"].width = 11
ws3.column_dimensions["C"].width = 14
ws3.column_dimensions["D"].width = 40
ws3.freeze_panes = "A2"

# ---- Sheet4 词句长篇编码（CI/JU/YU）----
ws3b = wb.create_sheet("词句长篇编码")
ws3b.append(["类别", "编号", "内容", "拼音", "状态"])
for c in ws3b[1]:
    c.font = Font(bold=True)
    c.fill = PatternFill("solid", fgColor="E6F1FB")
for r in con.execute(
        "select category, code, word, pinyin, pos_status from entry_index "
        "where category != 'ZI' order by category, code limit 120"):
    ws3b.append(list(r))
ws3b.column_dimensions["A"].width = 8
ws3b.column_dimensions["B"].width = 22
ws3b.column_dimensions["C"].width = 46
ws3b.column_dimensions["D"].width = 16
ws3b.column_dimensions["E"].width = 14
ws3b.freeze_panes = "A2"

# ---- Sheet5 音频映射（方法统计 + 带录音条目示例 + 纯音频点位）----
ws5 = wb.create_sheet("音频映射")
ws5.append(["映射方法", "录音条数", "说明"])
for c in ws5[1]:
    c.font = Font(bold=True)
    c.fill = PatternFill("solid", fgColor="EAF3DE")
method_desc = {
    "精确": "录音自带 IPA 与条目的 IPA 精确配对",
    "精确(归一化)": "送气符写法差异（如 k' → kʰ）归一化后配对",
    "唯一": "该字在该点位仅一个读音，直接挂载",
    "满射": "多音字多映射：每个候选读音至少分配到一条录音",
    "随机": "多音字多映射：录音数少于读音数，随机分配",
    "按篇名": "长篇语料按篇名 topic 挂到 YU 编号",
    "无映射(纯音频点位)": "该点位无 IPA 转写，无 ZI 条目可挂，仅入 audio_record 库存",
    "无映射(无区域码)": "区域名无法解析为国标码（如方言归类名）",
}
for r in con.execute("select map_method, count(*) from audio_record "
                     "group by map_method order by count(*) desc"):
    ws5.append([r[0], r[1], method_desc.get(r[0], "")])
ws5.column_dimensions["A"].width = 22
ws5.column_dimensions["B"].width = 12
ws5.column_dimensions["C"].width = 64

ws5.append([])
ws5.append(["带录音条目示例"])
ws5.cell(row=ws5.max_row, column=1).font = Font(bold=True)
ws5.append(["编号", "字", "拼音", "IPA", "方言点", "录音文件(主)", "录音数"])
for c in ws5[ws5.max_row]:
    c.font = Font(bold=True)
    c.fill = PatternFill("solid", fgColor="E6F1FB")
for r in con.execute(
        "select code, word, pinyin, ipa, region_short, audio_file, audio_count "
        "from entry_index where audio_count>0 order by code limit 40"):
    ws5.append(list(r))

# 纯音频点位（无 IPA 转写）
ws6 = wb.create_sheet("纯音频点位")
ws6.append(["地区码", "地区名", "录音条数", "说明"])
for c in ws6[1]:
    c.font = Font(bold=True)
    c.fill = PatternFill("solid", fgColor="FCEBEB")
for r in con.execute(
        "select r.code, r.name, (select count(*) from audio_record a "
        "where a.region_code=r.code) n from region r "
        "where r.in_audio=1 and r.in_ipa=0 order by r.code"):
    ws6.append([r["code"], r["name"], r["n"], "有录音但无 IPA 转写，待转写后发 ZI 编号"])
ws6.column_dimensions["A"].width = 12
ws6.column_dimensions["B"].width = 44
ws6.column_dimensions["C"].width = 10
ws6.column_dimensions["D"].width = 46
ws6.freeze_panes = "A2"

# ---- Sheet7 meta 说明 ----
ws4 = wb.create_sheet("说明")
ws4.append(["键", "值"])
for c in ws4[1]:
    c.font = Font(bold=True)
for r in con.execute("select k, v from meta"):
    ws4.append([r[0], r[1]])
ws4.column_dimensions["A"].width = 16
ws4.column_dimensions["B"].width = 110
for row in ws4.iter_rows(min_row=2):
    row[1].alignment = Alignment(wrap_text=True, vertical="top")

wb.save(OUT)
print("已导出:", OUT)
print("  Sheet1 编号示例 300 行；Sheet2 点位统计（含录音）；Sheet3 多音字待对齐；"
      "Sheet4 词句长篇编码；Sheet5 音频映射；Sheet6 纯音频点位；Sheet7 meta 说明")
con.close()
