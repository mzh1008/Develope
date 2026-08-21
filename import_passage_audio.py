# -*- coding: utf-8 -*-
"""
import_passage_audio.py — 导入 passage_audio/ 目录下的语篇音频到 dialect_record 表。

设计约定（与用户确认，方式同单字音频导入）：
  - passage_audio/<行政区文件夹名>/<篇名>.wav
  - dialect_region = 行政区（文件夹名）
  - category = "passage"
  - target_id  = passage_raw 表中该篇名（topic 匹配）的 id
  - audio_file = 相对项目根的路径（如 passage_audio/xxx/北风与太阳.wav），serve_audio 按此播放
  - ipa 暂时留空

约束：
  - 只导入"音频与 passage_raw 有交集"的篇目（数据库没有的篇名跳过）
  - 按行政区区分（文件夹名即 dialect_region）
  - 幂等：重复运行不会插入已存在的 (category, target_id, dialect_region, audio_file)
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from app import app, db
from models import Passage_Raw, DialectRecord

AUDIO_EXTS = {
    ".opus", ".oga", ".mka", ".flac", ".webm", ".weba",
    ".wav", ".ogg", ".m4a", ".mid", ".mp3", ".aiff", ".wma", ".au",
}
BASE = "passage_audio"

# 本次需要导入的行政区文件夹（用户明确指定）
TARGET_REGIONS = [
    "宁夏回族自治区银川市永宁县胜利乡胜利村",
    "浙江省宁波市慈溪县周巷镇",
]


def main():
    base_path = os.path.join(BASE_DIR, BASE)
    if not os.path.isdir(base_path):
        print(f"[错误] 找不到目录: {base_path}")
        sys.exit(1)

    with app.app_context():
        # 篇名 -> id（passage_raw）
        passage_id_by_topic = {p.topic: p.id for p in Passage_Raw.query.all()}
        print(f"passage_raw 现有篇目 {len(passage_id_by_topic)} 篇：{list(passage_id_by_topic.keys())}")

        inserted = skipped_dup = skipped_nomatch = 0
        for region in TARGET_REGIONS:
            folder = os.path.join(base_path, region)
            if not os.path.isdir(folder):
                print(f"[跳过] 找不到行政区文件夹: {region}")
                continue
            files = sorted(os.listdir(folder))
            audio_files = [f for f in files
                           if os.path.splitext(f)[1].lower() in AUDIO_EXTS]
            print(f"\n行政区「{region}」: {len(audio_files)} 个音频")
            for fn in audio_files:
                topic = os.path.splitext(fn)[0].strip()
                pid = passage_id_by_topic.get(topic)
                if pid is None:
                    skipped_nomatch += 1
                    print(f"  ✗ {fn} -> 数据库无该篇目，跳过")
                    continue
                audio_path = f"{BASE}/{region}/{fn}"
                exists = DialectRecord.query.filter_by(
                    category="passage",
                    target_id=pid,
                    dialect_region=region,
                    audio_file=audio_path,
                ).first()
                if exists:
                    skipped_dup += 1
                    continue
                db.session.add(DialectRecord(
                    category="passage",
                    target_id=pid,
                    dialect_region=region,
                    ipa="",
                    audio_file=audio_path,
                    contributor_id=1,
                ))
                inserted += 1
                print(f"  ✓ {fn} -> passage#{pid} {topic}")

        db.session.commit()
        total = DialectRecord.query.filter_by(category="passage").count()
        print(f"\n本次插入: {inserted}")
        print(f"跳过(已存在): {skipped_dup}")
        print(f"跳过(数据库无该篇目): {skipped_nomatch}")
        print(f"dialect_record 中 passage 记录总数: {total}")


if __name__ == "__main__":
    main()
