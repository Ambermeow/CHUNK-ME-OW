"""模板背诵（每日固定全量复习）：今日模板内容 / 结果提交。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..config import practice_today
from ..database import get_db
from ..deps import get_current_user
from ..models import PracticeSession, User
from ..schemas import (TemplateSectionOut, TemplateSentenceItem,
                       TemplateSubmitIn, TemplateSubmitOut, TemplateTodayOut)
from ..services import templates as tpl_svc

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("/today", response_model=TemplateTodayOut)
def today(wordlist_id: int = Query(...),
          user: User = Depends(get_current_user),
          db: Session = Depends(get_db)):
    wl = tpl_svc.get_template_wordlist(db, user.id, wordlist_id)
    day = practice_today()
    sections = []
    for sec, words in tpl_svc.section_items(db, wl.id):
        items = [TemplateSentenceItem(
            word_id=w.id, sentence=w.word, cue=w.cn or "",
            audio_url=f"/api/voice/{w.audio or ''}") for w in words]
        sections.append(TemplateSectionOut(
            name=sec.name,
            audio_url=f"/api/voice/{sec.audio}" if sec.audio else "",
            items=items))
    session = (
        db.query(PracticeSession)
        .filter(PracticeSession.user_id == user.id,
                PracticeSession.wordlist_id == wl.id,
                PracticeSession.date == day)
        .first()
    )
    summary = None
    if session is not None:
        summary = {"total": session.total, "one_shot": session.one_shot,
                   "retry": session.retry}
    return TemplateTodayOut(date=day, sections=sections,
                            submitted_summary=summary)


@router.post("/today/submit", response_model=TemplateSubmitOut)
def submit(body: TemplateSubmitIn, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    summary = tpl_svc.apply_template_results(
        db, user.id, body.wordlist_id, body.date, body.results,
        started_at=body.started_at, duration_sec=body.duration_sec)
    return TemplateSubmitOut(**summary)
