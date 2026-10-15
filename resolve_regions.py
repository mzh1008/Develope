# -*- coding: utf-8 -*-
r"""
resolve_regions.py — 把项目里的方言点名称解析为 GB/T 2260 地区编码。

规则（依据《20261012：编码系统说明.docx》）：
  · 地区编号采用 GB/T 2260—2007 代码，精确到县级；
  · 县级以下单位（镇/乡/街道/村/市区），在该县代码后加两位、按名称排序编号。

匹配策略：
  1. 剥掉省名前缀，在剩余串中从右往左找「最靠右的、以 2260 表内区划名开头」的
     片段（右优先=更具体的县级成分优先于地级）；
  2. 命中候选用省份两位码校验，消解同名区划；
  3. 2007 年后改名的区划用别名表回查（襄阳市→襄樊市、邵东市→邵东县、
     潜山市→潜山县、即墨区→即墨市、慈溪县→慈溪市、毕节市[地级]→毕节地区）；
  4. 县级成分之后的剩余后缀为县以下方言点，按县代码归组、按名称排序分配 01.. 两位码；
  5. 只到地级市的点名（如“河北省邯郸市”），直接用地级六位码。

输出 region_map.json：code / name / province_code / city_code / county_code /
sub_code / level / dialect / type / short_name / in_ipa / in_audio。
"""
import json
import os
import re
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
CODES_JSON = os.path.join(BASE, "region_codes_2260.json")
OUT = os.path.join(BASE, "region_map.json")

AGGREGATE_NAMES = {"市辖区", "县"}          # 汇总行，不参与名称匹配
BOUNDARY_CHARS = set("省市区县旗州盟镇乡道村")   # 行政区划名称的收尾字；成分起点前一字必须是其中之一
ALIAS = {                                    # 现名 -> 2007 表内名
    "襄阳市": "襄樊市",
    "邵东市": "邵东县",
    "潜山市": "潜山县",
    "即墨区": "即墨市",
    "慈溪县": "慈溪市",
    "毕节市": "毕节地区",
}


def load_codes():
    rows = json.load(open(CODES_JSON, encoding="utf-8"))
    provinces = {}                    # 省名 -> 两位码
    lookup = {}                       # 区划名 -> [row,...]（剔除汇总行）
    for r in rows:
        if r["code"].endswith("0000"):
            provinces[r["name"]] = r["code"][:2]
            continue
        if r["name"] in AGGREGATE_NAMES:
            continue
        lookup.setdefault(r["name"], []).append(r)
    # 名称按长度倒序，便于前缀匹配时优先长名
    names = sorted(lookup, key=len, reverse=True)
    return provinces, lookup, names


def resolve(reg, provinces, lookup, names):
    """从右往左找最靠右的区划成分。返回 (province_code, row, sub_name) 或 None。"""
    prov = None
    for pname in sorted(provinces, key=len, reverse=True):
        if reg.startswith(pname):
            prov = provinces[pname]
            break
    rest = reg[len(pname):] if prov else reg
    for i in range(len(rest) - 1, -1, -1):          # 从右往左
        if i > 0 and rest[i - 1] not in BOUNDARY_CHARS:
            continue                                # 成分起点必须落在行政区划名称边界上（防止“永宁县”误配“宁县”）
        tail = rest[i:]
        # 别名优先：tail 以别名为前缀（如“慈溪县周巷镇”）
        for alias_key, alias_val in ALIAS.items():
            if tail.startswith(alias_key):
                cands = lookup.get(alias_val)
                if cands:
                    if prov:
                        cands = [c for c in cands if c["code"][:2] == prov] or cands
                    return prov, cands[0], tail[len(alias_key):]
        for name in names:                           # 长名优先
            if tail.startswith(name):
                cands = lookup[name]
                if prov:
                    cands = [c for c in cands if c["code"][:2] == prov] or cands
                return prov, cands[0], tail[len(name):]
    return None


def main():
    provinces, lookup, names = load_codes()

    # 旧库 dialect.db 已退役；region 名改从索引库的 dialect_ipa 读
    con = sqlite3.connect(os.path.join(BASE, "dialect_index.db"))
    ipa_regions = [r[0] for r in con.execute("select distinct region from dialect_ipa")]
    con.close()
    audio_dirs = sorted(os.listdir(os.path.join(BASE, "single_audio")))
    all_regions = sorted(set(ipa_regions) | set(audio_dirs))

    dialect_map = {}
    for item in json.load(open(os.path.join(BASE, "static", "js", "dialect_region_map.json"), encoding="utf-8")):
        dialect_map[item["region"]] = item

    resolved, failed = {}, []
    for reg in all_regions:
        hit = resolve(reg, provinces, lookup, names)
        if not hit:
            failed.append(reg)
            continue
        prov, row, sub = hit
        resolved[reg] = {"prov": prov, "row": row, "sub": sub}

    # 县以下两位词序码：按 county_code 归组、按 sub 名排序，01 起
    sub_seq = {}
    by_county = {}
    for reg, info in resolved.items():
        if info["sub"]:
            by_county.setdefault(info["row"]["code"], set()).add(info["sub"])
    for county, subs in by_county.items():
        for idx, s in enumerate(sorted(subs), start=1):
            sub_seq[(county, s)] = "%02d" % idx

    out = []
    for reg in sorted(resolved):
        info = resolved[reg]
        row = info["row"]
        code = row["code"]
        sub = info["sub"]
        if sub:
            code = code + sub_seq[(code, sub)]
        d = dialect_map.get(reg, {})
        out.append({
            "code": code,
            "name": reg,
            "province_code": code[:2],
            "city_code": code[:4] + ("00" if not code[4:6] == "00" else ""),
            "county_code": row["code"],
            "sub_code": sub_seq.get((row["code"], sub), ""),
            "level": "sub" if sub else ("county" if not row["code"].endswith("00") else "city"),
            "dialect": d.get("dialect", ""),
            "type": d.get("type", ""),
            "short_name": sub if sub else row["name"],
            "in_ipa": reg in ipa_regions,
            "in_audio": reg in audio_dirs,
        })

    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("region 总数: %d，解析成功: %d，失败: %d" % (len(all_regions), len(out), len(failed)))
    for f in failed:
        print("  [失败]", f)
    print("\n县以下点位（县码+两位）共 %d 个：" % sum(1 for r in out if r["sub_code"]))
    for r in out:
        if r["sub_code"]:
            print("  %-44s -> %s" % (r["name"], r["code"]))
    print("\n有 IPA 数据的点位: %d / 38；仅有音频的点位: %d"
          % (sum(1 for r in out if r["in_ipa"]), sum(1 for r in out if r["in_audio"] and not r["in_ipa"])))
    print("地级级点位: %d；县级点位: %d"
          % (sum(1 for r in out if r["level"] == "city"), sum(1 for r in out if r["level"] == "county")))


if __name__ == "__main__":
    main()
