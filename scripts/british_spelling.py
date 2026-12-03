"""全库美式 → 英式拼写迁移（一次性脚本）。

- 运行前自动备份 data/app.db。
- words.word / words.ex 应用 to_british；变更行同步音频文件名
  （旧哈希文件 copy 到新哈希，发音相同无需重合成）。
- wordlists.name 一并归一化。
- session_items.errors 是用户历史作答记录，不改写，只统计报告。
- 语境相关词（license/practice/story/tire/curb/draft/check/disk/inquiry/
  program/whiskey 等）不在自动映射内，扫描后单独列出供人工判断。

用法：
  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/british_spelling.py --dry-run
  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/british_spelling.py
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import AUDIO_DIR, DATABASE_URL  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import SessionItem, Word, Wordlist  # noqa: E402
from app.services.audio import lib_name  # noqa: E402
from app.services.spelling import find_us, to_british  # noqa: E402

# 英美拼写相同或需按语境人工判断的词（只报告，不自动改）
CONTEXT_WORDS = {
    "license", "licenses", "practice", "practices",
    "story", "stories", "tire", "tires",
    "curb", "curbs", "draft", "drafts",
    "check", "checks", "disk", "disks",
    "inquiry", "inquiries", "program", "programs",
    "whiskey", "whiskeys",
}


def _tokens(text: str) -> list[str]:
    import re
    return re.findall(r"[A-Za-z]+", text or "")


def main():
    dry = "--dry-run" in sys.argv
    db_path = Path(DATABASE_URL.replace("sqlite:///", "", 1))
    if not db_path.exists():
        sys.exit(f"数据库不存在: {db_path}")

    with SessionLocal() as db:
        words = db.query(Word).all()
        wls = db.query(Wordlist).all()
        items = db.query(SessionItem.id, SessionItem.errors).filter(
            SessionItem.errors.is_not(None)).all()

        if not dry:
            ts = datetime.now().strftime("%Y%m%d-%H%M%S")
            bak = db_path.with_name(f"{db_path.name}.bak-british-{ts}")
            shutil.copy2(db_path, bak)
            print(f"已备份: {bak}")

        existing_keys = {(w.user_id, w.wordlist_id, w.word) for w in words}
        planned: set = set()
        audio_copies: list[tuple[str, str]] = []
        word_changes: list[tuple[int, str, str]] = []
        ex_changes: list[tuple[int, str, str]] = []
        collisions: list[tuple[int, str, str]] = []

        for w in words:
            old_word = w.word
            new_word = to_british(old_word)
            new_ex = to_british(w.ex) if w.ex else None

            if new_word != old_word:
                key = (w.user_id, w.wordlist_id, new_word)
                if key in existing_keys or key in planned:
                    collisions.append((w.id, old_word, new_word))
                    new_word = old_word  # 冲突时保留原词，仅改例句
                else:
                    planned.add(key)
                    old_name = w.audio or lib_name(old_word)
                    new_name = lib_name(new_word)
                    if old_name != new_name:
                        audio_copies.append((old_name, new_name))
                    w.word = new_word
                    w.audio = new_name
                    word_changes.append((w.id, old_word, new_word))

            if new_ex is not None and new_ex != w.ex:
                old_ex = w.ex
                # 原本无例句音频（NULL/空）的行保持无音频，不指向不存在文件
                if w.example_audio:
                    new_ea = lib_name(new_ex)
                    if w.example_audio != new_ea:
                        audio_copies.append((w.example_audio, new_ea))
                    w.example_audio = new_ea
                w.ex = new_ex
                ex_changes.append((w.id, old_ex, new_ex))

        wl_changes = []
        for wl in wls:
            nn = to_british(wl.name)
            if nn != wl.name:
                wl_changes.append((wl.id, wl.name, nn))
                wl.name = nn

        if not dry:
            db.commit()
            for src, dst in audio_copies:
                s, d = AUDIO_DIR / src, AUDIO_DIR / dst
                if s.exists() and not d.exists():
                    shutil.copy2(s, d)

    tag = "[dry-run] " if dry else ""
    print(f"\n{tag}词条拼写变更 {len(word_changes)} 行:")
    for wid, old, new in word_changes:
        print(f"  #{wid}: {old} -> {new}")
    print(f"{tag}例句拼写变更 {len(ex_changes)} 行:")
    for wid, old, new in ex_changes:
        print(f"  #{wid}: {old} -> {new}")
    print(f"{tag}词库名变更 {len(wl_changes)} 行:")
    for lid, old, new in wl_changes:
        print(f"  #{lid}: {old} -> {new}")
    if collisions:
        print(f"\n!! 唯一约束冲突（已跳过改词，保留原词）{len(collisions)} 行:")
        for wid, old, new in collisions:
            print(f"  #{wid}: {old} -> {new}（目标词已存在）")
    print(f"\n音频 copy 计划 {len(audio_copies)} 个文件"
          + ("（dry-run 未执行）" if dry else ""))

    # 语境相关词扫描（不自动改）
    print("\n== 语境相关词（需人工判断，未自动修改）==")
    hits = []
    for w in words:
        found = {t.lower() for t in _tokens(w.word) + _tokens(w.ex or "")}
        found &= CONTEXT_WORDS
        if found:
            hits.append((w.id, w.word, sorted(found)))
    if hits:
        for wid, word, toks in hits:
            print(f"  #{wid} [{word}] 含: {', '.join(toks)}")
    else:
        print("  无")

    # 历史作答记录统计（不改写）
    n = 0
    for iid, errs in items:
        for e in errs or []:
            if find_us(str(e)):
                n += 1
                break
    print(f"\nsession_items.errors 含美式拼写的历史记录 {n} 条"
          "（用户作答历史，不改写）")


if __name__ == "__main__":
    main()
