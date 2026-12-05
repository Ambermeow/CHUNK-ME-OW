"""WE 范文背诵：选篇队列（镜像 ebbinghaus）+ 整篇批改 + 提交推进。"""
from datetime import date, datetime

from fastapi import HTTPException
from sqlalchemy import and_
from sqlalchemy.orm import Session

from ..config import (ESSAY_PARA_ACC, ESSAY_PARA_SIM_THR, INTERVALS,
                      MAX_REVIEW_PER_DAY, NEW_ESSAYS_PER_DAY)
from ..models import (Essay, EssayParagraph, EssayProgress, EssaySession,
                      EssaySessionItem)
from . import essay_align as A
from .ebbinghaus import _STAGE_ATTRS, word_status


def _rows(db: Session, user_id: int):
    return (
        db.query(Essay, EssayProgress)
        .outerjoin(EssayProgress, and_(EssayProgress.essay_id == Essay.id,
                                       EssayProgress.user_id == user_id))
        .filter(Essay.user_id == user_id, Essay.valid_flag.is_(True))
        .order_by(Essay.id).all()
    )


def _paras(db: Session, essay_id: int) -> list[str]:
    return [p.text for p in db.query(EssayParagraph)
            .filter(EssayParagraph.essay_id == essay_id)
            .order_by(EssayParagraph.sort).all()]


def list_essays(db: Session, user_id: int) -> list[dict]:
    return [{"id": e.id, "title": e.title, "prompt": e.prompt,
             "added_on": e.added_on.isoformat(),
             "status": word_status(p), "paragraphs": len(_paras(db, e.id))}
            for e, p in _rows(db, user_id)]


def get_essay_detail(db: Session, user_id: int, essay_id: int) -> dict:
    e = db.get(Essay, essay_id)
    if e is None or e.user_id != user_id:
        raise HTTPException(status_code=404, detail="范文不存在")
    p = (db.query(EssayProgress)
         .filter(EssayProgress.user_id == user_id,
                 EssayProgress.essay_id == essay_id).one_or_none())
    return {"id": e.id, "title": e.title, "prompt": e.prompt,
            "added_on": e.added_on.isoformat(),
            "status": word_status(p), "paragraphs": _paras(db, e.id)}


def update_essay(db: Session, user_id: int, essay_id: int,
                 title: str, prompt: str | None, paragraphs: list[str]) -> dict:
    e = db.get(Essay, essay_id)
    if e is None or e.user_id != user_id:
        raise HTTPException(status_code=404, detail="范文不存在")
    e.title = title
    e.prompt = prompt
    db.query(EssayParagraph).filter(
        EssayParagraph.essay_id == essay_id).delete()
    db.flush()
    for i, t in enumerate(paragraphs):
        db.add(EssayParagraph(essay_id=essay_id, sort=i, text=t))
    db.commit()
    return get_essay_detail(db, user_id, essay_id)


def delete_essay(db: Session, user_id: int, essay_id: int):
    e = db.get(Essay, essay_id)
    if e is None or e.user_id != user_id:
        raise HTTPException(status_code=404, detail="范文不存在")
    db.query(EssayParagraph).filter(
        EssayParagraph.essay_id == essay_id).delete()
    db.query(EssayProgress).filter(
        EssayProgress.essay_id == essay_id).delete()
    db.query(EssaySessionItem).filter(
        EssaySessionItem.essay_id == essay_id).delete()
    db.delete(e)
    db.commit()


def create_essay(db: Session, user_id: int, title: str,
                 paragraphs: list[str], prompt: str | None = None) -> Essay:
    e = Essay(user_id=user_id, title=title, prompt=prompt, added_on=date.today())
    db.add(e)
    db.flush()
    for i, t in enumerate(paragraphs):
        db.add(EssayParagraph(essay_id=e.id, sort=i, text=t))
    db.commit()
    return e


def _new_started_on(db: Session, user_id: int, due: date) -> int:
    return (
        db.query(EssayProgress)
        .join(Essay, EssayProgress.essay_id == Essay.id)
        .filter(Essay.user_id == user_id, Essay.valid_flag.is_(True),
                EssayProgress.started_on == due).count()
    )


def essay_select_queue(db: Session, user_id: int, due: date):
    """(review, new)：回炉优先、cycle 按间隔到期、新篇独立名额 2−当天已开。"""
    cap = max(0, NEW_ESSAYS_PER_DAY - _new_started_on(db, user_id, due))
    daily, cycle_due, new_pool = [], [], []
    for e, p in _rows(db, user_id):
        if p is None or not p.started:
            new_pool.append(e)
            continue
        if p.phase == "daily":
            daily.append(e)
            continue
        if p.phase == "cycle":
            for k, attr in zip(INTERVALS, _STAGE_ATTRS):
                if not getattr(p, attr):
                    base = p.last_done or p.cycle_start or e.added_on or due
                    if (due - base).days >= int(k):
                        cycle_due.append(e)
                    break
    ds = {e.id for e in daily}
    review = daily + [e for e in cycle_due if e.id not in ds][
        : max(0, MAX_REVIEW_PER_DAY - len(daily))]
    return review, new_pool[:cap]


def _payload(db: Session, e: Essay, status: str) -> dict:
    return {"id": e.id, "title": e.title, "prompt": e.prompt, "status": status,
            "paragraphs": _paras(db, e.id)}


def get_today(db: Session, user_id: int, due: date) -> dict:
    review, new = essay_select_queue(db, user_id, due)
    pmap = {e.id: p for e, p in _rows(db, user_id)}
    sess = (db.query(EssaySession)
            .filter(EssaySession.user_id == user_id, EssaySession.date == due)
            .one_or_none())
    committed = []
    done_payloads = []
    if sess is not None:
        committed = [it.essay_id for it in
                     db.query(EssaySessionItem)
                     .filter(EssaySessionItem.session_id == sess.id,
                             EssaySessionItem.one_shot == True).all()]
        in_queue = {e.id for e in review + new}
        for e, p in _rows(db, user_id):
            if e.id in committed and e.id not in in_queue:
                done_payloads.append(_payload(db, e, word_status(p)))
    return {
        "date": due.isoformat(),
        "new": [_payload(db, e, word_status(pmap.get(e.id))) for e in new],
        "review": [_payload(db, e, word_status(pmap.get(e.id))) for e in review],
        "done": done_payloads,
        "committed": committed,
        "submitted": None if sess is None else {
            "total": sess.total, "one_shot": sess.one_shot, "retry": sess.retry},
    }


def _grade_paras(db: Session, essay_id: int, user_text: str,
                 paragraph_texts: list | None = None,
                 paragraph_index: int | None = None) -> dict:
    refs = _paras(db, essay_id)
    if paragraph_texts is not None:
        if paragraph_index is not None:
            if not (0 <= paragraph_index < len(refs)):
                raise HTTPException(status_code=422, detail="段索引越界")
            u = paragraph_texts[0] if paragraph_texts else ""
            one = A.grade_paragraphs([refs[paragraph_index]], [u])
            res = {"paragraphs": one["paragraphs"], "extra": [],
                   "overall_acc": one["overall_acc"], "matched": 1}
            res["paragraphs"][0]["index"] = paragraph_index
        else:
            res = A.grade_paragraphs(refs, paragraph_texts)
    else:
        res = A.align_essay(refs, user_text, ESSAY_PARA_SIM_THR)
    res["one_shot"] = bool(res["paragraphs"]) and all(
        p["acc"] >= ESSAY_PARA_ACC for p in res["paragraphs"])
    res["para_acc_thr"] = ESSAY_PARA_ACC
    return res


def grade(db: Session, user_id: int, essay_id: int, user_text: str,
          paragraph_texts: list | None = None,
          paragraph_index: int | None = None) -> dict:
    e = db.get(Essay, essay_id)
    if e is None or e.user_id != user_id:
        raise HTTPException(status_code=404, detail="范文不存在")
    return _grade_paras(db, essay_id, user_text, paragraph_texts, paragraph_index)


def submit(db: Session, user_id: int, day: date, results: list,
           started_at: datetime | None = None,
           duration_sec: int | None = None) -> dict:
    one_shot_cnt = 0
    items = []
    for r in results:
        e = db.get(Essay, r.essay_id)
        if e is None or e.user_id != user_id:
            raise HTTPException(status_code=422, detail=f"范文不存在: {r.essay_id}")
        res = _grade_paras(db, e.id, r.user_text,
                           paragraph_texts=r.paragraph_texts)
        one_shot = res["one_shot"]
        if one_shot:
            one_shot_cnt += 1
        p = (db.query(EssayProgress)
             .filter(EssayProgress.user_id == user_id,
                     EssayProgress.essay_id == e.id).one_or_none())
        if p is None:
            p = EssayProgress(user_id=user_id, essay_id=e.id, started=False,
                              s1=False, s2=False, s4=False, s7=False, s15=False,
                              mastered=False)
            db.add(p)
            db.flush()
        sb = word_status(p)
        if not p.started:
            p.started_on = day
        p.started = True
        if one_shot:
            p.last_done = day
            if p.phase == "cycle":
                for attr in _STAGE_ATTRS:
                    if not getattr(p, attr):
                        setattr(p, attr, True)
                        break
                p.mastered = all(getattr(p, a) for a in _STAGE_ATTRS)
            else:
                p.phase = "cycle"
                p.cycle_start = day
                for attr in _STAGE_ATTRS:
                    setattr(p, attr, False)
                p.mastered = False
        else:
            p.phase = "daily"
            for attr in _STAGE_ATTRS:
                setattr(p, attr, False)
            p.mastered = False
            p.cycle_start = None
        items.append((e, r, one_shot, sb, word_status(p), res))

    sess = (db.query(EssaySession)
            .filter(EssaySession.user_id == user_id, EssaySession.date == day)
            .one_or_none())
    if sess is None:
        sess = EssaySession(user_id=user_id, date=day)
        db.add(sess)
        db.flush()
    else:
        db.query(EssaySessionItem).filter(
            EssaySessionItem.session_id == sess.id).delete()
        db.flush()
    sess.total = len(results)
    sess.one_shot = one_shot_cnt
    sess.retry = len(results) - one_shot_cnt
    if started_at is not None and sess.started_at is None:
        sess.started_at = started_at
    if duration_sec is not None:
        sess.duration_sec = duration_sec
    for e, r, os_, sb, sa, res in items:
        db.add(EssaySessionItem(
            session_id=sess.id, essay_id=e.id, attempts=r.attempts,
            one_shot=os_, accuracy=res["overall_acc"],
            status_before=sb, status_after=sa,
            started_at=r.started_at, duration_sec=r.duration_sec,
            detail={"paragraphs": res["paragraphs"], "extra": res["extra"]}))
    db.commit()
    return {"date": day, "total": len(results),
            "one_shot": one_shot_cnt, "retry": len(results) - one_shot_cnt}
