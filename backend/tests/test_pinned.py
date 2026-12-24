"""Places added by hand (pinned), removed stops and the place search."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.models import PinnedPlace, Place, PlanRequest
from app.places import search_category, search_map
from app.planners.rule import RulePlanner


def _sight(i: int, pop: int, lat: float, lon: float = 12.48, **tags) -> Place:
    return Place(id=f"n/{i}", name=f"Sight {i}", category="sight", lat=lat, lon=lon,
                 tags={"wikidata": f"Q{i}", **tags}, popularity=pop)


def _city() -> list[Place]:
    # 12 sights in a line ~220 m apart, famous ones first, plus two restaurants and a cafe
    places = [_sight(i, 200 - i * 15, 41.89 + i * 0.002) for i in range(12)]
    places += [
        Place(id="f/1", name="Trattoria", category="restaurant", lat=41.895, lon=12.481,
              tags={"cuisine": "italian"}),
        Place(id="f/2", name="Osteria", category="restaurant", lat=41.905, lon=12.481,
              tags={"cuisine": "roman"}),
        Place(id="f/3", name="Bar", category="cafe", lat=41.899, lon=12.481),
    ]
    return places


def _plan(req: PlanRequest, places: list[Place]):
    return asyncio.run(RulePlanner().plan(req, main.with_pins(places, req)))


def _ids(day) -> list[str]:
    return [s.place.id for s in day.stops]


def test_obscure_pinned_sight_is_in_its_day():
    places = _city()
    obscure = places[11]  # the least famous: never picked in a short day without the pin
    base = _plan(PlanRequest(city="Rome", days=1, hours=3), places)
    assert obscure.id not in _ids(base[0])

    req = PlanRequest(city="Rome", days=1, hours=3,
                      pinned=[PinnedPlace(day=1, place=obscure)])
    days = _plan(req, places)
    assert obscure.id in _ids(days[0])
    note = next(s.note for s in days[0].stops if s.place.id == obscure.id)
    assert note == "Ты добавил это место сам."


def test_pin_from_map_search_goes_to_the_requested_day():
    places = _city()
    # Not a candidate at all: found by the map search, far north of the other sights
    shop = Place(id="osm/N99", name="Mercato", category="shop", lat=41.93, lon=12.48)
    req = PlanRequest(city="Rome", days=2, hours=6, lang="en",
                      pinned=[PinnedPlace(day=2, place=shop)])
    days = _plan(req, places)
    assert shop.id in _ids(days[1]) and shop.id not in _ids(days[0])
    assert days[1].title == "Day 2: Mercato and around"


def test_pins_are_kept_even_when_the_day_is_too_short():
    places = _city()
    pins = [PinnedPlace(day=1, place=Place(id=f"m/{i}", name=f"Museum {i}", category="museum",
                                           lat=41.89 + i * 0.01, lon=12.5)) for i in range(3)]
    req = PlanRequest(city="Rome", days=1, hours=2, pinned=pins)
    days = _plan(req, places)
    assert {p.place.id for p in pins} <= set(_ids(days[0]))
    assert main.pins_over_time(req)  # 3 museums x 90 min > 2 hours


def test_pinned_restaurant_is_not_offered_again_as_a_meal():
    places = _city()
    req = PlanRequest(city="Rome", days=2, hours=9,
                      pinned=[PinnedPlace(day=1, place=places[12])])  # Trattoria
    days = _plan(req, places)
    all_ids = [i for d in days for i in _ids(d)]
    assert all_ids.count("f/1") == 1


def test_excluded_stop_is_gone_but_a_pin_wins_over_exclude():
    places = _city()
    top = places[0]
    days = _plan(PlanRequest(city="Rome", days=1, hours=6, excluded=[top.id]), places)
    assert top.id not in _ids(days[0])

    req = PlanRequest(city="Rome", days=1, hours=6, excluded=[top.id],
                      pinned=[PinnedPlace(day=1, place=top)])
    assert top.id in _ids(_plan(req, places)[0])


def test_pin_for_a_missing_day_moves_to_the_last_day_and_duplicates_are_dropped():
    place = _city()[5]
    req = PlanRequest(city="Rome", days=2, pinned=[PinnedPlace(day=4, place=place),
                                                    PinnedPlace(day=1, place=place)])
    assert [(p.day, p.place.id) for p in req.pinned] == [(2, place.id)]


def test_food_walk_keeps_pins():
    places = _city()
    pin = places[9]
    req = PlanRequest(city="Rome", days=1, interests=["food"],
                      pinned=[PinnedPlace(day=1, place=pin)])
    days = _plan(req, places)
    assert pin.id in _ids(days[0])


# --- /plan end to end ---------------------------------------------------------

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("PLANNER", "rule")

    async def geo(http, city):
        return 41.89, 12.48, "Rome"

    async def places(http, lat, lon):
        return _city(), []
    monkeypatch.setattr(main, "geocode_city", geo)
    monkeypatch.setattr(main, "fetch_city_places", places)
    return TestClient(main.app)


def test_plan_echoes_request_and_warns_about_long_pinned_day(client):
    far = [{"day": 1, "place": {"id": f"m/{i}", "name": f"M{i}", "category": "museum",
                                "lat": 41.89 + i * 0.01, "lon": 12.5}} for i in range(4)]
    body = client.post("/plan", json={"city": "Rome", "days": 1, "hours": 3,
                                      "pinned": far}).json()
    assert body["request"]["hours"] == 3
    assert len(body["request"]["pinned"]) == 4
    assert "pinned_over_time" in body["warnings"]

    plain = client.post("/plan", json={"city": "Rome", "days": 1, "hours": 8}).json()
    assert "pinned_over_time" not in plain["warnings"]
    assert plain["request"]["pinned"] == []


def test_search_finds_city_places_in_any_language_then_the_map(client, monkeypatch):
    calls = []

    async def fake_map(http, query, lat, lon, lang):
        calls.append(query)
        return [(Place(id="osm/N5", name="Sight 3", category="sight", lat=41.896, lon=12.48), ""),
                (Place(id="osm/N6", name="Sight 3 Shop", category="shop", lat=41.9, lon=12.49),
                 "Via Roma 1, Centro")]
    monkeypatch.setattr(main, "search_map", fake_map)

    async def places(http, lat, lon):
        out = _city()
        out[3] = out[3].model_copy(update={"tags": {**out[3].tags, "name:ru": "Пантеон Ёлки"}})
        return out, []
    monkeypatch.setattr(main, "fetch_city_places", places)

    hits = client.get("/search-place", params={"q": "елки", "city": "Rome", "lat": 41.89,
                                               "lon": 12.48, "lang": "ru"}).json()
    assert hits[0]["source"] == "city" and hits[0]["place"]["name"] == "Пантеон Ёлки"

    hits = client.get("/search-place", params={"q": "sight 3", "city": "Rome", "lat": 41.89,
                                               "lon": 12.48, "lang": "en"}).json()
    # The map's copy of "Sight 3" (same name, a few meters away) is merged into the city's
    assert [h["source"] for h in hits] == ["city", "map"]
    assert hits[1]["subtitle"] == "Via Roma 1, Centro"

    # The second identical search is answered from the cache
    client.get("/search-place", params={"q": "sight 3", "city": "Rome", "lat": 41.89,
                                        "lon": 12.48, "lang": "en"})
    assert calls == ["елки", "sight 3"]


def test_search_rejects_a_one_letter_query(client):
    resp = client.get("/search-place", params={"q": "a", "city": "Rome", "lat": 1, "lon": 1})
    assert resp.status_code == 422 and resp.json()["detail"]["code"] == "bad_query"


# --- Photon parsing -----------------------------------------------------------

def test_search_map_keeps_near_named_places_nearest_first():
    features = [
        {"geometry": {"coordinates": [12.49, 41.90]},
         "properties": {"name": "Galleria", "osm_type": "W", "osm_id": 7, "osm_key": "tourism",
                        "osm_value": "gallery", "street": "Via Po", "housenumber": "3",
                        "city": "Roma"}},
        {"geometry": {"coordinates": [12.481, 41.891]},
         "properties": {"name": "Forno", "osm_type": "N", "osm_id": 8, "osm_key": "shop",
                        "osm_value": "bakery"}},
        {"geometry": {"coordinates": [9.19, 45.46]},  # Milan: another trip
         "properties": {"name": "Galleria far", "osm_type": "N", "osm_id": 9}},
        {"geometry": {"coordinates": [12.5, 41.9]},
         "properties": {"name": "Roma", "type": "city", "osm_type": "R", "osm_id": 1}},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["lang"] == "default"  # Photon has no Russian
        return httpx.Response(200, json={"features": features})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await search_map(c, "gal", 41.89, 12.48, "ru")

    hits = asyncio.run(run())
    assert [(p.id, p.category) for p, _ in hits] == [("osm/N8", "shop"), ("osm/W7", "museum")]
    assert hits[1][1] == "Via Po 3, Roma"


def test_search_category_mapping():
    assert search_category("amenity", "cafe") == "cafe"
    assert search_category("shop", "clothes") == "shop"
    assert search_category("historic", "monument") == "sight"
