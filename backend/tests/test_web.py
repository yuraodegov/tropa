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
    demo = client.get("/demo_plan_rome.json").json()
    assert demo["city"] == "Rome" and len(demo["days"]) == 2


def test_api_still_wins_over_static_mount():
    assert client.get("/health").json()["status"] == "ok"
    # POST /plan reaches the API (422 = validation error), not the static files (405)
    assert client.post("/plan", json={}).status_code == 422
