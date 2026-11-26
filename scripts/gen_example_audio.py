"""例句发音重建（幂等）：为 words.ex 中的英文例句生成 edge-tts 音频并回填 example_audio。

文件名 = sha1(例句.lower())[:12] + ".mp3"（与词音频同库同规则），同一例句去重共享。
可重复运行：已填 example_audio 的行跳过，已存在的音频文件跳过。
需要联网（Microsoft TTS 端点）。

用法：
  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/gen_example_audio.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.database import SessionLocal  # noqa: E402
from app.models import Word  # noqa: E402
from app.services.audio import ensure_audio, lib_name  # noqa: E402


def main():
    with SessionLocal() as db:
        rows = (db.query(Word.id, Word.ex)
                .filter(Word.ex.is_not(None), Word.ex != "",
                        Word.example_audio.is_(None) | (Word.example_audio == ""))
                .all())
    texts = sorted({ex.strip() for _, ex in rows})
    print(f"待处理行: {len(rows)}，去重例句: {len(texts)}")
    if not texts:
        print("无需生成。")
        return

    name_of: dict[str, str] = {}
    ok = fail = 0
    failed: list[str] = []
    for i, t in enumerate(texts, 1):
        name = lib_name(t)
        if ensure_audio(t):
            ok += 1
            name_of[t] = name
        else:
            fail += 1
            failed.append(t)
        if i % 50 == 0 or i == len(texts):
            print(f"进度 {i}/{len(texts)}  成功={ok} 失败={fail}", flush=True)

    with SessionLocal() as db:
        done = 0
        for wid, ex in rows:
            name = name_of.get(ex.strip())
            if name:
                db.query(Word).filter(Word.id == wid).update(
                    {"example_audio": name})
                done += 1
                if done % 500 == 0:
                    db.commit()
        db.commit()
    print(f"回填 example_audio 行数: {done}")

    if failed:
        print(f"以下 {len(failed)} 条例句生成失败（多为网络问题，可重跑补缺）：")
        for t in failed[:30]:
            print("  ", t[:70])
        sys.exit(1)
    print("例句音频全部生成完成。")


if __name__ == "__main__":
    main()
