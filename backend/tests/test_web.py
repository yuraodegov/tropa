"""The web client is served by the same app, without breaking the API."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_index_page_served():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "<title>Tropa</title>" in resp.text


def test_static_files_served():
    assert client.get("/app.js").status_code == 200
    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.headers["content-type"].startswith("application/manifest+json")
    for lang, city in (("ru", "Рим"), ("en", "Rome"), ("he", "רומא")):
        demo = client.get(f"/demo_plan_rome.{lang}.json").json()
        assert demo["city"] == city and len(demo["days"]) == 2


def test_api_still_wins_over_static_mount():
    assert client.get("/health").json()["status"] == "ok"
    # POST /plan reaches the API (422 = validation error), not the static files (405)
    assert client.post("/plan", json={}).status_code == 422


def test_unexpected_error_is_json(monkeypatch):
    import app.main as main

    async def boom(*args, **kwargs):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(main, "geocode_city", boom)
    monkeypatch.setattr(main, "cache_get", lambda *a, **k: None)
    c = TestClient(main.app, raise_server_exceptions=False)
    resp = c.post("/plan", json={"city": "Nowhere", "days": 1})
    assert resp.status_code == 500
    detail = resp.json()["detail"]
    assert detail["code"] == "internal"
    assert "RuntimeError: kaboom" in detail["message"]
