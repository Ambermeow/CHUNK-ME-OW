"""学情洞察通用引擎：维度 × 指标 分组聚合（n=1 描述性，不做显著性检验）。

观测单元 = 一个「练习日 × 词库」会话（排除 kind=template 模板会话）。
每会话派生维度（时段/运动类型/周锻炼/间隔等），按维度分组求指标均值/中位数。
eff_mem/eff_done 依赖计时（历史无 duration 的会话自动剔除并计入 meta）。
one_shot_rate/retention_next/consolidation 不依赖计时，可回溯历史。
"""
from datetime import date, datetime, timedelta, timezone
from statistics import median

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import (ExerciseLog, PracticeSession, SessionItem, WordProgress,
                      Wordlist)

# ---- 维度定义（固定类目按 order 输出；week 为动态类目）----
_EX_TYPE_ORDER = [("aerobic", "有氧"), ("anaerobic", "无氧"),
                  ("mixed", "混合"), ("none", "无锻炼"), ("unknown", "未记录")]

DIMENSIONS: dict[str, dict] = {
    "practice_slot": {
        "label": "背诵时段",
        "order": [("morning", "早上 5–12"), ("noon", "中午 12–18"),
                  ("evening", "晚上 18–5"), ("unknown", "未知时段")],
    },
    "exercise_type": {"label": "当日运动类型", "order": _EX_TYPE_ORDER},
    "exercise_yesterday": {"label": "昨日运动类型", "order": _EX_TYPE_ORDER},
    "week_active": {
        "label": "本周是否锻炼",
        "order": [("active", "本周有锻炼"), ("inactive", "本周无锻炼")],
    },
    "prev_week_active": {
        "label": "上周是否锻炼（滞后）",
        "order": [("active", "上周有锻炼"), ("inactive", "上周无锻炼")],
    },
    "week_freq": {
        "label": "本周锻炼天数",
        "order": [("0", "0 天"), ("1", "1 天"), ("2", "2 天"),
                  ("3", "3 天"), ("4+", "4 天+")],
    },
    "gap_bucket": {
        "label": "运动–背诵间隔（估算）",
        "order": [("no_exercise", "无运动"), ("same_lt3", "同日 <3h"),
                  ("same_ge3", "同日 ≥3h"), ("same_day", "同日·时段未知"),
                  ("d1", "隔夜 1 天"), ("d2_3", "2–3 天"),
                  ("d4_7", "4–7 天"), ("dgt7", "7 天以上")],
    },
    "week": {"label": "周（时间轴）", "order": [], "dynamic": True},
    "trailing14_freq": {
        "label": "近14天锻炼天数（滞后·不含当天）",
        "order": [("0-3", "0–3 天"), ("4-7", "4–7 天"), ("8-11", "8–11 天"),
                  ("12-14", "12–14 天"), ("unknown", "历史不足")],
    },
    "trailing4_weeks": {
        "label": "前4周规律锻炼周数（≥3天/周）",
        "order": [("0", "0 周"), ("1", "1 周"), ("2", "2 周"), ("3", "3 周"),
                  ("4", "4 周"), ("unknown", "历史不足")],
    },
}

# ---- 指标定义 ----
METRICS: dict[str, dict] = {
    "eff_mem": {"label": "记忆效率", "unit": "一遍过/分钟", "ratio": False,
                "needs_duration": True},
    "eff_done": {"label": "完成效率", "unit": "词/分钟", "ratio": False,
                 "needs_duration": True},
    "one_shot_rate": {"label": "一遍过率", "unit": "%", "ratio": True,
                      "needs_duration": False},
    "avg_wrong_attempts": {"label": "错词平均重复", "unit": "次", "ratio": False,
                           "needs_duration": False},
    "retention_next": {"label": "错词下次恢复率", "unit": "%", "ratio": True,
                       "needs_duration": False},
    "consolidation": {"label": "错词长期巩固率", "unit": "%", "ratio": True,
                      "needs_duration": False},
    "total": {"label": "单次词量", "unit": "词", "ratio": False,
              "needs_duration": False},
    "duration": {"label": "单次时长", "unit": "分钟", "ratio": False,
                 "needs_duration": True},
}

_SLOT_MID = {"morning": 8, "noon": 13, "evening": 20}


def _local_hour(dt: datetime | None) -> int | None:
    """started_at 存为 naive UTC（前端 toISOString），转服务器本地时区取小时。"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().hour


def _slot(hour: int | None) -> str:
    if hour is None:
        return "unknown"
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 18:
        return "noon"
    return "evening"


def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _week_active(ex_map: dict, week_start: date) -> bool:
    return any(
        (e := ex_map.get(week_start + timedelta(days=i))) is not None
        and e.type != "none"
        for i in range(7)
    )


def _week_freq(ex_map: dict, week_start: date) -> int:
    return sum(
        1 for i in range(7)
        if (e := ex_map.get(week_start + timedelta(days=i))) is not None
        and e.type != "none"
    )


def _gap_bucket(day: date, started_at: datetime | None, ex_map: dict) -> str:
    recent = None
    for d in sorted(ex_map.keys(), reverse=True):
        if d <= day and ex_map[d].type != "none":
            recent = ex_map[d]
            break
    if recent is None:
        return "no_exercise"
    dd = (day - recent.date).days
    if dd == 0:
        hour = _local_hour(started_at)
        if hour is None:
            return "same_day"
        mid = _SLOT_MID.get(recent.time_of_day, 13)
        return "same_lt3" if abs(hour - mid) < 3 else "same_ge3"
    if dd == 1:
        return "d1"
    if dd <= 3:
        return "d2_3"
    if dd <= 7:
        return "d4_7"
    return "dgt7"


def _trailing_freq(ex_map: dict, day: date, ex_min: date | None,
                   days: int = 14) -> str:
    """近 N 天（不含当天）锻炼天数分档；窗口早于记录起点 → 历史不足。"""
    if ex_min is None or day - timedelta(days=days) < ex_min:
        return "unknown"
    n = sum(1 for i in range(1, days + 1)
            if (e := ex_map.get(day - timedelta(days=i))) is not None
            and e.type != "none")
    if n <= 3:
        return "0-3"
    if n <= 7:
        return "4-7"
    if n <= 11:
        return "8-11"
    return "12-14"


def _trailing_weeks(ex_map: dict, day: date, ex_min: date | None) -> str:
    """前 4 个 ISO 周中「规律周」（≥3 天锻炼）的个数；窗口不足 → unknown。"""
    ws = _week_start(day)
    if ex_min is None or ws - timedelta(days=28) < ex_min:
        return "unknown"
    cnt = sum(1 for k in range(1, 5)
              if _week_freq(ex_map, ws - timedelta(days=7 * k)) >= 3)
    return str(cnt)


def _dimension_value(dim: str, s: PracticeSession, ex_map: dict) -> str:
    if dim == "practice_slot":
        return _slot(_local_hour(s.started_at))
    if dim == "exercise_type":
        e = ex_map.get(s.date)
        return e.type if e is not None else "unknown"
    if dim == "exercise_yesterday":
        e = ex_map.get(s.date - timedelta(days=1))
        return e.type if e is not None else "unknown"
    if dim == "week_active":
        return "active" if _week_active(ex_map, _week_start(s.date)) else "inactive"
    if dim == "prev_week_active":
        prev = _week_start(s.date) - timedelta(days=7)
        return "active" if _week_active(ex_map, prev) else "inactive"
    if dim == "week_freq":
        n = _week_freq(ex_map, _week_start(s.date))
        return str(n) if n < 4 else "4+"
    if dim == "gap_bucket":
        return _gap_bucket(s.date, s.started_at, ex_map)
    if dim == "week":
        iso = s.date.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"
    if dim == "trailing14_freq":
        return _trailing_freq(ex_map, s.date, min(ex_map) if ex_map else None)
    if dim == "trailing4_weeks":
        return _trailing_weeks(ex_map, s.date, min(ex_map) if ex_map else None)
    raise HTTPException(status_code=422, detail=f"未知维度: {dim}")


def _metric_value(metric: str, s: PracticeSession, items: list,
                  next_map: dict, prog_map: dict) -> float | None:
    if metric == "total":
        return float(s.total)
    if metric == "duration":
        return s.duration_sec / 60.0 if s.duration_sec else None
    if metric == "eff_mem":
        if not s.duration_sec or s.duration_sec <= 0:
            return None
        return s.one_shot * 60.0 / s.duration_sec
    if metric == "eff_done":
        if not s.duration_sec or s.duration_sec <= 0:
            return None
        return s.total * 60.0 / s.duration_sec
    if metric == "one_shot_rate":
        return s.one_shot / s.total if s.total > 0 else None
    if metric == "avg_wrong_attempts":
        wrong = [it.attempts for it in items if not it.one_shot]
        return sum(wrong) / len(wrong) if wrong else None
    if metric == "retention_next":
        rec = den = 0
        for it in items:
            if it.one_shot:
                continue
            nxt = next((os_ for (d, os_) in next_map.get(it.word_id, [])
                        if d > s.date), None)
            if nxt is None:
                continue
            den += 1
            rec += 1 if nxt else 0
        return rec / den if den else None
    if metric == "consolidation":
        wrong = [it for it in items if not it.one_shot]
        if not wrong:
            return None
        cons = 0
        for it in wrong:
            p = prog_map.get(it.word_id)
            if p is not None and (p.mastered or p.s4 or p.s7 or p.s15):
                cons += 1
        return cons / len(wrong)
    raise HTTPException(status_code=422, detail=f"未知指标: {metric}")


def options() -> dict:
    """供前端自定义卡下拉：维度 / 指标清单（含中文标签与单位）。"""
    return {
        "dimensions": [
            {"key": k, "label": v["label"],
             "categories": [{"key": ck, "label": cl} for ck, cl in v["order"]]}
            for k, v in DIMENSIONS.items()
        ],
        "metrics": [
            {"key": k, "label": v["label"], "unit": v["unit"],
             "ratio": v["ratio"], "needs_duration": v["needs_duration"]}
            for k, v in METRICS.items()
        ],
    }


def query(db: Session, user_id: int, dimension: str, metric: str,
          start: date | None = None, end: date | None = None,
          wordlist_id: int | None = None) -> dict:
    if dimension not in DIMENSIONS:
        raise HTTPException(status_code=422, detail=f"未知维度: {dimension}")
    if metric not in METRICS:
        raise HTTPException(status_code=422, detail=f"未知指标: {metric}")

    # 观测会话：排除模板词库
    q = (db.query(PracticeSession)
         .join(Wordlist, PracticeSession.wordlist_id == Wordlist.id)
         .filter(PracticeSession.user_id == user_id, Wordlist.kind != "template"))
    if wordlist_id is not None:
        q = q.filter(PracticeSession.wordlist_id == wordlist_id)
    if start is not None:
        q = q.filter(PracticeSession.date >= start)
    if end is not None:
        q = q.filter(PracticeSession.date <= end)
    sessions = q.order_by(PracticeSession.date).all()

    ex_map = {e.date: e for e in
              db.query(ExerciseLog).filter(ExerciseLog.user_id == user_id).all()}

    # 明细 / 下次触达 / 当前进度（retention、consolidation、avg_wrong 用）
    items_by_session: dict[int, list] = {}
    next_map: dict[int, list] = {}
    prog_map: dict[int, WordProgress] = {}
    needs_items = metric in ("avg_wrong_attempts", "retention_next", "consolidation")
    if needs_items and sessions:
        sid_list = [s.id for s in sessions]
        for it in (db.query(SessionItem)
                   .filter(SessionItem.session_id.in_(sid_list)).all()):
            items_by_session.setdefault(it.session_id, []).append(it)
    if metric == "retention_next":
        rows = (db.query(SessionItem.word_id, PracticeSession.date, SessionItem.one_shot)
                .join(PracticeSession, SessionItem.session_id == PracticeSession.id)
                .join(Wordlist, PracticeSession.wordlist_id == Wordlist.id)
                .filter(PracticeSession.user_id == user_id, Wordlist.kind != "template")
                .order_by(PracticeSession.date).all())
        for wid, d, os_ in rows:
            next_map.setdefault(wid, []).append((d, os_))
    if metric == "consolidation":
        prog_map = {p.word_id: p for p in
                    db.query(WordProgress).filter(WordProgress.user_id == user_id).all()}

    buckets: dict[str, list[float]] = {}
    excluded = 0
    no_duration = 0
    for s in sessions:
        if METRICS[metric]["needs_duration"] and not s.duration_sec:
            no_duration += 1
        val = _metric_value(metric, s, items_by_session.get(s.id, []),
                            next_map, prog_map)
        if val is None:
            excluded += 1
            continue
        key = _dimension_value(dimension, s, ex_map)
        buckets.setdefault(key, []).append(val)

    spec = DIMENSIONS[dimension]
    if spec.get("dynamic"):
        keys = sorted(buckets.keys())
        labels = {k: k for k in keys}
    else:
        keys = [k for k, _ in spec["order"]]
        labels = dict(spec["order"])
    groups = []
    for k in keys:
        vals = buckets.get(k, [])
        groups.append({
            "key": k, "label": labels.get(k, k), "n": len(vals),
            "mean": round(sum(vals) / len(vals), 4) if vals else None,
            "median": round(median(vals), 4) if vals else None,
        })

    return {
        "dimension": dimension, "metric": metric,
        "dimension_label": spec["label"],
        "metric_label": METRICS[metric]["label"],
        "unit": METRICS[metric]["unit"], "ratio": METRICS[metric]["ratio"],
        "groups": groups,
        "meta": {
            "sessions": len(sessions),
            "used": len(sessions) - excluded,
            "excluded": excluded,
            "no_duration": no_duration,
            "needs_duration": METRICS[metric]["needs_duration"],
        },
    }
