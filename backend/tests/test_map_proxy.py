"""Offline map downloads go through /map-proxy (OpenFreeMap wants an app User-Agent)."""
import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main


@pytest.fixture
def client(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["ua"] = request.headers.get("user-agent")
        if request.url.path.endswith("/missing.pbf"):
            return httpx.Response(404)
        return httpx.Response(200, content=b"\x1a\x02tile",
                              headers={"content-type": "application/x-protobuf"})

    real = httpx.AsyncClient

    def fake_client(*args, **kwargs):
        return real(*args, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(main.httpx, "AsyncClient", fake_client)
    return TestClient(main.app), seen


def test_tile_is_proxied_with_app_user_agent(client):
    c, seen = client
    url = "https://tiles.openfreemap.org/planet/20251201_001001_pt/14/8749/6068.pbf"
    resp = c.get("/map-proxy", params={"u": url})
    assert resp.status_code == 200 and resp.content == b"\x1a\x02tile"
    assert resp.headers["content-type"] == "application/x-protobuf"
    assert seen["url"] == url and seen["ua"] == main.USER_AGENT


def test_fonts_with_spaces_and_commas_are_allowed(client):
    c, seen = client
    url = "https://tiles.openfreemap.org/fonts/Noto Sans Regular,Noto Sans Bold/0-255.pbf"
    assert c.get("/map-proxy", params={"u": url}).status_code == 200


@pytest.mark.parametrize("url", [
    "https://evil.example.com/x.pbf",                 # other host: not an open proxy
    "http://tiles.openfreemap.org/planet/1/0/0.pbf",  # plain http
    "https://tiles.openfreemap.org/../etc/passwd",
    "https://tiles.openfreemap.org/styles/liberty?x=1",
])
def test_only_openfreemap_files(client, url):
    c, _ = client
    assert c.get("/map-proxy", params={"u": url}).status_code == 422


def test_missing_tile_is_404(client):
    c, _ = client
    resp = c.get("/map-proxy", params={"u": "https://tiles.openfreemap.org/planet/missing.pbf"})
    assert resp.status_code == 404
