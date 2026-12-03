"""美式→英式拼写：映射模块 / 映射端点 / 入库归一化。"""
from conftest import first_wl, register

from app.services.spelling import US_TO_UK, find_us, to_british


def test_map_basics():
    assert US_TO_UK["organize"] == "organise"
    assert US_TO_UK["organization"] == "organisation"
    assert US_TO_UK["analyzed"] == "analysed"
    assert US_TO_UK["color"] == "colour"
    assert US_TO_UK["center"] == "centre"
    assert US_TO_UK["defense"] == "defence"
    assert US_TO_UK["aluminum"] == "aluminium"
    assert US_TO_UK["enroll"] == "enrol"
    assert US_TO_UK["installment"] == "instalment"
    assert US_TO_UK["skillful"] == "skilful"


def test_map_no_false_positives():
    # 英美同形 / 语境相关词不入自动映射
    for w in ("prize", "size", "capsize", "oversized", "exercise",
              "supervise", "surprise", "license", "practice", "story",
              "tire", "curb", "draft", "check", "program"):
        assert w not in US_TO_UK, w


def test_to_british_derivatives_and_case():
    assert to_british("organized") == "organised"
    assert to_british("The center of the city") == "The centre of the city"
    assert to_british("Organize") == "Organise"
    assert to_british("COLOR") == "COLOUR"
    assert to_british("well-organized, customized") == "well-organised, customised"
    # 英式词与未收录词保持不变
    assert to_british("organise the centre") == "organise the centre"
    assert to_british("PRIZE") == "PRIZE"
    assert to_british("") == ""


def test_find_us():
    assert find_us("organize the catalog") == ["organize", "catalog"]
    assert find_us("organise the catalogue") == []


def test_spelling_map_endpoint(client):
    r = client.get("/api/spelling/map")
    assert r.status_code == 200
    m = r.json()["map"]
    assert m["analyze"] == "analyse"
    assert m["theater"] == "theatre"


def test_import_normalizes_to_british(client):
    _, hdr = register(client, "brit-spell@example.com")
    wl = first_wl(client, hdr)
    r = client.post("/api/vocab/import", headers=hdr,
                    json={"wordlist_id": wl["id"], "words": [
                        {"word": "organize", "cn": "组织",
                         "ex": "We organize the center."},
                        {"word": "analyze", "cn": "分析", "ex": ""},
                        {"word": "colour", "cn": "颜色", "ex": ""},
                    ]})
    assert r.status_code == 200, r.text
    assert r.json()["inserted"] == 3
    got = {w["word"] for w in client.get(
        "/api/words", headers=hdr,
        params={"wordlist_id": wl["id"]}).json()}
    assert {"organise", "analyse", "colour"} <= got
    assert "organize" not in got and "analyze" not in got


def test_import_dedup_after_normalization(client):
    """美式词归一化后与已有英式词重复 → 跳过。"""
    _, hdr = register(client, "brit-dup@example.com")
    wl = first_wl(client, hdr)
    body = {"wordlist_id": wl["id"],
            "words": [{"word": "centre", "cn": "中心", "ex": ""}]}
    assert client.post("/api/vocab/import", headers=hdr,
                       json=body).json()["inserted"] == 1
    r = client.post("/api/vocab/import", headers=hdr,
                    json={"wordlist_id": wl["id"],
                          "words": [{"word": "center", "cn": "中心", "ex": ""}]})
    j = r.json()
    assert j["inserted"] == 0
    assert "centre" in j["skipped"]
