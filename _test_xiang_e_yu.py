# -*- coding: utf-8 -*-
"""
湘鄂渝过渡地带优先（用户 2026-10-20 要求，反馈源 bug #5）三项联动验证：
  A. 首页选介区：湖南/湖北/重庆三省各随机一个点位，刷新换点换字
  B. 查询界面「选择行政区」：湘鄂渝置顶 + 分组标签
  C. 词条检索（未选行政区）：湘鄂渝分组置顶 + "湘鄂渝过渡地带"前缀标识；
     选了行政区则不显示标识
外加三个纯函数辅助的单元断言（排序/判定）。
"""
import os
import re
import sys

sys.path.insert(0, "D:/projects/dialect_develop/Develope")
os.chdir("D:/projects/dialect_develop/Develope")

from app import (app, is_xiang_e_yu_region, region_map_priority,  # noqa: E402
                 sort_regions_xiang_e_yu_first, load_region_map)

ok = True


def report(name, passed, detail=""):
    global ok
    print("[%s] %-40s %s" % ("PASS" if passed else "FAIL", name, detail))
    if not passed:
        ok = False


# ======================= 纯函数 =======================
print("===== 纯函数辅助 =====")
report("is_xiang_e_yu_region 判定",
       is_xiang_e_yu_region("湖南省常德市")
       and is_xiang_e_yu_region("湖北省恩施土家族苗族自治州利川市谋道镇")
       and is_xiang_e_yu_region("重庆市黔江区")
       and not is_xiang_e_yu_region("河北省邯郸市")
       and not is_xiang_e_yu_region(""))

pm = region_map_priority()
raw = load_region_map()
top = [it for it in pm if is_xiang_e_yu_region(it["region"])]
rest = [it for it in pm if not is_xiang_e_yu_region(it["region"])]
report("region_map_priority 数量守恒", len(pm) == len(raw) == 59,
       "%d vs %d" % (len(pm), len(raw)))
report("region_map_priority 湘鄂渝置顶", len(top) == 28 and pm[:28] == top,
       "湘鄂渝 %d 个" % len(top))
prov_order = []
for it in top:
    p = it["region"][:3]
    if not prov_order or prov_order[-1] != p:
        prov_order.append(p)
report("湘鄂渝内部按 湖南→湖北→重庆",
       prov_order == ["湖南省", "湖北省", "重庆市"], str(prov_order))

mixed = {
    "内蒙古自治区赤峰市": [1],
    "重庆市黔江区": [2],
    "河北省邯郸市": [3],
    "湖南省常德市": [4],
    "湖北省恩施土家族苗族自治州": [5],
}
sorted_keys = list(sort_regions_xiang_e_yu_first(mixed).keys())
report("sort_regions_xiang_e_yu_first 排序",
       sorted_keys == ["湖南省常德市", "湖北省恩施土家族苗族自治州",
                       "重庆市黔江区", "内蒙古自治区赤峰市", "河北省邯郸市"],
       str(sorted_keys))

# ======================= A. 首页随机选介 =======================
print("\n===== A. 首页选介区：湘鄂渝三省随机 =====")
client = app.test_client()
region_sets = []
for i in range(8):
    html = client.get("/").get_data(as_text=True)
    regions = re.findall(r'hs-region-name[^>]*>([^<]+)<', html)
    if regions:
        region_sets.append(tuple(regions))
    # 每次渲染：三列、每列 3 条、全部是湘鄂渝点位、9 个可播放录音
    # （播放器数数 src="/audio/，避免误数 base.html 注释里的 "<audio>" 字样）
    if not (len(regions) == 3 and all(is_xiang_e_yu_region(r) for r in regions)):
        report("单次渲染：三省一点位", False, str(regions))
        break
    if html.count('src="/audio/') != 9:
        report("单次渲染：9 条可播放录音", False,
               "audio=%d" % html.count('src="/audio/'))
        break
else:
    report("8 次渲染均为三省点位×3 条录音", True,
           " | ".join("/".join(r[:6] for r in s) for s in region_sets[:3]) + " …")
distinct = len(set(region_sets))
report("刷新会随机换点位（8 次出现 ≥2 种组合）", distinct >= 2,
       "%d 种组合" % distinct)

# ======================= B. 选择行政区前置 =======================
print("\n===== B. 选择行政区：湘鄂渝前置 =====")
html = client.get("/search/select-region").get_data(as_text=True)
chips = re.findall(r'region-chip[^"]*"[^>]*>\s*([^<]+?)\s*</a>', html)
report("前 28 个气泡全是湘鄂渝",
       len(chips) == 59 and all(is_xiang_e_yu_region(c) for c in chips[:28])
       and not any(is_xiang_e_yu_region(c) for c in chips[28:]),
       "前3: %s" % chips[:3])
report("分组标签存在",
       "湘鄂渝过渡地带（湖南 · 湖北 · 重庆，优先展示）" in html
       and "其他地区" in html)

# ======================= C. 检索结果湘鄂渝优先 =======================
print("\n===== C. 词条检索：湘鄂渝优先 + 前缀标识 =====")
html = client.get("/search/entry?category=single_char&keyword=%E5%A4%9A"
                  ).get_data(as_text=True)
# 2026-10-20 起地区名包在 <span class="sr-group-title"> 里（标签居左布局）
heads = re.findall(r'sr-group-title">([^<]+)', html)
report("结果非空", len(heads) > 5, "%d 个分组" % len(heads))
first_non_xeyu = next((i for i, h in enumerate(heads)
                       if not is_xiang_e_yu_region(h)), len(heads))
report("湘鄂渝分组全部排在非湘鄂渝之前",
       all(is_xiang_e_yu_region(h) for h in heads[:first_non_xeyu])
       and all(not is_xiang_e_yu_region(h) for h in heads[first_non_xeyu:]),
       "前 %d 组为湘鄂渝" % first_non_xeyu)
report("未选行政区时有前缀标识", html.count("sr-xeyu-tag") == first_non_xeyu,
       "标识 %d 处" % html.count("sr-xeyu-tag"))

html2 = client.get("/search/entry?category=single_char&keyword=%E5%A4%9A"
                   "&region=%E6%B2%B3%E5%8C%97%E7%9C%81%E9%82%AF%E9%83%B8%E5%B8%82"
                   ).get_data(as_text=True)
report("选了行政区后无前缀标识", "sr-xeyu-tag" not in html2)

# 长篇语料（同一套分组）也不应报错
r = client.get("/search/entry?category=long_text&keyword=")
report("长篇语料空关键词仍正常", r.status_code == 200)

print("\n===== 总体：%s =====" % ("全部通过" if ok else "存在失败项"))
sys.exit(0 if ok else 1)
