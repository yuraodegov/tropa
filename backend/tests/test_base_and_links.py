"""A hotel in town is the start and end of each day; short map links are resolved."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.models import Place
from app.places import geocode_city

CENTER = (37.9755, 23.7348)          # Athens
HOTEL = (37.9690, 23.7230)           # ~1.3 km away: a base, not a transfer
PORT = (37.9420, 23.6470)            # Piraeus, ~8.6 km: a transfer


def _places():
    return [Place(id=f"n/{i}", name=f"Sight {i}", category="sight",
                  lat=CENTER[0] + (i - 3) * 0.003, lon=CENTER[1] + (i % 2) * 0.002,
                  tags={"wikidata": f"Q{i}"}, popularity=100 - i) for i in range(8)]


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("PLANNER", "rule")
    asked = []

    async def geo(http, name, any_place=False, near=None):
        asked.append((name, near))
        if not any_place:
            return (*CENTER, "Athens")
        return (*(PORT if "Piraeus" in name else HOTEL), name)

    async def places(http, lat, lon):
        return _places(), []

    async def drive(http, a_lat, a_lon, b_lat, b_lon):
        return 12.0, 20, "osrm"
    monkeypatch.setattr(main, "geocode_city", geo)
    monkeypatch.setattr(main, "fetch_city_places", places)
    monkeypatch.setattr(main, "drive_estimate", drive)
    c = TestClient(main.app)
    c.asked = asked
    return c


def test_hotel_in_town_starts_and_ends_every_day(client):
    body = client.post("/plan", json={"city": "Athens", "days": 2, "hours": 6,
                                      "start": "Central stay", "lang": "en"}).json()
    assert body["transfer"] is None
    for day in body["days"]:
        first, last = day["stops"][0], day["stops"][-1]
        assert first["place"]["id"] == "base/start" and first["place"]["name"] == "Central stay"
        assert first["place"]["category"] == "start" and first["note"] == "The day starts here."
        assert last["place"]["id"] == "base/end" and last["walk_from_prev_m"] > 0
    # The start point is looked up near the city, not anywhere in the world
    assert ("Central stay", CENTER) in client.asked
    # Walking to the center and back comes out of the hours; the request echo keeps 6
    assert body["request"]["hours"] == 6


def test_no_return_means_no_end_stop(client):
    body = client.post("/plan", json={"city": "Athens", "days": 1, "hours": 6,
                                      "start": "Central stay", "return_to_start": False}).json()
    assert body["days"][0]["stops"][-1]["place"]["id"] != "base/end"


def test_the_walk_starts_from_its_end_closer_to_the_hotel(client):
    body = client.post("/plan", json={"city": "Athens", "days": 1, "hours": 5,
                                      "start": "Central stay"}).json()
    stops = body["days"][0]["stops"]
    sights = [s for s in stops if s["place"]["category"] == "sight"]

    def dist(s):
        return abs(s["place"]["lat"] - HOTEL[0]) + abs(s["place"]["lon"] - HOTEL[1])
    assert dist(sights[0]) <= dist(sights[-1])


def test_far_start_is_still_a_transfer(client):
    body = client.post("/plan", json={"city": "Athens", "days": 1, "hours": 9,
                                      "start": "Piraeus port"}).json()
    assert body["transfer"]["from_name"] == "Piraeus port"
    assert all(s["place"]["category"] != "start" for s in body["days"][0]["stops"])


def test_nominatim_asks_near_the_city_first_then_anywhere():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(dict(request.url.params))
        if "viewbox" in request.url.params:
            return httpx.Response(200, json=[])   # not near the city
        return httpx.Response(200, json=[{"lat": "1", "lon": "2", "display_name": "x"}])

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await geocode_city(c, "Central stay", any_place=True, near=CENTER)

    assert asyncio.run(run())[:2] == (1.0, 2.0)
    assert calls[0]["bounded"] == "1" and "viewbox" not in calls[1]


# --- /resolve-link -----------------------------------------------------------

def test_resolve_link_only_map_hosts(client):
    resp = client.get("/resolve-link", params={"u": "https://www.lithospsiri.gr/el/"})
    assert resp.status_code == 422 and resp.json()["detail"]["code"] == "bad_link"


def test_resolve_link_follows_redirects_and_consent(client, monkeypatch):
    final = "https://www.google.com/maps/place/Central+Stay/@37.969,23.723,17z/data=!3d37.9691!4d23.7231"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "maps.app.goo.gl":
            return httpx.Response(302, headers={
                "location": "https://consent.google.com/m?continue=" + final})
        return httpx.Response(200, text="consent page")

    real = httpx.AsyncClient

    def fake_client(*args, **kwargs):
        return real(*args, transport=httpx.MockTransport(handler), **kwargs)
    monkeypatch.setattr(main.httpx, "AsyncClient", fake_client)
    resp = client.get("/resolve-link", params={"u": "https://maps.app.goo.gl/AbC123"})
    url = resp.json()["url"]
    assert url.startswith("https://www.google.com/maps/place/") and "!3d37.9691!4d23.7231" in url


def test_my_point_does_not_name_the_day(client):
    pin = {"day": 1, "place": {"id": "pt/37.97,23.73", "name": "My point", "category": "custom",
                               "lat": 37.97, "lon": 23.73}}
    body = client.post("/plan", json={"city": "Athens", "days": 1, "hours": 6, "lang": "en",
                                      "pinned": [pin]}).json()
    names = [s["place"]["name"] for s in body["days"][0]["stops"]]
    assert "My point" in names and "My point" not in body["days"][0]["title"]
