"""导入后后台自动补例句音频：example_audio 回填、无例句不回填。"""
from conftest import register

from app.database import SessionLocal
from app.models import Word
from app.services.audio import lib_name


def _wl(client, hdr):
    return client.get("/api/wordlists", headers=hdr).json()[0]


def test_import_backfills_example_audio(client):
    """导入带例句的词 → 后台任务回填 example_audio（TestClient 同步执行）。"""
    _, hdr = register(client, "exaudio@example.com")
    wl = _wl(client, hdr)
    r = client.post("/api/vocab/import", headers=hdr,
                    json={"wordlist_id": wl["id"], "words": [
                        {"word": "prioritise", "cn": "优先",
                         "ex": "Cities should prioritise transit."},
                        {"word": "colour", "cn": "颜色", "ex": ""},
                    ]})
    assert r.status_code == 200, r.text
    assert r.json()["inserted"] == 2

    with SessionLocal() as db:
        w = (db.query(Word)
             .filter(Word.word == "prioritise",
                     Word.wordlist_id == wl["id"]).one())
        assert w.example_audio == lib_name(w.ex)
        w2 = (db.query(Word)
              .filter(Word.word == "colour",
                      Word.wordlist_id == wl["id"]).one())
        assert not w2.example_audio  # 无例句不回填


def test_import_example_audio_idempotent(client):
    """重复导入同词（跳过）不重复生成；已有 example_audio 保持不变。"""
    _, hdr = register(client, "exaudio2@example.com")
    wl = _wl(client, hdr)
    body = {"wordlist_id": wl["id"], "words": [
        {"word": "analyse", "cn": "分析", "ex": "We analyse the data."}]}
    assert client.post("/api/vocab/import", headers=hdr,
                       json=body).json()["inserted"] == 1
    with SessionLocal() as db:
        w = (db.query(Word)
             .filter(Word.word == "analyse",
                     Word.wordlist_id == wl["id"]).one())
        first = w.example_audio
        assert first == lib_name(w.ex)
    # 再次导入同词 → 跳过，example_audio 不变
    r = client.post("/api/vocab/import", headers=hdr, json=body)
    assert r.json()["inserted"] == 0
    with SessionLocal() as db:
        w = (db.query(Word)
             .filter(Word.word == "analyse",
                     Word.wordlist_id == wl["id"]).one())
        assert w.example_audio == first
