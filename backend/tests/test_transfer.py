"""Start point (cruise port) -> city -> back: drive estimate and time left."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.transfer import StartTooFar, drive_estimate, one_way_minutes, walk_hours
from tests.test_main_flow import _rome_places

CIVITAVECCHIA = (42.093, 11.789)
ROME = (41.893, 12.483)


def _drive(handler, a=CIVITAVECCHIA, b=ROME):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await drive_estimate(c, *a, *b)
    return asyncio.run(go())


def test_osrm_answer_is_used():
    def handler(request):
        # OSRM wants lon,lat;lon,lat in the path
        assert "11.789,42.093;12.483,41.893" in request.url.path
        return httpx.Response(200, json={"routes": [{"distance": 81300, "duration": 3900}]})
    assert _drive(handler) == (81.3, 65, "osrm")


def test_osrm_down_gives_rough_estimate():
    km, minutes, source = _drive(lambda r: httpx.Response(503))
    assert source == "estimate"
    assert 70 < km < 110 and 60 < minutes < 120


def test_far_start_is_refused():
    with pytest.raises(StartTooFar):
        _drive(lambda r: httpx.Response(200), a=(48.85, 2.35))  # Paris -> Rome


def test_time_left_for_the_city():
    one_way = one_way_minutes(65)            # 65 * 1.3 + 15 = 100 min
    assert one_way == 100
    assert walk_hours(9, one_way, True) == 5.2    # 9 h - 2*100 min - 30 min
    assert walk_hours(9, one_way, False) == 7.3   # one way, no return buffer


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("PLANNER", "rule")

    async def geo(http, name, any_place=False, near=None):
        return (CIVITAVECCHIA if any_place else ROME) + (name,)

    async def places(http, lat, lon):
        return _rome_places(), []

    async def drive(http, *points):
        return 81.3, 65, "osrm"

    monkeypatch.setattr(main, "geocode_city", geo)
    monkeypatch.setattr(main, "fetch_city_places", places)
    monkeypatch.setattr(main, "drive_estimate", drive)
    return TestClient(main.app)


def test_cruise_day_plan_has_transfer(client):
    resp = client.post("/plan", json={"city": "Rome", "days": 1, "hours": 9,
                                      "start": "Civitavecchia port"})
    assert resp.status_code == 200
    t = resp.json()["transfer"]
    assert t["from_name"] == "Civitavecchia port" and t["round_trip"] is True
    assert t["drive_min"] == 65 and t["one_way_min"] == 100 and t["walk_hours"] == 5.2


def test_no_time_left_is_a_clear_error(client):
    resp = client.post("/plan", json={"city": "Rome", "days": 1, "hours": 4,
                                      "start": "Civitavecchia"})
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "no_time_left"


def test_plan_without_start_has_no_transfer(client):
    resp = client.post("/plan", json={"city": "Rome", "days": 1})
    assert resp.status_code == 200 and resp.json()["transfer"] is None
