"""预置系统 DI 模板词库（幂等，按分节同步内容）：每句带中文段落指示词。

用法：
  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/seed_di_templates.py            # 预置+生成发音
  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/seed_di_templates.py --no-audio  # 只预置

DATA 格式：[(分节名, [(英文句子, 中文指示词), ...]), ...]
- 每句一条 Word（word=句子原文含占位符, cn=指示词）。
- 斜杠选项拆成独立句子（每个变体单独背）；占位符 [xxx] 保留在原文，背诵时跳过。
- 背诵/发音口径 recite_target：去掉 [占位符]，收敛空白与标点前空格。
  音频按 recite_target 生成；前端评分目标同口径（index.html tplTarget）。
- 幂等按分节同步：重跑会按 DATA 重建对应分节的句子，并同步到已添加的用户副本；
  有练习历史的词库跳过重建，避免破坏会话明细。
"""
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.database import SessionLocal  # noqa: E402
from app.models import (PracticeSession, TemplateSection, Word,  # noqa: E402
                        Wordlist)
from app.services.audio import ensure_audio, lib_name  # noqa: E402

NAME = "PTE口语·DI模板"

DATA: list[tuple[str, list[tuple[str, str]]]] = [
    ("数据类", [
        ("This picture illustrates [标题].", "开头"),
        ("We can see that the number for [项目1] is around [数据1].", "数据1"),
        ("Meanwhile, the level for [项目2] is about [数据2], which is higher.",
         "数据2+比较·higher"),
        ("Meanwhile, the level for [项目2] is about [数据2], which is lower.",
         "数据2+比较·lower"),
        ("The highest number is for [最大值项], at [最大值].", "最高值"),
        ("On the other hand, [最小值项] is the lowest, at [最小值].", "最低值"),
        ("Overall, it shows a clear upward trend over time.", "结尾·有时间轴·上升"),
        ("Overall, it shows a clear downward trend over time.", "结尾·有时间轴·下降"),
        ("Overall, it shows clear ups and downs over time.", "结尾·有时间轴·波动"),
        ("Overall, it shows little change over time.", "结尾·有时间轴·基本不变"),
        ("Overall, it shows a clear difference across countries.",
         "结尾·无时间轴·countries"),
        ("Overall, it shows a clear difference across items.",
         "结尾·无时间轴·items"),
        ("Overall, it shows a clear difference across age groups.",
         "结尾·无时间轴·age groups"),
        ("Overall, it shows a clear difference across reasons.",
         "结尾·无时间轴·reasons"),
        ("Overall, it shows a clear difference across groups.",
         "结尾·无时间轴·groups"),
    ]),
]


def recite_target(sentence: str) -> str:
    """背诵/发音文本：去占位符、收敛空白与标点前空格。"""
    t = re.sub(r"\[[^\]]*\]", " ", sentence)
    t = re.sub(r"\s*/\s*", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s+([.,;!?])", r"\1", t)
    return t


def _has_sessions(db, wl_id: int) -> bool:
    return (db.query(PracticeSession)
            .filter(PracticeSession.wordlist_id == wl_id).first()) is not None


def sync_section(db, wl: Wordlist, sec_name: str, sort: int, sentences) -> None:
    """按 DATA 重建某分节的句子（先清旧句再插入）；user_id 随词库归属。"""
    sec = (db.query(TemplateSection)
           .filter(TemplateSection.wordlist_id == wl.id,
                   TemplateSection.name == sec_name).first())
    if sec is None:
        sec = TemplateSection(wordlist_id=wl.id, name=sec_name, sort=sort)
        db.add(sec)
        db.flush()
    else:
        db.query(Word).filter(Word.wordlist_id == wl.id,
                              Word.section_id == sec.id).delete(
                                  synchronize_session=False)
    for sentence, cue in sentences:
        sentence = sentence.strip()
        db.add(Word(user_id=wl.user_id, wordlist_id=wl.id, section_id=sec.id,
                    word=sentence, cn=cue.strip(), added_on=date.today(),
                    audio=lib_name(recite_target(sentence))))


def seed(db) -> list[Wordlist]:
    wl = (db.query(Wordlist)
          .filter(Wordlist.user_id.is_(None), Wordlist.name == NAME).first())
    if wl is None:
        wl = Wordlist(user_id=None, name=NAME, kind="system",
                      created_on=date.today())
        db.add(wl)
        db.flush()
        print(f"created wordlist: {NAME} id={wl.id}")
    affected = [wl]
    for i, (sec_name, sentences) in enumerate(DATA):
        sync_section(db, wl, sec_name, i, sentences)
    db.commit()
    n = sum(len(s) for _, s in DATA)
    print(f"system preset synced: {len(DATA)} sections / {n} sentences")

    # 同步已添加的用户副本（仅有同名分节、且无练习历史者）
    copies = (db.query(Wordlist)
              .filter(Wordlist.kind == "template",
                      Wordlist.user_id.isnot(None)).all())
    for cp in copies:
        if _has_sessions(db, cp.id):
            print(f"skip copy id={cp.id} (has practice history)")
            continue
        names = {s.name for s in db.query(TemplateSection)
                 .filter(TemplateSection.wordlist_id == cp.id).all()}
        touched = False
        for i, (sec_name, sentences) in enumerate(DATA):
            if sec_name in names:
                sync_section(db, cp, sec_name, i, sentences)
                touched = True
        if touched:
            affected.append(cp)
            print(f"synced user copy id={cp.id} (user={cp.user_id})")
    db.commit()
    return affected


def gen_audio(db, wls: list[Wordlist]) -> None:
    ok = failed = 0
    for wl in wls:
        secs = (db.query(TemplateSection)
                .filter(TemplateSection.wordlist_id == wl.id)
                .order_by(TemplateSection.sort, TemplateSection.id).all())
        for sec in secs:
            words = (db.query(Word)
                     .filter(Word.wordlist_id == wl.id,
                             Word.section_id == sec.id)
                     .order_by(Word.id).all())
            targets = []
            for w in words:
                t = recite_target(w.word)
                targets.append(t)
                w.audio = lib_name(t)
                if ensure_audio(t):
                    ok += 1
                else:
                    failed += 1
                    print(f"audio FAILED: {t}")
            full_text = " ".join(targets)
            if full_text and ensure_audio(full_text):
                sec.audio = lib_name(full_text)
            elif full_text:
                failed += 1
                print(f"full audio FAILED: {sec.name}")
    db.commit()
    print(f"audio done: ok={ok} failed={failed}")


def main():
    if not DATA:
        print("DATA 为空：请先填入 DI 模板文本与每句指示词。")
        return
    with SessionLocal() as db:
        wls = seed(db)
        if wls and "--no-audio" not in sys.argv:
            gen_audio(db, wls)


if __name__ == "__main__":
    main()
