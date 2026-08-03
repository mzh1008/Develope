import pathlib
path = r"D:\projects\dialect_develop\Develope\models.py"
content = pathlib.Path(path).read_text(encoding="utf-8")

target = '    # 上古音音韵地位（仅单字有意义）'
idx = content.find(target)
assert idx >= 0, "Target not found!"

# Find the end of the block (after pinyin line)
rest = content[idx:]
lines = rest.split('\n')
new_lines_list = []
i = 0
for line in lines:
    if 'pinyin = db.Column' in line:
        i += 1
        break
    i += 1

# i now points to line after pinyin
# The old block is from idx to idx + sum(len(l)+1 for l in lines[:i])
old_end = idx + sum(len(lines[j]) + 1 for j in range(i))

# Build new block
new_block = (
    "    # 上古音音韵地位 - 6个字段：摄、等、呼、调、韵、纽\n"
    '    old_she = db.Column(db.String(32), default="", comment="上古音-摄")\n'
    '    old_deng = db.Column(db.String(16), default="", comment="上古音-等")\n'
    '    old_hu = db.Column(db.String(16), default="", comment="上古音-呼")\n'
    '    old_diao = db.Column(db.String(16), default="", comment="上古音-调")\n'
    '    old_yun = db.Column(db.String(32), default="", comment="上古音-韵")\n'
    '    old_niu = db.Column(db.String(32), default="", comment="上古音-纽")\n'
    "\n"
    "    # 中古音音韵地位 - 6个字段：摄、等、呼、调、韵、纽\n"
    '    mid_she = db.Column(db.String(32), default="", comment="中古音-摄")\n'
    '    mid_deng = db.Column(db.String(16), default="", comment="中古音-等")\n'
    '    mid_hu = db.Column(db.String(16), default="", comment="中古音-呼")\n'
    '    mid_diao = db.Column(db.String(16), default="", comment="中古音-调")\n'
    '    mid_yun = db.Column(db.String(32), default="", comment="中古音-韵")\n'
    '    mid_niu = db.Column(db.String(32), default="", comment="中古音-纽")\n'
    "\n"
    "    # 反切\n"
    '    fanqie_shang = db.Column(db.String(16), default="", comment="反切上字")\n'
    '    fanqie_xia = db.Column(db.String(16), default="", comment="反切下字")\n'
    "\n"
    "    # 拼音 -> 拆分为 声母、韵母、声调\n"
    '    shengmu = db.Column(db.String(32), default="", comment="声母")\n'
    '    yunmu = db.Column(db.String(32), default="", comment="韵母")\n'
    '    shengdiao = db.Column(db.String(8), default="", comment="声调")\n'
)

new_content = content[:idx] + new_block + content[old_end:]
pathlib.Path(path).write_text(new_content, encoding="utf-8")
print("models.py updated successfully!")
