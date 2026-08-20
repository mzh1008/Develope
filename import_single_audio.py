# -*- coding: utf-8 -*-
"""
import_single_audio.py — 导入 single_audio/ 目录下的单字音频到 dialect_record 表。

设计约定（与用户确认）：
  - single_audio/<行政区文件夹名>/<文件名>.wav
  - dialect_region = 行政区（文件夹名）
  - category = "single_char"
  - target_id  = entry 表中该字（word 匹配）的 id
  - audio_file = 相对项目根的路径（如 single_audio/xxx/0001多.wav），serve_audio 按此播放
  - ipa 暂时留空

幂等：重复运行不会插入已存在的 (category, target_id, dialect_region, audio_file)。
"""
import os
import re
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from app import app, db
from models import Entry, DialectRecord

# 用户截图确认的可接受音频格式
AUDIO_EXTS = {
    ".opus", ".oga", ".mka", ".flac", ".webm", ".weba",
    ".wav", ".ogg", ".m4a", ".mid", ".mp3", ".aiff", ".wma", ".au",
}
BASE = "single_audio"


def extract_char(filename):
    """从文件名提取汉字：去掉前导序号/分隔符，如 '0001多.wav' -> '多'。"""
    name = os.path.splitext(filename)[0]
    m = re.match(r"^[\d\s_\-\.]+(.*)$", name)
    return m.group(1) if m else name


def main():
    base_path = os.path.join(BASE_DIR, BASE)
    if not os.path.isdir(base_path):
        print(f"[错误] 找不到目录: {base_path}")
        sys.exit(1)

    with app.app_context():
        # 字 -> 第一个 entry.id（多音字挂第一条，音频未区分读音）
        entry_by_word = {}
        for e in Entry.query.order_by(Entry.id).all():
            entry_by_word.setdefault(e.word, e.id)
        print(f"entry 表共 {len(entry_by_word)} 个不同字")

        inserted = skipped_dup = skipped_nomatch = 0
        unmatched_files = []
        for root, dirs, files in os.walk(base_path):
            rel = os.path.relpath(root, base_path).replace("\\", "/")
            region = rel if rel != "." else ""   # 行政区 = 文件夹名
            if not region:
                continue
            for fn in sorted(files):
                ext = os.path.splitext(fn)[1].lower()
                if ext not in AUDIO_EXTS:
                    continue
                char = extract_char(fn)
                eid = entry_by_word.get(char)
                if not eid:
                    skipped_nomatch += 1
                    unmatched_files.append(fn)
                    continue
                audio_path = f"{BASE}/{region}/{fn}"
                exists = DialectRecord.query.filter_by(
                    category="single_char",
                    target_id=eid,
                    dialect_region=region,
                    audio_file=audio_path,
                ).first()
                if exists:
                    skipped_dup += 1
                    continue
                db.session.add(DialectRecord(
                    category="single_char",
                    target_id=eid,
                    dialect_region=region,
                    ipa="",                       # 暂时留空，后续补
                    audio_file=audio_path,
                    contributor_id=1,             # 审核员账号 id
                ))
                inserted += 1

        db.session.commit()
        total = DialectRecord.query.filter_by(category="single_char").count()
        print(f"本次插入: {inserted}")
        print(f"跳过(已存在): {skipped_dup}")
        print(f"跳过(未匹配到 entry): {skipped_nomatch}")
        print(f"dialect_record 现有 single_char 记录总数: {total}")
        if unmatched_files:
            print("\n未匹配文件示例(前10):")
            for f in unmatched_files[:10]:
                print("  ", f)


if __name__ == "__main__":
    main()
