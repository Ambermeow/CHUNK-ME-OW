"""模板背诵验收：预制复制带分节、今日内容、提交幂等、跨词库 422、连续天数。"""
from datetime import date, timedelta

from conftest import register

from app.config import practice_today
from app.database import SessionLocal
from app.models import PracticeSession, TemplateSection, Word, Wordlist

SECTIONS = [
    ("模板一", [("The image shows a chart.", "引入图片"),
                ("Overall, the trend is rising.", "总趋势")]),
    ("模板二", [("It is clear that numbers increased.", "细节描述"),
                ("In conclusion, this is significant.", "结尾")]),
]


def _mk_template_preset(name="PTE口语·DI模板"):
    """直接写库构造系统模板母本（user_id=NULL, kind=system, 含 sections）。"""
    with SessionLocal() as db:
        wl = Wordlist(user_id=None, name=name, kind="system",
                      created_on=date.today())
        db.add(wl)
        db.flush()
        for i, (sec_name, sentences) in enumerate(SECTIONS):
            sec = TemplateSection(wordlist_id=wl.id, name=sec_name, sort=i)
            db.add(sec)
            db.flush()
            for sentence, cue in sentences:
                db.add(Word(user_id=None, wordlist_id=wl.id,
                            section_id=sec.id, word=sentence, cn=cue,
                            added_on=date.today()))
        db.commit()
        return wl.id


def _add(client, hdr, pid) -> dict:
    r = client.post(f"/api/wordlists/{pid}/add", headers=hdr)
    assert r.status_code == 200, r.text
    return r.json()


def _setup(client, email):
    _, hdr = register(client, email)
    uid = client.get("/api/auth/me", headers=hdr).json()["id"]
    pid = _mk_template_preset()
    wl = _add(client, hdr, pid)
    return hdr, uid, wl


def test_add_template_preset_copies_sections(client):
    """模板母本复制：副本 kind=template，sections 与句数一致。"""
    hdr, _, wl = _setup(client, "tpl0@example.com")
    assert wl["kind"] == "template"
    assert wl["section_count"] == 2
    assert wl["total"] == 4          # 4 句
    assert wl["today_done"] is False
    assert wl["streak"] == 0

    # 系统预制列表可见（total=句数）
    ps = client.get("/api/wordlists/system", headers=hdr).json()
    assert any(p["total"] == 4 for p in ps)


def test_template_today_returns_sections(client):
    """GET /templates/today：按序返回 sections + 句条目（含指示词）。"""
    hdr, _, wl = _setup(client, "tpl1@example.com")
    r = client.get("/api/templates/today", headers=hdr,
                   params={"wordlist_id": wl["id"]})
    assert r.status_code == 200, r.text
    data = r.json()
    assert [s["name"] for s in data["sections"]] == ["模板一", "模板二"]
    first = data["sections"][0]["items"]
    assert first[0]["sentence"] == "The image shows a chart."
    assert first[0]["cue"] == "引入图片"
    assert data["submitted_summary"] is None


def test_template_today_rejects_non_template(client):
    """普通词库调模板接口 → 422；越权词库 → 404。"""
    hdr, _, wl = _setup(client, "tpl2@example.com")
    custom = client.get("/api/wordlists", headers=hdr).json()
    custom_id = next(w["id"] for w in custom if w["kind"] == "custom")
    r = client.get("/api/templates/today", headers=hdr,
                   params={"wordlist_id": custom_id})
    assert r.status_code == 422
    r2 = client.get("/api/templates/today", headers=hdr,
                    params={"wordlist_id": 999999})
    assert r2.status_code == 404


def _all_results(client, hdr, wl_id):
    data = client.get("/api/templates/today", headers=hdr,
                      params={"wordlist_id": wl_id}).json()
    return data, [{"word_id": it["word_id"], "attempts": 1, "errors": []}
                  for s in data["sections"] for it in s["items"]]


def test_template_submit_and_idempotent(client):
    """提交后今日已背、连续 1 天；重复提交覆盖不翻倍。"""
    hdr, _, wl = _setup(client, "tpl3@example.com")
    data, results = _all_results(client, hdr, wl["id"])
    body = {"date": data["date"], "wordlist_id": wl["id"], "results": results}
    r = client.post("/api/templates/today/submit", headers=hdr, json=body)
    assert r.status_code == 200, r.text
    assert r.json() == {"date": data["date"], "total": 4, "one_shot": 4,
                        "retry": 0}

    out = next(w for w in client.get("/api/wordlists", headers=hdr).json()
               if w["id"] == wl["id"])
    assert out["today_done"] is True and out["streak"] == 1

    # 重复提交：覆盖明细，统计不变
    r2 = client.post("/api/templates/today/submit", headers=hdr, json=body)
    assert r2.status_code == 200 and r2.json()["total"] == 4
    with SessionLocal() as db:
        cnt = (db.query(PracticeSession)
               .filter(PracticeSession.wordlist_id == wl["id"]).count())
    assert cnt == 1

    # today 接口带出已提交摘要
    t = client.get("/api/templates/today", headers=hdr,
                   params={"wordlist_id": wl["id"]}).json()
    assert t["submitted_summary"]["total"] == 4


def test_template_submit_cross_wordlist_422(client):
    """提交别的词库的 word_id → 422。"""
    hdr, _, wl = _setup(client, "tpl4@example.com")
    data, results = _all_results(client, hdr, wl["id"])
    results[0]["word_id"] = 999999
    body = {"date": data["date"], "wordlist_id": wl["id"], "results": results}
    r = client.post("/api/templates/today/submit", headers=hdr, json=body)
    assert r.status_code == 422


def test_template_streak_consecutive(client):
    """连续天数：历史两天有记录 → 今天未背显示 2，背完变 3。"""
    hdr, uid, wl = _setup(client, "tpl5@example.com")
    today = practice_today()
    with SessionLocal() as db:
        for delta in (1, 2):
            db.add(PracticeSession(user_id=uid, wordlist_id=wl["id"],
                                   date=today - timedelta(days=delta),
                                   total=4, one_shot=4, retry=0))
        db.commit()

    out = next(w for w in client.get("/api/wordlists", headers=hdr).json()
               if w["id"] == wl["id"])
    assert out["streak"] == 2 and out["today_done"] is False

    data, results = _all_results(client, hdr, wl["id"])
    client.post("/api/templates/today/submit", headers=hdr,
                json={"date": data["date"], "wordlist_id": wl["id"],
                      "results": results})
    out2 = next(w for w in client.get("/api/wordlists", headers=hdr).json()
                if w["id"] == wl["id"])
    assert out2["streak"] == 3 and out2["today_done"] is True


def test_template_dashboard_branch(client):
    """模板词库看板：仅句数，其余艾宾浩斯口径为 0。"""
    hdr, _, wl = _setup(client, "tpl6@example.com")
    r = client.get("/api/dashboard", headers=hdr,
                   params={"wordlist_id": wl["id"]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["total"] == 4
    assert d["mastered"] == 0 and d["unstarted"] == 0
    assert d["next_review_count"] == 0


def test_template_submit_timing(client):
    """模板提交也落 started_at/duration_sec；重复提交保留首次 started_at。"""
    from datetime import datetime, timezone
    hdr, _, wl = _setup(client, "tpl8@example.com")
    data, results = _all_results(client, hdr, wl["id"])
    started = datetime.now(timezone.utc) - timedelta(minutes=5)
    body = {"date": data["date"], "wordlist_id": wl["id"], "results": results,
            "started_at": started.isoformat(), "duration_sec": 300}
    r = client.post("/api/templates/today/submit", headers=hdr, json=body)
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        s = db.query(PracticeSession).filter(
            PracticeSession.wordlist_id == wl["id"]).one()
        assert s.duration_sec == 300 and s.started_at is not None
        first = s.started_at
    body2 = {**body, "started_at": datetime.now(timezone.utc).isoformat(),
             "duration_sec": 420}
    client.post("/api/templates/today/submit", headers=hdr, json=body2)
    with SessionLocal() as db:
        s = db.query(PracticeSession).filter(
            PracticeSession.wordlist_id == wl["id"]).one()
        assert s.duration_sec == 420 and s.started_at == first


def test_delete_template_wordlist_cascade(client):
    """删除模板词库级联清理 sections 与会话。"""
    hdr, uid, wl = _setup(client, "tpl7@example.com")
    data, results = _all_results(client, hdr, wl["id"])
    client.post("/api/templates/today/submit", headers=hdr,
                json={"date": data["date"], "wordlist_id": wl["id"],
                      "results": results})
    r = client.delete(f"/api/wordlists/{wl['id']}", headers=hdr)
    assert r.status_code == 200
    with SessionLocal() as db:
        assert (db.query(TemplateSection)
                .filter(TemplateSection.wordlist_id == wl["id"]).count()) == 0
        assert (db.query(PracticeSession)
                .filter(PracticeSession.wordlist_id == wl["id"]).count()) == 0
        assert (db.query(Word)
                .filter(Word.wordlist_id == wl["id"]).count()) == 0
