"""Walking paths and turns between stops (OSRM foot), saved with the plan."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.models import Day, Place, Stop
from app.walking import (PathsUnavailable, apply_legs, fetch_day_legs, parse_route, simplify)


def _stop(i, lat, lon):
    return Stop(place=Place(id=f"n/{i}", name=f"S{i}", category="sight", lat=lat, lon=lon),
                note="", walk_from_prev_m=999, walk_from_prev_min=99)


def _day():
    return Day(day=1, title="D1", stops=[_stop(0, 41.890, 12.480), _stop(1, 41.892, 12.482),
                                          _stop(2, 41.895, 12.482)])


def _osrm():
    """Two legs as OSRM returns them with steps=true&geometries=geojson."""
    def step(kind, loc, line, name="", modifier=None):
        man = {"type": kind, "location": loc}
        if modifier:
            man["modifier"] = modifier
        return {"maneuver": man, "name": name, "geometry": {"coordinates": line}}
    leg1 = {"distance": 310.4, "steps": [
        step("depart", [12.48, 41.89], [[12.48, 41.89], [12.481, 41.89]], "Via A"),
        step("turn", [12.481, 41.89], [[12.481, 41.89], [12.481, 41.891], [12.482, 41.892]],
             "Via B", "left"),
        step("arrive", [12.482, 41.892], [[12.482, 41.892], [12.482, 41.892]]),
    ]}
    leg2 = {"distance": 335.0, "steps": [
        step("depart", [12.482, 41.892], [[12.482, 41.892], [12.482, 41.8935]], "Via B"),
        step("new name", [12.482, 41.8935], [[12.482, 41.8935], [12.482, 41.895]], "Via C"),
        step("arrive", [12.482, 41.895], [[12.482, 41.895], [12.482, 41.895]]),
    ]}
    return {"code": "Ok", "routes": [{"legs": [leg1, leg2]}]}


def test_parse_route_joins_step_lines_and_keeps_only_real_turns():
    legs = parse_route(_osrm(), 2)
    assert [leg["m"] for leg in legs] == [310, 335]
    assert legs[0]["path"][0] == [12.48, 41.89] and legs[0]["path"][-1] == [12.482, 41.892]
    assert [(s.type, s.modifier, s.name) for s in legs[0]["steps"]] == [
        ("turn", "left", "Via B"), ("arrive", "", "")]
    # "new name" is not a turn and the straight street collapses to its two ends
    assert [s.type for s in legs[1]["steps"]] == ["arrive"]
    assert legs[1]["path"] == [[12.482, 41.892], [12.482, 41.895]]


def test_parse_route_rejects_a_wrong_answer():
    with pytest.raises(PathsUnavailable, match="NoRoute"):
        parse_route({"code": "NoRoute"}, 2)
    with pytest.raises(PathsUnavailable, match="1 legs, expected 2"):
        parse_route({"code": "Ok", "routes": [{"legs": [{}]}]}, 2)


def test_simplify_drops_points_on_a_straight_line_and_keeps_corners():
    line = [[12.48, 41.89 + i * 0.0001] for i in range(10)] + [[12.481, 41.8909]]
    out = simplify(line)
    assert out == [[12.48, 41.89], [12.48, 41.8909], [12.481, 41.8909]]


def test_apply_legs_uses_real_distances_and_minutes():
    day = apply_legs(_day(), parse_route(_osrm(), 2))
    assert [s.walk_from_prev_m for s in day.stops] == [999, 310, 335]  # stop 0 untouched
    assert day.stops[1].walk_from_prev_min == 4 and day.stops[1].steps[0].modifier == "left"
    assert day.total_walk_km == round((999 + 310 + 335) / 1000, 1)


def _fetch(handler):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await fetch_day_legs(c, _day())
    return asyncio.run(run())


def test_fetch_asks_one_route_through_all_stops():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith(
            "/route/v1/foot/12.480000,41.890000;12.482000,41.892000;12.482000,41.895000")
        assert request.url.params["steps"] == "true"
        return httpx.Response(200, json=_osrm())
    assert len(_fetch(handler)) == 2


def test_fetch_errors_become_paths_unavailable():
    with pytest.raises(PathsUnavailable, match="NoRoute"):
        _fetch(lambda r: httpx.Response(400, json={"code": "NoRoute"}))
    with pytest.raises(PathsUnavailable, match="HTTP 502"):
        _fetch(lambda r: httpx.Response(502))


# --- /plan --------------------------------------------------------------------

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("PLANNER", "rule")
    monkeypatch.setenv("WALK_PATHS", "1")

    async def geo(http, city):
        return 41.89, 12.48, "Rome"

    async def places(http, lat, lon):
        return [Place(id=f"n/{i}", name=f"Sight {i}", category="sight", lat=41.89 + i * 0.002,
                      lon=12.48, tags={"wikidata": f"Q{i}"}, popularity=100 - i)
                for i in range(6)], []
    monkeypatch.setattr(main, "geocode_city", geo)
    monkeypatch.setattr(main, "fetch_city_places", places)
    return TestClient(main.app)


def test_plan_carries_paths_and_turns_and_caches_them(client, monkeypatch):
    calls = []

    async def legs(http, day):
        calls.append(day.day)
        return [{"m": 250, "path": [[s.place.lon, s.place.lat], [12.4801, 41.8905]],
                 "steps": parse_route(_osrm(), 2)[0]["steps"]} for s in day.stops[1:]]
    monkeypatch.setattr(main, "fetch_day_legs", legs)
    body = client.post("/plan", json={"city": "Rome", "days": 1, "hours": 4}).json()
    stops = body["days"][0]["stops"]
    assert stops[0]["path"] == [] and len(stops[1]["path"]) == 2
    assert stops[1]["walk_from_prev_m"] == 250 and stops[1]["steps"][0]["type"] == "turn"
    assert "paths_unavailable" not in body["warnings"]

    again = client.post("/plan", json={"city": "Rome", "days": 1, "hours": 4}).json()
    assert len(calls) == 1 and again["days"][0]["stops"][1]["steps"][0]["modifier"] == "left"


def test_routing_down_keeps_the_plan_with_a_warning(client, monkeypatch):
    async def down(http, day):
        raise PathsUnavailable("routing -> HTTP 503")
    monkeypatch.setattr(main, "fetch_day_legs", down)
    body = client.post("/plan", json={"city": "Rome", "days": 1, "hours": 4}).json()
    assert "paths_unavailable" in body["warnings"]
    assert all(s["path"] == [] for s in body["days"][0]["stops"])


def test_after_one_refusal_the_other_days_are_not_asked(client, monkeypatch):
    calls = []

    async def down(http, day):
        calls.append(day.day)
        raise PathsUnavailable("routing -> HTTP 429")
    monkeypatch.setattr(main, "fetch_day_legs", down)
    body = client.post("/plan", json={"city": "Rome", "days": 2, "hours": 3}).json()
    assert len(body["days"]) == 2 and calls == [1]
