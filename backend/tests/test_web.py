"""The web client is served by the same app, without breaking the API."""
import re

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


def test_form_has_hours_and_start_and_no_demo():
    html = client.get("/").text
    assert 'id="hours"' in html and 'id="start"' in html
    assert "demo" not in html.lower()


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


def test_shell_files_are_revalidated():
    # Stale app.js next to a new index.html left the page blank on Safari
    for path in ("/", "/app.js", "/style.css", "/sw.js"):
        assert client.get(path).headers["cache-control"] == "no-cache"
    assert "cache-control" not in client.get("/health").headers


def test_settings_have_look_options_and_offline_maps():
    html = client.get("/").text
    for element_id in ("theme-options", "accent-options", "text-options", "maps-list"):
        assert f'id="{element_id}"' in html
    # Start point comes first, the city has no preset value
    assert html.index('id="start"') < html.index('id="city"')
    assert 'value="Rome"' not in html


def test_guide_has_every_picture_in_every_language():
    script = client.get("/guide.js")
    assert script.status_code == 200 and script.headers["cache-control"] == "no-cache"
    # ["ios1", [[1, "..."]]] -> the picture must exist for each language
    names = set(re.findall(r'^\s*\["(\w+)", \[\[', script.text, re.MULTILINE))
    assert len(names) == 17
    for lang in ("ru", "en", "he"):
        for name in names:
            resp = client.get(f"/guide/{lang}/{name}.jpg")
            assert resp.status_code == 200, f"{lang}/{name}"
            assert resp.headers["content-type"] == "image/jpeg"
