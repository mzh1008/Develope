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

多音字处理：同一个字的音频会链接到 entry 表中该字的【所有】id
（如"好"hǎo/hào 两个 id 都会连上同一个音频）。

清洗模式：运行前自动删除所有 audio_file 以 "single_audio/" 开头的旧记录，
再重新导入，保证与文件夹内容完全一致（幂等、可重复运行）。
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
    match = re.search(r'[^\d\s_\-\.A-Za-z]', name)
    return match.group(0) if match else ""


def main():
    base_path = os.path.join(BASE_DIR, BASE)
    if not os.path.isdir(base_path):
        print(f"[错误] 找不到目录: {base_path}")
        sys.exit(1)

    with app.app_context():
        # 字 -> entry 的所有 id（多音字全部链接）
        entry_ids_by_word = {}
        for e in Entry.query.order_by(Entry.id).all():
            entry_ids_by_word.setdefault(e.word, []).append(e.id)
        print(f"entry 表共 {len(entry_ids_by_word)} 个不同字")

        # ---- 清洗：删除旧的 single_audio 导入记录 ----
        old = DialectRecord.query.filter(
            DialectRecord.audio_file.like("single_audio/%")
        ).all()
        for rec in old:
            db.session.delete(rec)
        db.session.commit()
        print(f"已删除旧导入记录: {len(old)} 条")

        # ---- 重新导入 ----
        inserted = 0
        unmatched_files = []
        multi_linked = 0  # 链接到多个 id 的音频数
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
                ids = entry_ids_by_word.get(char, [])
                if not ids:
                    unmatched_files.append((fn, region))
                    continue
                if len(ids) > 1:
                    multi_linked += 1
                audio_path = f"{BASE}/{region}/{fn}"
                for eid in ids:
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
        total = DialectRecord.query.filter(
            DialectRecord.audio_file.like("single_audio/%")
        ).count()
        print(f"本次插入: {inserted}")
        print(f"其中多音字音频(链接≥2个id): {multi_linked} 个")
        print(f"跳过(未匹配到 entry): {len(unmatched_files)}")
        print(f"single_audio 记录总数: {total}")
        if unmatched_files:
            print("\n未匹配文件示例:")
            for f, re in unmatched_files:
                print("  ", f, re)


if __name__ == "__main__":
    main()
