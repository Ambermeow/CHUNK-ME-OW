"""按天锻炼记录路由（学情洞察数据源）。"""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import ExerciseBatchIn, ExerciseIn, ExerciseOut
from ..services import exercise as ex_svc

router = APIRouter(prefix="/exercise", tags=["exercise"])


@router.get("", response_model=list[ExerciseOut])
def list_exercise(start: date | None = Query(default=None),
                  end: date | None = Query(default=None),
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    return ex_svc.list_exercise(db, user.id, start, end)


@router.post("", response_model=ExerciseOut)
def upsert_exercise(body: ExerciseIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    return ex_svc.upsert_exercise(db, user.id, body)


@router.delete("/{day}")
def delete_exercise(day: date, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    ex_svc.delete_exercise(db, user.id, day)
    return {"ok": True}


@router.post("/batch")
def batch_exercise(body: ExerciseBatchIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    return ex_svc.batch_exercise(db, user.id, body.items)