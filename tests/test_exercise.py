"""Phase 1 采集验收：锻炼记录 CRUD/口述回填 + 背诵计时落库。"""
from datetime import date, datetime, timedelta, timezone

from conftest import first_wl, register

from app.database import SessionLocal
from app.models import ExerciseLog, PracticeSession


def _import(client, hdr, words):
    r = client.post("/api/vocab/import", headers=hdr,
                    json={"words": [{"word": w, "cn": f"释义{w}"} for w in words]})
    assert r.status_code == 200, r.text


def test_exercise_upsert_idempotent(client):
    """同日重复 POST 覆盖不新增；默认 source=logged。"""
    _, hdr = register(client, "ex1@example.com")
    today = date.today()
    body = {"date": today.isoformat(), "type": "aerobic",
            "time_of_day": "morning", "duration_min": 30}
    r = client.post("/api/exercise", headers=hdr, json=body)
    assert r.status_code == 200, r.text
    assert r.json()["type"] == "aerobic" and r.json()["source"] == "logged"

    body2 = {**body, "type": "anaerobic", "duration_min": 45}
    r2 = client.post("/api/exercise", headers=hdr, json=body2)
    assert r2.status_code == 200 and r2.json()["type"] == "anaerobic"
    uid = client.get("/api/auth/me", headers=hdr).json()["id"]
    with SessionLocal() as db:
        cnt = db.query(ExerciseLog).filter(ExerciseLog.user_id == uid).count()
    assert cnt == 1


def test_exercise_list_range_and_delete(client):
    """GET 范围过滤 + DELETE 幂等 404。"""
    _, hdr = register(client, "ex2@example.com")
    today = date.today()
    for delta, typ in ((0, "aerobic"), (1, "none"), (2, "mixed")):
        d = today - timedelta(days=delta)
        client.post("/api/exercise", headers=hdr,
                    json={"date": d.isoformat(), "type": typ})
    assert len(client.get("/api/exercise", headers=hdr).json()) == 3
    sub = client.get("/api/exercise", headers=hdr,
                     params={"start": (today - timedelta(days=1)).isoformat(),
                             "end": today.isoformat()}).json()
    assert len(sub) == 2
    assert client.delete(f"/api/exercise/{today.isoformat()}",
                         headers=hdr).status_code == 200
    assert client.delete(f"/api/exercise/{today.isoformat()}",
                         headers=hdr).status_code == 404
    assert len(client.get("/api/exercise", headers=hdr).json()) == 2


def test_exercise_batch_forces_recalled(client):
    """口述回填：即便传 logged 也强制 recalled。"""
    _, hdr = register(client, "ex3@example.com")
    today = date.today()
    items = [{"date": (today - timedelta(days=i)).isoformat(),
              "type": "aerobic", "source": "logged"} for i in range(3)]
    r = client.post("/api/exercise/batch", headers=hdr, json={"items": items})
    assert r.status_code == 200 and r.json()["upserted"] == 3
    lst = client.get("/api/exercise", headers=hdr).json()
    assert len(lst) == 3 and all(e["source"] == "recalled" for e in lst)


def test_exercise_validation(client):
    """非法 type / time_of_day / duration_min → 422。"""
    _, hdr = register(client, "ex4@example.com")
    today = date.today().isoformat()
    assert client.post("/api/exercise", headers=hdr,
                       json={"date": today, "type": "yoga"}).status_code == 422
    assert client.post("/api/exercise", headers=hdr,
                       json={"date": today, "type": "aerobic",
                             "time_of_day": "night"}).status_code == 422
    assert client.post("/api/exercise", headers=hdr,
                       json={"date": today, "type": "aerobic",
                             "duration_min": 2000}).status_code == 422


def test_submit_timing_persisted_and_kept(client):
    """拼写提交落 started_at/duration_sec；重复提交保留首次 started_at、duration 取最新。"""
    _, hdr = register(client, "ex5@example.com")
    _import(client, hdr, ["timer1", "timer2"])
    today = date.today()
    uid = client.get("/api/auth/me", headers=hdr).json()["id"]
    wl_id = first_wl(client, hdr)["id"]
    started = datetime.now(timezone.utc) - timedelta(minutes=10)
    r = client.post("/api/today/submit", headers=hdr,
                    json={"date": today.isoformat(),
                          "started_at": started.isoformat(), "duration_sec": 600,
                          "results": [{"word": "timer1", "attempts": 1, "errors": []},
                                      {"word": "timer2", "attempts": 2, "errors": ["timer2x"]}]})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        s = db.query(PracticeSession).filter(
            PracticeSession.user_id == uid,
            PracticeSession.wordlist_id == wl_id,
            PracticeSession.date == today).one()
        assert s.duration_sec == 600 and s.started_at is not None
        first_started = s.started_at

    later = datetime.now(timezone.utc)
    client.post("/api/today/submit", headers=hdr,
                json={"date": today.isoformat(),
                      "started_at": later.isoformat(), "duration_sec": 900,
                      "results": [{"word": "timer1", "attempts": 1, "errors": []}]})
    with SessionLocal() as db:
        s = db.query(PracticeSession).filter(
            PracticeSession.user_id == uid,
            PracticeSession.wordlist_id == wl_id,
            PracticeSession.date == today).one()
        assert s.duration_sec == 900
        assert s.started_at == first_started