"""每日新词量 N 调整当天生效：按差额补足当日新词名额。

- 调高 N：当天已背的新词占用名额，队列只补差额；
- 差额背完再提交（覆盖式 upsert）不得重复发新词；
- 调低 N：已背数超过新 N 时当天不再发新词；
- 明日预览不受当日差额影响（仍按完整 N）。
"""
from app.config import practice_today

from conftest import first_wl, register


def _import(client, hdr, wl_id, words):
    r = client.post("/api/vocab/import", headers=hdr,
                    json={"wordlist_id": wl_id,
                          "words": [{"word": w, "cn": f"释义{w}", "ex": f"Ex {w}."}
                                    for w in words]})
    assert r.status_code == 200, r.text


def _submit(client, hdr, wl_id, day, items):
    r = client.post("/api/today/submit", headers=hdr,
                    json={"date": day.isoformat(), "wordlist_id": wl_id,
                          "results": [{"word": it["correct"], "attempts": 1,
                                       "errors": []} for it in items]})
    assert r.status_code == 200, r.text


def _today_items(client, hdr, wl_id):
    return client.get("/api/today", headers=hdr,
                      params={"wordlist_id": wl_id}).json()["items"]


def test_raise_cap_same_day_diff(client):
    """默认 20 → 提交 20 → 调高 100：当天补 80；背完差额后当天不再发。"""
    _, hdr = register(client, "capup@example.com")
    wl_id = first_wl(client, hdr)["id"]
    today = practice_today()
    _import(client, hdr, wl_id, [f"c{i:03d}" for i in range(120)])

    items = _today_items(client, hdr, wl_id)
    assert len(items) == 20                                   # 默认 N=20
    _submit(client, hdr, wl_id, today, items)

    r = client.put(f"/api/wordlists/{wl_id}", headers=hdr,
                   json={"new_words_per_day": 100})
    assert r.status_code == 200 and r.json()["new_words_per_day"] == 100

    items = _today_items(client, hdr, wl_id)
    assert len(items) == 80                                   # 差额 100-20
    _submit(client, hdr, wl_id, today, items)                 # 覆盖式再提交

    # 今天已背满 100 个新词 → 当天不再发（计数不受会话明细覆盖影响）
    assert _today_items(client, hdr, wl_id) == []

    # 明日预览：100 个一遍过词到期（复习上限 40）+ 剩余 20 新词，不受当日差额影响
    nxt = client.get("/api/next", headers=hdr,
                     params={"wordlist_id": wl_id}).json()
    assert nxt["count"] == 60


def test_partial_then_raise(client):
    """N=8 只提交 5 个 → 队列剩 3 个差额；再调高到 12 → 补到 7 个。"""
    _, hdr = register(client, "cappart@example.com")
    wl_id = first_wl(client, hdr)["id"]
    today = practice_today()
    _import(client, hdr, wl_id, [f"p{i:03d}" for i in range(30)])
    client.put(f"/api/wordlists/{wl_id}", headers=hdr,
               json={"new_words_per_day": 8})

    items = _today_items(client, hdr, wl_id)
    assert len(items) == 8
    _submit(client, hdr, wl_id, today, items[:5])             # 只背了 5 个

    items = _today_items(client, hdr, wl_id)
    assert len(items) == 3                                    # 8-5 差额

    client.put(f"/api/wordlists/{wl_id}", headers=hdr,
               json={"new_words_per_day": 12})
    items = _today_items(client, hdr, wl_id)
    assert len(items) == 7                                    # 12-5 差额


def test_lower_cap_same_day_clamps_zero(client):
    """N=8 已背 5 → 调低到 3：当天不再发新词（差额为负按 0）。"""
    _, hdr = register(client, "capdown@example.com")
    wl_id = first_wl(client, hdr)["id"]
    today = practice_today()
    _import(client, hdr, wl_id, [f"d{i:03d}" for i in range(20)])
    client.put(f"/api/wordlists/{wl_id}", headers=hdr,
               json={"new_words_per_day": 8})

    items = _today_items(client, hdr, wl_id)
    _submit(client, hdr, wl_id, today, items[:5])

    client.put(f"/api/wordlists/{wl_id}", headers=hdr,
               json={"new_words_per_day": 3})
    assert _today_items(client, hdr, wl_id) == []

    # 明天仍按新 N=3 发
    nxt = client.get("/api/next", headers=hdr,
                     params={"wordlist_id": wl_id}).json()
    assert nxt["count"] == 3 + 5                              # 3 新词 + 5 个一遍过到期
