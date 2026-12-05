"""WE 范文背诵：导入 / 列表 / 今日队列 / 整篇批改 / 提交 / 管理。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import practice_today
from ..database import get_db
from ..deps import get_current_user
from ..models import Essay, User
from ..schemas import (EssayCommitIn, EssayDetailOut, EssayGradeIn, EssayIn,
                       EssayOut, EssaySubmitIn, EssaySubmitResult, EssayUpdateIn)
from ..services import essays as svc

router = APIRouter(prefix="/essays", tags=["essays"])


@router.post("", response_model=EssayOut)
def create(body: EssayIn, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    paras = [p.strip() for p in body.paragraphs]
    if any(not p or len(p) > 2000 for p in paras):
        raise HTTPException(status_code=422, detail="段落需非空且≤2000字符")
    e = svc.create_essay(db, user.id, body.title.strip(), paras,
                         prompt=(body.prompt or "").strip() or None)
    return EssayOut(id=e.id, title=e.title, prompt=e.prompt, added_on=e.added_on,
                    status="D0", paragraphs=len(paras))


@router.get("", response_model=list[EssayOut])
def list_essays(user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    return [EssayOut(**r) for r in svc.list_essays(db, user.id)]


@router.get("/today")
def today(user: User = Depends(get_current_user),
          db: Session = Depends(get_db)):
    return svc.get_today(db, user.id, practice_today())


@router.post("/grade")
def grade(body: EssayGradeIn, user: User = Depends(get_current_user),
          db: Session = Depends(get_db)):
    return svc.grade(db, user.id, body.essay_id, body.user_text,
                     paragraph_texts=body.paragraph_texts,
                     paragraph_index=body.paragraph_index)


@router.post("/today/submit")
def submit(body: EssaySubmitIn, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    day = body.date or practice_today()
    return svc.submit(db, user.id, day, body.results,
                      started_at=body.started_at, duration_sec=body.duration_sec)


@router.post("/{essay_id}/commit")
def commit_one(essay_id: int, body: EssayCommitIn,
               user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    """单篇过关即落库（每段≥90% 触发），不等整队手动提交。"""
    e = db.get(Essay, essay_id)
    if e is None or e.user_id != user.id:
        raise HTTPException(status_code=404, detail="范文不存在")
    r = EssaySubmitResult(essay_id=essay_id, user_text=body.user_text,
                          paragraph_texts=body.paragraph_texts, attempts=body.attempts,
                          started_at=body.started_at, duration_sec=body.duration_sec)
    return svc.submit(db, user.id, practice_today(), [r])


@router.get("/{essay_id}", response_model=EssayDetailOut)
def get_essay(essay_id: int, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    return EssayDetailOut(**svc.get_essay_detail(db, user.id, essay_id))


@router.put("/{essay_id}", response_model=EssayDetailOut)
def update_essay(essay_id: int, body: EssayUpdateIn,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    paras = [p.strip() for p in body.paragraphs]
    if any(not p or len(p) > 2000 for p in paras):
        raise HTTPException(status_code=422, detail="段落需非空且≤2000字符")
    return EssayDetailOut(**svc.update_essay(
        db, user.id, essay_id, body.title.strip(),
        (body.prompt or "").strip() or None, paras))


@router.delete("/{essay_id}")
def delete_essay(essay_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    svc.delete_essay(db, user.id, essay_id)
    return {"ok": True}
