# -*- coding: utf-8 -*-
r"""
parse_2260.py — 从 GB/T 2260—2007（PDF）解析全国行政区划代码表，输出 JSON。

用法：
  python parse_2260.py                # 解析并输出 region_codes_2260.json
  python parse_2260.py --check        # 额外打印与我们数据 region 名的匹配结果

来源 PDF：C:/Users/92151/Documents/xwechat_files/wxid_e8918k2mi6gw32_0210/msg/file/2026-10/2260-2007-gbt-cd-300.pdf
行格式：`名称 罗马字母拼写 数字码 [字母码]`，缩进行为实际区划，非缩行为汇总（市辖区/县）。
"""
import json
import os
import re
import sys

PDF = r"C:/Users/92151/Documents/xwechat_files/wxid_e8918k2mi6gw32_0210/msg/file/2026-10/2260-2007-gbt-cd-300.pdf"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "region_codes_2260.json")

ROW_RE = re.compile(r"([^\s]+?)\s+([A-Za-z][A-Za-z\s’'()üÜáéíóúàèìòùâêîôûāēīōūǖ]*?)\s+(\d{6})(?:\s+([A-Z]{2,3}))?(?=\s|$)")
PROV_TABLE_RE = re.compile(r"表\s*\d+\s*(.+?)\((\d{6})\s*([A-Z]{2})\)代码表")


def extract_rows():
    from pypdf import PdfReader
    reader = PdfReader(PDF)
    rows = []          # (code, name, province_code)
    province = None
    for i in range(6, len(reader.pages)):     # 前6页为封面/目次/前言/正文说明
        text = reader.pages[i].extract_text() or ""
        for line in text.splitlines():
            line = line.strip()
            m = PROV_TABLE_RE.search(line)
            if m:
                province = m.group(2)
                continue
            # 一行可能有多条记录（提取时合并行），用 finditer 逐条抓取；
            # 附录按拼音排序的索引行列序不同（名称 拼音 省 字母码 数字码），不会误命中
            for m in ROW_RE.finditer(line):
                name, _pinyin, code, _letter = m.groups()
                name = name.replace("(*)", "").replace("*", "").strip()
                if not re.search(r"[\u4e00-\u9fff]", name):
                    continue                      # 跳过纯英文/数字杂行
                rows.append((code, name, province))
    return rows


def main():
    rows = extract_rows()
    # 附录（按罗马字母拼写排序的索引页）会产出「省名+区划码」的伪行，按省名剔除
    prov_names = {name for code, name, _ in rows if code.endswith("0000")}
    # 去重（同 code 同名只留一条）；汇总码（后四位为00的市/市辖区/县行）也保留，用于层级
    seen = {}
    for code, name, prov in rows:
        if name in prov_names:
            continue
        key = (code, name)
        if key not in seen:
            seen[key] = {"code": code, "name": name, "province_code": prov}
    data = sorted(seen.values(), key=lambda r: r["code"])
    with open(OUT, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=1)
    print("解析区划行数: %d（去重后），已写入 %s" % (len(data), OUT))
    n_county = sum(1 for r in data if not r["code"].endswith("00"))
    print("  其中实际区划（非汇总）行: %d" % n_county)

    if "--check" in sys.argv:
        # 与项目数据 region 名对账
        import sqlite3
        con = sqlite3.connect(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dialect_index.db"))
        ipa_regions = [r[0] for r in con.execute("select distinct region from dialect_ipa order by region")]
        con.close()
        audio_dirs = sorted(os.listdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "single_audio")))
        all_regions = sorted(set(ipa_regions) | set(audio_dirs))
        by_name = {}
        for r in data:
            by_name.setdefault(r["name"], []).append(r)
        print("\n===== region 匹配检查（%d 个）=====" % len(all_regions))
        hit, miss = 0, []
        for reg in all_regions:
            # 取最后县级成分：依次去掉前缀找 2260 中存在的名字
            cand = None
            parts = reg
            for suf in [reg] + [reg[i:] for i in range(len(reg)) if reg[i] in "省市区县旗州盟"]:
                if suf in by_name:
                    cand = suf
                    break
            if cand:
                hit += 1
                codes = "|".join(r["code"] for r in by_name[cand])
                print("  [OK] %-40s -> %-12s (%s)" % (reg, cand, codes))
            else:
                miss.append(reg)
                print("  [??] %s" % reg)
        print("\n命中 %d / %d，未匹配 %d 个：" % (hit, len(all_regions), len(miss)))
        for m in miss:
            print("   -", m)


if __name__ == "__main__":
    main()
