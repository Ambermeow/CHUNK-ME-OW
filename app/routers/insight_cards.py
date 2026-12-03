"""学情洞察自定义卡片路由：CRUD + 排序。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import InsightCardIn, InsightCardOut, InsightReorderIn
from ..services import insight_cards as svc

router = APIRouter(prefix="/insight-cards", tags=["insight-cards"])


@router.get("", response_model=list[InsightCardOut])
def list_cards(user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    return svc.list_cards(db, user.id)


@router.post("", response_model=InsightCardOut)
def create_card(body: InsightCardIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    return svc.create_card(db, user.id, body)


@router.delete("/{card_id}")
def delete_card(card_id: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    svc.delete_card(db, user.id, card_id)
    return {"ok": True}


@router.put("/order", response_model=list[InsightCardOut])
def reorder(body: InsightReorderIn, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    return svc.reorder(db, user.id, body.ids)
