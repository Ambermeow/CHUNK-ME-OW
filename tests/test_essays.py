"""WE 范文背诵：两层对齐单测 + 导入/队列/批改/推进/幂等 API。"""
from datetime import date, timedelta

from app.database import SessionLocal
from app.models import EssayProgress, EssaySession, User
from app.services import essay_align as A
from app.services import essays as S
from conftest import register

P1 = "the quick brown fox jumps over the lazy dog today"
P2 = "we believe that practice makes perfect every single day"
GOOD = P1 + "\n\n" + P2
THR = 0.55


def _uid(email):
    with SessionLocal() as db:
        return db.query(User).filter(User.email == email).one().id


def _mk(client, hdr, title="E", paras=None):
    r = client.post("/api/essays", headers=hdr,
                    json={"title": title, "paragraphs": paras or [P1, P2]})
    assert r.status_code == 200, r.text
    return r.json()["id"]


# ---- 对齐单测 ----
def test_align_perfect_and_typo():
    r = A.align_essay([P1, P2], GOOD, THR)
    assert all(p["acc"] == 1.0 and p["flag"] == "matched" for p in r["paragraphs"])
    t = A.align_essay([P1], "the quick brown fax jumps over the lazy dog today", THR)
    assert t["paragraphs"][0]["sub"] == 1 and t["paragraphs"][0]["acc"] == 0.9


def test_align_skip_reorder_merge_extra():
    skip = A.align_essay([P1, P2], P1, THR)
    assert skip["paragraphs"][1]["flag"] == "missing" and skip["paragraphs"][1]["acc"] == 0
    reo = A.align_essay([P1, P2], P2 + "\n\n" + P1, THR)
    assert all(p["flag"] == "matched" for p in reo["paragraphs"])
    mrg = A.align_essay([P1, P2], P1 + " " + P2, THR)   # 单块合并
    assert all(p["flag"] == "merged" and p["acc"] == 1.0 for p in mrg["paragraphs"])
    ext = A.align_essay([P1], P1 + "\n\nzzz unrelated extra block here", THR)
    assert ext["extra"] == [1]


# ---- API ----
def test_essay_create_and_today_cap(client):
    _, hdr = register(client, "es1@example.com")
    for i in range(3):
        _mk(client, hdr, title=f"E{i}")
    today = client.get("/api/essays/today", headers=hdr).json()
    assert len(today["new"]) == 2 and today["review"] == []
    assert len(client.get("/api/essays", headers=hdr).json()) == 3


def test_essay_grade_per_para_threshold(client):
    _, hdr = register(client, "es2@example.com")
    eid = _mk(client, hdr)
    bad = P1 + "\n\nwe believe that practice makes perfect every single Xyz"
    g = client.post("/api/essays/grade", headers=hdr,
                    json={"essay_id": eid, "user_text": bad}).json()
    assert g["overall_acc"] > 0.9 and g["one_shot"] is False   # 段2=8/9<0.9
    ok = client.post("/api/essays/grade", headers=hdr,
                     json={"essay_id": eid, "user_text": GOOD}).json()
    assert ok["one_shot"] is True


def test_essay_submit_progress_and_review_due(client):
    _, hdr = register(client, "es3@example.com")
    uid = _uid("es3@example.com")
    eid = _mk(client, hdr)
    d = date(2026, 10, 1)
    r = client.post("/api/essays/today/submit", headers=hdr,
                    json={"date": d.isoformat(),
                          "results": [{"essay_id": eid, "user_text": GOOD}]})
    assert r.json()["one_shot"] == 1
    with SessionLocal() as db:
        p = db.query(EssayProgress).filter(EssayProgress.essay_id == eid).one()
        assert p.phase == "cycle" and not p.s1   # 首遍过=D1，s1 待 +1 复习
        rev, new = S.essay_select_queue(db, uid, d + timedelta(days=1))
        assert [e.id for e in rev] == [eid] and new == []
    r2 = client.post("/api/essays/today/submit", headers=hdr,
                     json={"date": (d + timedelta(days=1)).isoformat(),
                           "results": [{"essay_id": eid, "user_text": GOOD}]})
    assert r2.json()["one_shot"] == 1
    with SessionLocal() as db:
        p = db.query(EssayProgress).filter(EssayProgress.essay_id == eid).one()
        assert p.s1 and not p.s2


def test_essay_submit_fail_daily_and_idempotent_timing(client):
    _, hdr = register(client, "es4@example.com")
    eid = _mk(client, hdr)
    d = date(2026, 10, 1)
    payload = {"date": d.isoformat(),
               "results": [{"essay_id": eid, "user_text": P1}],  # 漏段→失败
               "started_at": "2026-10-01T08:00:00+00:00", "duration_sec": 60}
    r = client.post("/api/essays/today/submit", headers=hdr, json=payload)
    assert r.json()["one_shot"] == 0
    with SessionLocal() as db:
        p = db.query(EssayProgress).filter(EssayProgress.essay_id == eid).one()
        assert p.phase == "daily" and not p.s1
    payload["started_at"] = "2026-10-01T09:00:00+00:00"
    payload["duration_sec"] = 90
    client.post("/api/essays/today/submit", headers=hdr, json=payload)
    with SessionLocal() as db:
        s = db.query(EssaySession).filter(EssaySession.user_id == _uid("es4@example.com")).one()
        assert s.total == 1 and s.duration_sec == 90
        assert s.started_at.hour == 8   # 保留首次


def test_essay_import_validation_and_isolation(client):
    _, hdr = register(client, "es5@example.com")
    bad = client.post("/api/essays", headers=hdr,
                      json={"title": "X", "paragraphs": ["only one"]})
    assert bad.status_code == 422
    eid = _mk(client, hdr)
    _, hdr2 = register(client, "es6@example.com")
    g = client.post("/api/essays/grade", headers=hdr2,
                    json={"essay_id": eid, "user_text": GOOD})
    assert g.status_code == 404


def test_essay_paragraph_index_grade_and_submit(client):
    _, hdr = register(client, "es7@example.com")
    eid = _mk(client, hdr)
    bad = P2.replace("day", "Xyz")
    g = client.post("/api/essays/grade", headers=hdr,
                    json={"essay_id": eid, "paragraph_texts": [P1, bad]}).json()
    assert g["paragraphs"][0]["acc"] == 1.0
    assert g["paragraphs"][1]["acc"] < 0.9 and g["one_shot"] is False
    one = client.post("/api/essays/grade", headers=hdr,
                      json={"essay_id": eid, "paragraph_texts": [P2],
                            "paragraph_index": 1}).json()
    assert one["paragraphs"][0]["index"] == 1 and one["paragraphs"][0]["acc"] == 1.0
    r = client.post("/api/essays/today/submit", headers=hdr,
                    json={"results": [{"essay_id": eid,
                                       "paragraph_texts": [P1, P2]}]})
    assert r.json()["one_shot"] == 1


def test_essay_single_commit_pass(client):
    _, hdr = register(client, "es10@example.com")
    eid = _mk(client, hdr)
    r = client.post(f"/api/essays/{eid}/commit", headers=hdr,
                    json={"paragraph_texts": [P1, P2],
                          "started_at": "2026-10-01T09:00:00+00:00",
                          "duration_sec": 60})
    assert r.status_code == 200 and r.json()["one_shot"] == 1
    t = client.get("/api/essays/today", headers=hdr).json()
    assert eid in t["committed"]
    with SessionLocal() as db:
        p = db.query(EssayProgress).filter(EssayProgress.essay_id == eid).one()
        assert p.phase == "cycle" and p.cycle_start == date.today()
    # 幂等：重复 commit 不重复推进
    client.post(f"/api/essays/{eid}/commit", headers=hdr,
                json={"paragraph_texts": [P1, P2]})
    with SessionLocal() as db:
        s = db.query(EssaySession).filter(
            EssaySession.user_id == _uid("es10@example.com")).one()
        assert s.total == 1
    # 越权
    _, hdr2 = register(client, "es11@example.com")
    assert client.post(f"/api/essays/{eid}/commit", headers=hdr2,
                       json={"paragraph_texts": [P1, P2]}).status_code == 404


def test_essay_manage_detail_update_delete(client):
    _, hdr = register(client, "es8@example.com")
    eid = _mk(client, hdr)
    d = client.get(f"/api/essays/{eid}", headers=hdr).json()
    assert d["paragraphs"] == [P1, P2]
    newp2 = P2.replace("day", "night")
    u = client.put(f"/api/essays/{eid}", headers=hdr,
                   json={"title": "T2", "prompt": "pr", "paragraphs": [P1, newp2]})
    assert u.status_code == 200 and u.json()["title"] == "T2"
    assert client.get(f"/api/essays/{eid}", headers=hdr).json()["paragraphs"][1] == newp2
    g = client.post("/api/essays/grade", headers=hdr,
                    json={"essay_id": eid, "paragraph_texts": [P1, newp2]}).json()
    assert g["one_shot"] is True
    _, hdr2 = register(client, "es9@example.com")
    assert client.put(f"/api/essays/{eid}", headers=hdr2,
                      json={"title": "x", "paragraphs": [P1, P2]}).status_code == 404
    assert client.delete(f"/api/essays/{eid}", headers=hdr2).status_code == 404
    assert client.delete(f"/api/essays/{eid}", headers=hdr).json()["ok"] is True
    assert client.get(f"/api/essays/{eid}", headers=hdr).status_code == 404
    assert client.get("/api/essays", headers=hdr).json() == []
