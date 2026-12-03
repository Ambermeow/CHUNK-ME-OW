"""学情洞察分析路由：通用 query 引擎 + 维度/指标选项。"""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..services import analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/options")
def options(user: User = Depends(get_current_user)):
    return analytics.options()


@router.get("/query")
def query(dimension: str = Query(...), metric: str = Query(...),
          start: date | None = Query(default=None),
          end: date | None = Query(default=None),
          wordlist_id: int | None = Query(default=None),
          user: User = Depends(get_current_user),
          db: Session = Depends(get_db)):
    return analytics.query(db, user.id, dimension, metric, start, end, wordlist_id)
