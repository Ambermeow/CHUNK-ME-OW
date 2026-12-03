"""学情洞察自定义卡片：CRUD + 排序（配置持久化，按 user 隔离）。"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import InsightCard
from ..schemas import InsightCardIn
from .analytics import DIMENSIONS, METRICS


def _to_out(c: InsightCard) -> dict:
    return {"id": c.id, "title": c.title, "dimension": c.dimension,
            "metric": c.metric, "filters": c.filters, "sort": c.sort,
            "preset_key": c.preset_key}


def list_cards(db: Session, user_id: int) -> list[dict]:
    rows = (db.query(InsightCard).filter(InsightCard.user_id == user_id)
            .order_by(InsightCard.sort, InsightCard.id).all())
    return [_to_out(c) for c in rows]


def create_card(db: Session, user_id: int, body: InsightCardIn) -> dict:
    if body.dimension not in DIMENSIONS:
        raise HTTPException(status_code=422, detail=f"未知维度: {body.dimension}")
    if body.metric not in METRICS:
        raise HTTPException(status_code=422, detail=f"未知指标: {body.metric}")
    max_sort = (db.query(InsightCard.sort).filter(InsightCard.user_id == user_id)
                .order_by(InsightCard.sort.desc()).first())
    c = InsightCard(user_id=user_id, title=body.title, dimension=body.dimension,
                    metric=body.metric, filters=body.filters,
                    preset_key=body.preset_key,
                    sort=(max_sort[0] + 1) if max_sort else 0)
    db.add(c)
    db.commit()
    db.refresh(c)
    return _to_out(c)


def delete_card(db: Session, user_id: int, card_id: int) -> None:
    c = (db.query(InsightCard)
         .filter(InsightCard.id == card_id, InsightCard.user_id == user_id)
         .one_or_none())
    if c is None:
        raise HTTPException(status_code=404, detail="卡片不存在")
    db.delete(c)
    db.commit()


def reorder(db: Session, user_id: int, ids: list[int]) -> list[dict]:
    cards = {c.id: c for c in
             db.query(InsightCard).filter(InsightCard.user_id == user_id).all()}
    for idx, cid in enumerate(ids):
        if cid in cards:
            cards[cid].sort = idx
    db.commit()
    return list_cards(db, user_id)
