import pathlib, os, base64

templates_dir = r"D:\projects\dialect_develop\Develope\templates"

# Encode problematic Chinese strings in base64 to avoid encoding issues
def b64(s):
    return base64.b64decode(s).decode('utf-8')

# ========== fill_record.html ==========
path = os.path.join(templates_dir, "fill_record.html")
c = pathlib.Path(path).read_text(encoding="utf-8")

# Simple text replacements (no Chinese in the Python string)
c = c.replace("entry.pinyin", "entry.shengmu")
c = c.replace("name=\"pinyin\"", "name=\"shengmu\"")
c = c.replace("汉语拼音（词条属性）", "声母")
c = c.replace("placeholder=\"如：wǒ\"", "placeholder=\"如：w\"")

# Replace "拼音：", "上古音：", "中古音：" etc. These are safe as they're display text
c = c.replace("{% if entry.pinyin %}", "{% if entry.shengmu %}")

# For Chinese text replacements, use the b64 approach
c = c.replace(
    b64("5LiK5Y+k6Z+z77ya"),
    b64("5aOw5q+N77ya")
)
# Actually, this is getting too complex. Let me just read the file and write a new version.

# Let's find the exact positions and do targeted replacements
# Find display old phon section
idx = c.find("old_chinese_phonology")
if idx >= 0:
    # Find the containing div
    div_start = c.rfind("<div", 0, idx)
    div_end = c.find("</div>", idx) + 7
    old_block = c[div_start:div_end]
    print(f"Display block found at {div_start}:{div_end}")
    print(repr(old_block[:200]))
