"""按天锻炼记录：查询 / upsert / 删除 / 口述批量回填。"""
from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import ExerciseLog
from ..schemas import ExerciseIn


def _to_out(e: ExerciseLog) -> dict:
    return {"date": e.date, "type": e.type, "time_of_day": e.time_of_day,
            "duration_min": e.duration_min, "note": e.note, "source": e.source}


def _upsert(db: Session, user_id: int, item: ExerciseIn) -> ExerciseLog:
    e = (db.query(ExerciseLog)
         .filter(ExerciseLog.user_id == user_id, ExerciseLog.date == item.date)
         .one_or_none())
    if e is None:
        e = ExerciseLog(user_id=user_id, date=item.date)
        db.add(e)
    e.type = item.type
    e.time_of_day = item.time_of_day
    e.duration_min = item.duration_min
    e.note = item.note
    e.source = item.source
    return e


def list_exercise(db: Session, user_id: int, start: date | None,
                  end: date | None) -> list[dict]:
    q = db.query(ExerciseLog).filter(ExerciseLog.user_id == user_id)
    if start is not None:
        q = q.filter(ExerciseLog.date >= start)
    if end is not None:
        q = q.filter(ExerciseLog.date <= end)
    return [_to_out(e) for e in q.order_by(ExerciseLog.date).all()]


def upsert_exercise(db: Session, user_id: int, item: ExerciseIn) -> dict:
    e = _upsert(db, user_id, item)
    db.commit()
    db.refresh(e)
    return _to_out(e)


def delete_exercise(db: Session, user_id: int, day: date) -> None:
    e = (db.query(ExerciseLog)
         .filter(ExerciseLog.user_id == user_id, ExerciseLog.date == day)
         .one_or_none())
    if e is None:
        raise HTTPException(status_code=404, detail="当日无锻炼记录")
    db.delete(e)
    db.commit()


def batch_exercise(db: Session, user_id: int, items: list[ExerciseIn]) -> dict:
    """口述回填：强制 source=recalled，按 user+date upsert，单次提交。"""
    for item in items:
        _upsert(db, user_id, item.model_copy(update={"source": "recalled"}))
    db.commit()
    return {"upserted": len(items)}