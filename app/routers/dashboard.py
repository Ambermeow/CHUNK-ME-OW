"""词库看板（§5）：实时查库计算，点进哪个词库看哪个词库。"""
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..config import practice_today
from ..database import get_db
from ..deps import get_current_user
from ..models import User, Word
from ..schemas import DashboardOut
from ..services import wordlists as wl_svc
from ..services.ebbinghaus import (dashboard_stats, effective_new_cap,
                                   select_queue)

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(wordlist_id: int | None = Query(default=None),
              user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    wl = wl_svc.resolve(db, user.id, wordlist_id)
    if wl.kind == "template":
        # 模板词库无艾宾浩斯进度：仅报句数，其余置 0
        total = (db.query(Word)
                 .filter(Word.user_id == user.id, Word.wordlist_id == wl.id,
                         Word.valid_flag.is_(True))
                 .count())
        return DashboardOut(total=total, started=0, mastered=0, cycling=0,
                            daily=0, unstarted=0, est_days=0,
                            new_words_per_day=effective_new_cap(wl),
                            next_review_count=0)
    tomorrow = practice_today() + timedelta(days=1)
    review, new_words = select_queue(db, user.id, wl.id, tomorrow)
    stats = dashboard_stats(db, user.id, wl.id,
                            next_review_count=len(review) + len(new_words))
    return DashboardOut(**stats)
