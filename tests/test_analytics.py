"""Phase 2 验收：学情洞察引擎（维度×指标）+ 自定义卡片 CRUD。

直接造会话/运动数据，验证算术与分组口径；时区无关（本地小时→UTC 往返）。
"""
from datetime import date, datetime, timedelta, timezone

from conftest import first_wl, register

from app.database import SessionLocal
from app.models import (ExerciseLog, InsightCard, PracticeSession, SessionItem,
                        Word, WordProgress, Wordlist)

ANCHOR = date(2026, 11, 4)
MON = ANCHOR - timedelta(days=ANCHOR.weekday())   # 该周周一


def _utc(day: date, hour: int) -> datetime:
    """本地小时 → aware UTC（落库为 naive UTC，引擎再转回本地，时区无关）。"""
    return datetime(day.year, day.month, day.day, hour).astimezone(timezone.utc)


def _import(client, hdr, words):
    r = client.post("/api/vocab/import", headers=hdr,
                    json={"words": [{"word": w, "cn": f"释义{w}"} for w in words]})
    assert r.status_code == 200, r.text


def _uid(client, hdr):
    return client.get("/api/auth/me", headers=hdr).json()["id"]


def _mk_session(uid, wl_id, day, total, one_shot, hour=None, duration=None):
    with SessionLocal() as db:
        s = PracticeSession(
            user_id=uid, wordlist_id=wl_id, date=day, total=total,
            one_shot=one_shot, retry=total - one_shot,
            started_at=_utc(day, hour) if hour is not None else None,
            duration_sec=duration)
        db.add(s)
        db.commit()
        db.refresh(s)
        return s.id


def _mk_ex(uid, day, typ, tod=None):
    with SessionLocal() as db:
        db.add(ExerciseLog(user_id=uid, date=day, type=typ, time_of_day=tod))
        db.commit()


def _groups(j):
    return {g["key"]: g for g in j["groups"]}


def test_eff_mem_slot_and_no_duration(client):
    """eff_mem=一遍过/分钟；早/晚分组；历史无时长剔除并计 meta。"""
    _, hdr = register(client, "an1@example.com")
    uid, wl = _uid(client, hdr), first_wl(client, hdr)["id"]
    d1, d2, d3 = MON + timedelta(days=1), MON + timedelta(days=2), MON + timedelta(days=3)
    _mk_session(uid, wl, d1, 10, 8, hour=9, duration=600)    # 早 0.8/min
    _mk_session(uid, wl, d2, 10, 6, hour=20, duration=600)   # 晚 0.6/min
    _mk_session(uid, wl, d3, 10, 5)                          # 历史无计时

    j = client.get("/api/analytics/query", headers=hdr,
                   params={"dimension": "practice_slot", "metric": "eff_mem"}).json()
    g = _groups(j)
    assert g["morning"]["n"] == 1 and abs(g["morning"]["mean"] - 0.8) < 1e-6
    assert g["evening"]["n"] == 1 and abs(g["evening"]["mean"] - 0.6) < 1e-6
    assert j["meta"]["sessions"] == 3 and j["meta"]["excluded"] == 1
    assert j["meta"]["no_duration"] == 1

    r = client.get("/api/analytics/query", headers=hdr,
                   params={"dimension": "practice_slot", "metric": "one_shot_rate"}).json()
    rg = _groups(r)
    assert abs(rg["morning"]["mean"] - 0.8) < 1e-6
    assert abs(rg["evening"]["mean"] - 0.6) < 1e-6
    assert rg["unknown"]["n"] == 1 and abs(rg["unknown"]["mean"] - 0.5) < 1e-6
    assert r["meta"]["excluded"] == 0


def test_exercise_type_grouping(client):
    """当日运动类型分组：aerobic/anaerobic/none/unknown。"""
    _, hdr = register(client, "an2@example.com")
    uid, wl = _uid(client, hdr), first_wl(client, hdr)["id"]
    days = [MON + timedelta(days=i) for i in range(4)]
    _mk_session(uid, wl, days[0], 10, 9)
    _mk_session(uid, wl, days[1], 10, 7)
    _mk_session(uid, wl, days[2], 10, 5)
    _mk_session(uid, wl, days[3], 10, 3)
    _mk_ex(uid, days[0], "aerobic")
    _mk_ex(uid, days[1], "anaerobic")
    _mk_ex(uid, days[2], "none")
    # days[3] 无记录 → unknown

    j = client.get("/api/analytics/query", headers=hdr,
                   params={"dimension": "exercise_type", "metric": "one_shot_rate"}).json()
    g = _groups(j)
    assert abs(g["aerobic"]["mean"] - 0.9) < 1e-6
    assert abs(g["anaerobic"]["mean"] - 0.7) < 1e-6
    assert abs(g["none"]["mean"] - 0.5) < 1e-6
    assert abs(g["unknown"]["mean"] - 0.3) < 1e-6


def test_week_active_prev_week_and_freq(client):
    """本周锻炼/上周锻炼（滞后）/本周锻炼天数 分组。"""
    _, hdr = register(client, "an3@example.com")
    uid, wl = _uid(client, hdr), first_wl(client, hdr)["id"]
    w1a, w1b = MON + timedelta(days=1), MON + timedelta(days=3)   # 第一周
    w2a = MON + timedelta(days=8)                                 # 第二周
    _mk_session(uid, wl, w1a, 10, 8)
    _mk_session(uid, wl, w1b, 10, 6)
    _mk_session(uid, wl, w2a, 10, 4)
    _mk_ex(uid, MON, "aerobic")          # 第一周 2 天锻炼
    _mk_ex(uid, MON + timedelta(days=2), "mixed")

    wa = _groups(client.get("/api/analytics/query", headers=hdr,
                 params={"dimension": "week_active", "metric": "one_shot_rate"}).json())
    assert wa["active"]["n"] == 2 and abs(wa["active"]["mean"] - 0.7) < 1e-6
    assert wa["inactive"]["n"] == 1 and abs(wa["inactive"]["mean"] - 0.4) < 1e-6

    pw = _groups(client.get("/api/analytics/query", headers=hdr,
                 params={"dimension": "prev_week_active", "metric": "one_shot_rate"}).json())
    # 第二周会话：上周（第一周）有锻炼 → active；第一周会话：上上周无 → inactive
    assert pw["active"]["n"] == 1 and abs(pw["active"]["mean"] - 0.4) < 1e-6
    assert pw["inactive"]["n"] == 2 and abs(pw["inactive"]["mean"] - 0.7) < 1e-6

    wf = _groups(client.get("/api/analytics/query", headers=hdr,
                 params={"dimension": "week_freq", "metric": "one_shot_rate"}).json())
    assert wf["2"]["n"] == 2 and wf["0"]["n"] == 1


def test_gap_bucket(client):
    """运动–背诵间隔粗分桶：同日<3h / 隔夜 / 无运动。"""
    _, hdr = register(client, "an4@example.com")
    uid, wl = _uid(client, hdr), first_wl(client, hdr)["id"]
    d_same = MON + timedelta(days=1)
    d_next = MON + timedelta(days=2)
    d_none = MON + timedelta(days=5)
    _mk_ex(uid, d_same, "aerobic", "morning")   # 中点 8
    _mk_session(uid, wl, d_same, 10, 8, hour=9, duration=600)   # |9-8|=1 <3h
    _mk_session(uid, wl, d_next, 10, 6, hour=9, duration=600)   # 隔夜 1 天
    _mk_session(uid, wl, d_none, 10, 4, hour=9, duration=600)   # 最近运动 d_same → 4 天

    g = _groups(client.get("/api/analytics/query", headers=hdr,
                params={"dimension": "gap_bucket", "metric": "one_shot_rate"}).json())
    assert g["same_lt3"]["n"] == 1
    assert g["d1"]["n"] == 1
    assert g["d4_7"]["n"] == 1


def test_template_session_excluded(client):
    """模板词库会话排除出洞察。"""
    _, hdr = register(client, "an5@example.com")
    uid = _uid(client, hdr)
    with SessionLocal() as db:
        twl = Wordlist(user_id=uid, name="tpl_x", kind="template", created_on=date.today())
        db.add(twl)
        db.commit()
        db.refresh(twl)
        db.add(PracticeSession(user_id=uid, wordlist_id=twl.id, date=MON,
                               total=10, one_shot=10, duration_sec=600))
        db.commit()
    j = client.get("/api/analytics/query", headers=hdr,
                   params={"dimension": "exercise_type", "metric": "eff_mem"}).json()
    assert j["meta"]["sessions"] == 0


def test_retention_next(client):
    """错词下次触达恢复率：D1 错词 D2 一遍过 → 1.0。"""
    _, hdr = register(client, "an6@example.com")
    uid, wl = _uid(client, hdr), first_wl(client, hdr)["id"]
    _import(client, hdr, ["ret1", "ret2"])
    d1, d2 = MON + timedelta(days=1), MON + timedelta(days=2)
    _mk_ex(uid, d1, "aerobic")
    client.post("/api/today/submit", headers=hdr,
                json={"date": d1.isoformat(), "wordlist_id": wl,
                      "results": [{"word": "ret1", "attempts": 2, "errors": ["ret1x"]},
                                  {"word": "ret2", "attempts": 1, "errors": []}]})
    client.post("/api/today/submit", headers=hdr,
                json={"date": d2.isoformat(), "wordlist_id": wl,
                      "results": [{"word": "ret1", "attempts": 1, "errors": []},
                                  {"word": "ret2", "attempts": 1, "errors": []}]})
    g = _groups(client.get("/api/analytics/query", headers=hdr,
                params={"dimension": "exercise_type", "metric": "retention_next"}).json())
    assert g["aerobic"]["n"] == 1 and abs(g["aerobic"]["mean"] - 1.0) < 1e-6


def test_consolidation(client):
    """错词长期巩固率：错词如今达 s4 → 1.0。"""
    _, hdr = register(client, "an7@example.com")
    uid, wl = _uid(client, hdr), first_wl(client, hdr)["id"]
    _import(client, hdr, ["con1"])
    d1 = MON + timedelta(days=1)
    _mk_ex(uid, d1, "aerobic")
    client.post("/api/today/submit", headers=hdr,
                json={"date": d1.isoformat(), "wordlist_id": wl,
                      "results": [{"word": "con1", "attempts": 3, "errors": ["con1x"]}]})
    with SessionLocal() as db:
        w = db.query(Word).filter(Word.user_id == uid, Word.word == "con1").one()
        p = db.query(WordProgress).filter(WordProgress.user_id == uid,
                                          WordProgress.word_id == w.id).one()
        p.s4 = True
        db.commit()
    g = _groups(client.get("/api/analytics/query", headers=hdr,
                params={"dimension": "exercise_type", "metric": "consolidation"}).json())
    assert g["aerobic"]["n"] == 1 and abs(g["aerobic"]["mean"] - 1.0) < 1e-6


def test_avg_wrong_attempts(client):
    """错词平均重复次数 = 错词 attempts 均值。"""
    _, hdr = register(client, "an8@example.com")
    uid, wl = _uid(client, hdr), first_wl(client, hdr)["id"]
    _import(client, hdr, ["aw1", "aw2", "aw3"])
    d1 = MON + timedelta(days=1)
    sid = _mk_session(uid, wl, d1, 3, 1)
    with SessionLocal() as db:
        wmap = {w.word: w.id for w in
                db.query(Word).filter(Word.user_id == uid, Word.wordlist_id == wl).all()}
        db.add(SessionItem(session_id=sid, word_id=wmap["aw1"], attempts=3, one_shot=False))
        db.add(SessionItem(session_id=sid, word_id=wmap["aw2"], attempts=5, one_shot=False))
        db.add(SessionItem(session_id=sid, word_id=wmap["aw3"], attempts=1, one_shot=True))
        db.commit()
    g = _groups(client.get("/api/analytics/query", headers=hdr,
                params={"dimension": "exercise_type", "metric": "avg_wrong_attempts"}).json())
    assert g["unknown"]["n"] == 1 and abs(g["unknown"]["mean"] - 4.0) < 1e-6


def test_query_validation_and_filters(client):
    """非法维度/指标 422；wordlist_id 过滤生效。"""
    _, hdr = register(client, "an9@example.com")
    uid, wl = _uid(client, hdr), first_wl(client, hdr)["id"]
    _mk_session(uid, wl, MON, 10, 8, hour=9, duration=600)
    assert client.get("/api/analytics/query", headers=hdr,
                      params={"dimension": "bogus", "metric": "eff_mem"}).status_code == 422
    assert client.get("/api/analytics/query", headers=hdr,
                      params={"dimension": "practice_slot", "metric": "bogus"}).status_code == 422
    j = client.get("/api/analytics/query", headers=hdr,
                   params={"dimension": "practice_slot", "metric": "eff_mem",
                           "wordlist_id": wl}).json()
    assert j["meta"]["sessions"] == 1
    j2 = client.get("/api/analytics/query", headers=hdr,
                    params={"dimension": "practice_slot", "metric": "eff_mem",
                            "wordlist_id": wl + 9999}).json()
    assert j2["meta"]["sessions"] == 0


def test_trailing_lagged_dimensions(client):
    """滞后累积暴露：近14天锻炼天数分档 + 历史不足剔除；前4周规律周计数。"""
    _, hdr = register(client, "an11@example.com")
    uid, wl = _uid(client, hdr), first_wl(client, hdr)["id"]
    for i in range(14):                      # MON..MON+13 全有氧
        _mk_ex(uid, MON + timedelta(days=i), "aerobic")
    _mk_session(uid, wl, MON + timedelta(days=14), 10, 8)   # 近14天=14 → 12-14
    _mk_session(uid, wl, MON + timedelta(days=7), 10, 6)    # 窗口早于起点 → unknown
    g = _groups(client.get("/api/analytics/query", headers=hdr,
                params={"dimension": "trailing14_freq", "metric": "one_shot_rate"}).json())
    assert g["12-14"]["n"] == 1 and g["unknown"]["n"] == 1

    _, hdr2 = register(client, "an12@example.com")
    uid2, wl2 = _uid(client, hdr2), first_wl(client, hdr2)["id"]
    for wk in (1, 2, 4):                     # 第1/2/4周规律(3天)，第3周不规律
        for i in range(3):
            _mk_ex(uid2, MON + timedelta(days=7 * wk + i), "aerobic")
    _mk_session(uid2, wl2, MON + timedelta(days=35), 10, 8)  # 前4周规律周=3
    g2 = _groups(client.get("/api/analytics/query", headers=hdr2,
                 params={"dimension": "trailing4_weeks", "metric": "one_shot_rate"}).json())
    assert g2["3"]["n"] == 1


def test_insight_card_crud_and_order(client):
    """自定义卡片增删排序持久化。"""
    _, hdr = register(client, "an10@example.com")
    body = {"title": "早vs晚效率", "dimension": "practice_slot", "metric": "eff_mem",
            "filters": {"wordlist_id": None, "start": None, "end": None}}
    c1 = client.post("/api/insight-cards", headers=hdr, json=body)
    assert c1.status_code == 200, c1.text
    c2 = client.post("/api/insight-cards", headers=hdr,
                     json={"title": "有氧记忆", "dimension": "exercise_type",
                           "metric": "retention_next"}).json()
    lst = client.get("/api/insight-cards", headers=hdr).json()
    assert len(lst) == 2 and lst[0]["sort"] == 0 and lst[1]["sort"] == 1
    # 非法维度
    assert client.post("/api/insight-cards", headers=hdr,
                       json={"title": "x", "dimension": "bogus", "metric": "eff_mem"}
                       ).status_code == 422
    # 排序反转
    order = client.put("/api/insight-cards/order", headers=hdr,
                       json={"ids": [c2["id"], c1.json()["id"]]}).json()
    assert order[0]["id"] == c2["id"] and order[0]["sort"] == 0
    # 删除
    assert client.delete(f"/api/insight-cards/{c1.json()['id']}",
                         headers=hdr).status_code == 200
    assert client.delete(f"/api/insight-cards/{c1.json()['id']}",
                         headers=hdr).status_code == 404
    assert len(client.get("/api/insight-cards", headers=hdr).json()) == 1
    with SessionLocal() as db:
        assert db.query(InsightCard).count() >= 1
