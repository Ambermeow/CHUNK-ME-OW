"""模板背诵服务：每日固定全量复习，不走艾宾浩斯。

- 模板词库（kind="template"）每天把所有 section 全过一遍；
- 练习结果只写 PracticeSession/SessionItem（覆盖式 upsert），
  绝不碰 WordProgress，避免污染拼写词库的复习队列。
"""
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import (PracticeSession, SessionItem, TemplateSection, Word,
                      Wordlist)


def get_template_wordlist(db: Session, user_id: int,
                          wordlist_id: int) -> Wordlist:
    """取用户名下模板词库；越权/不存在 404，非模板词库 422。"""
    wl = db.get(Wordlist, wordlist_id)
    if wl is None or wl.user_id != user_id:
        raise HTTPException(status_code=404, detail="词库不存在")
    if wl.kind != "template":
        raise HTTPException(status_code=422, detail="非模板词库")
    return wl


def section_items(db: Session, wordlist_id: int):
    """词库内按序的分节 + 句条目（仅 valid 句）。返回 [(section, [Word])]。"""
    sections = (db.query(TemplateSection)
                .filter(TemplateSection.wordlist_id == wordlist_id)
                .order_by(TemplateSection.sort, TemplateSection.id).all())
    out = []
    for sec in sections:
        words = (db.query(Word)
                 .filter(Word.wordlist_id == wordlist_id,
                         Word.section_id == sec.id,
                         Word.valid_flag.is_(True))
                 .order_by(Word.id).all())
        out.append((sec, words))
    return out


def template_streak(db: Session, user_id: int, wordlist_id: int,
                    today: date) -> int:
    """有练习会话的连续天数；今天还没背则从昨天起算，不打断连续记录。"""
    dates = {r[0] for r in db.query(PracticeSession.date)
             .filter(PracticeSession.user_id == user_id,
                     PracticeSession.wordlist_id == wordlist_id).all()}
    streak = 0
    day = today if today in dates else today - timedelta(days=1)
    while day in dates:
        streak += 1
        day -= timedelta(days=1)
    return streak


def apply_template_results(db: Session, user_id: int, wordlist_id: int,
                           day: date, results: list,
                           started_at: datetime | None = None,
                           duration_sec: int | None = None) -> dict:
    """写会话与明细（同词库同日重复提交覆盖，幂等）；不碰 WordProgress。"""
    wl = get_template_wordlist(db, user_id, wordlist_id)
    valid_ids = {r[0] for r in db.query(Word.id)
                 .filter(Word.wordlist_id == wl.id,
                         Word.user_id == user_id).all()}
    missing = [r.word_id for r in results if r.word_id not in valid_ids]
    if missing:
        raise HTTPException(status_code=422,
                            detail=f"不属于该词库: {missing[:5]}")

    one_shot_cnt = sum(1 for r in results if len(r.errors) == 0)

    session = (
        db.query(PracticeSession)
        .filter(PracticeSession.user_id == user_id,
                PracticeSession.wordlist_id == wordlist_id,
                PracticeSession.date == day)
        .one_or_none()
    )
    if session is None:
        session = PracticeSession(user_id=user_id, wordlist_id=wordlist_id,
                                  date=day)
        db.add(session)
        db.flush()
    else:
        db.query(SessionItem).filter(
            SessionItem.session_id == session.id).delete()
        db.flush()

    session.total = len(results)
    session.one_shot = one_shot_cnt
    session.retry = len(results) - one_shot_cnt
    if started_at is not None and session.started_at is None:
        session.started_at = started_at
    if duration_sec is not None:
        session.duration_sec = duration_sec

    for r in results:
        db.add(SessionItem(
            session_id=session.id, word_id=r.word_id, attempts=r.attempts,
            errors=list(r.errors), one_shot=len(r.errors) == 0,
            status_before=None, status_after=None,
        ))

    db.commit()
    return {"date": day, "total": len(results),
            "one_shot": one_shot_cnt, "retry": len(results) - one_shot_cnt}
