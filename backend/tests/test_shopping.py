"""Shopping: shops from Geoapify/Overpass, shopping streets, shopping stops and walks."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.models import Place, PlanRequest
from app.planners.rule import (RulePlanner, is_food_walk, is_shopping_walk, shop_stops_for_hours,
                               wants_shopping)
from app.shopping import (STREET_MIN_SHOPS, ShopsUnavailable, fetch_shops, find_streets,
                          parse_geoapify, parse_overpass_shops)


def _feature(name, cats, lat, lon, street="", osm_id=None):
    return {"properties": {"name": name, "lat": lat, "lon": lon, "categories": cats,
                           "street": street,
                           "datasource": {"raw": {"osm_id": osm_id or abs(hash(name)) % 10**6}}}}


def _clothes(street, n, lat=41.90, lon=12.48):
    return [_feature(f"{street} shop {i}", ["commercial", "commercial.clothing"],
                     lat + i * 0.0002, lon, street) for i in range(n)]


def test_geoapify_kinds_and_shopping_street():
    features = [
        _feature("Galleria", ["commercial", "commercial.shopping_mall"], 41.9, 12.48),
        _feature("Rinascente", ["commercial", "commercial.department_store"], 41.91, 12.48),
        _feature("Mercato", ["commercial", "commercial.marketplace"], 41.89, 12.47),
        _feature("Ricordi", ["commercial", "commercial.gift_and_souvenir"], 41.9, 12.481,
                 "Via del Corso"),
        *_clothes("Via del Corso", STREET_MIN_SHOPS - 1),   # + the souvenir shop = enough
        *_clothes("Via Piccola", STREET_MIN_SHOPS - 1, lat=41.88),  # one short: not a street
    ]
    places = parse_geoapify(features)
    kinds = {p.name: p.tags["shop_kind"] for p in places}
    assert kinds == {"Galleria": "mall", "Rinascente": "department", "Mercato": "market",
                     "Ricordi": "souvenir", "Via del Corso": "street"}
    street = next(p for p in places if p.name == "Via del Corso")
    assert street.category == "shop" and street.tags["shops"] == str(STREET_MIN_SHOPS)
    assert 41.90 <= street.lat <= 41.902  # middle of its shops


def test_street_with_one_name_in_two_places_counts_only_the_busy_part():
    shops = [("Main St", 41.9 + i * 0.0001, 12.48) for i in range(STREET_MIN_SHOPS)]
    shops += [("Main St", 42.5, 12.48)]  # same name, another town
    (street,) = find_streets(shops)
    assert street.tags["shops"] == str(STREET_MIN_SHOPS) and street.lat < 41.91


def test_overpass_shops_parsing():
    elements = [
        {"type": "way", "id": 1, "center": {"lat": 41.9, "lon": 12.48},
         "tags": {"amenity": "marketplace", "name": "Porta Portese"}},
        {"type": "node", "id": 2, "lat": 41.91, "lon": 12.48,
         "tags": {"shop": "gift", "name": "Souvenirs Roma", "addr:street": "Via X"}},
        *({"type": "node", "id": 10 + i, "lat": 41.92 + i * 0.0001, "lon": 12.48,
           "tags": {"shop": "clothes", "addr:street": "Via Y"}} for i in range(STREET_MIN_SHOPS)),
    ]
    kinds = {p.name: p.tags["shop_kind"] for p in parse_overpass_shops(elements)}
    assert kinds == {"Porta Portese": "market", "Souvenirs Roma": "souvenir", "Via Y": "street"}


def test_fetch_shops_falls_back_to_overpass_without_a_key():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "overpass" in request.url.host
        return httpx.Response(200, json={"elements": [
            {"type": "node", "id": 1, "lat": 41.9, "lon": 12.48,
             "tags": {"shop": "mall", "name": "Euroma"}}]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await fetch_shops(c, 41.9, 12.48, 3000, "", "https://overpass.test/api")

    assert [p.name for p in asyncio.run(run())] == ["Euroma"]


def test_fetch_shops_both_down():
    async def run():
        transport = httpx.MockTransport(lambda r: httpx.Response(504))
        async with httpx.AsyncClient(transport=transport) as c:
            await fetch_shops(c, 41.9, 12.48, 3000, "", "https://overpass.test/api")

    with pytest.raises(ShopsUnavailable, match="no GEOAPIFY_API_KEY.*HTTP 504"):
        asyncio.run(run())


# --- Planner ------------------------------------------------------------------

def _shop(i, kind, lat, lon=12.481, shops=None):
    tags = {"shop_kind": kind}
    if shops:
        tags["shops"] = str(shops)
    return Place(id=f"shop/{i}", name=f"{kind} {i}", category="shop", lat=lat, lon=lon, tags=tags)


def _city():
    sights = [Place(id=f"s/{i}", name=f"Sight {i}", category="sight", lat=41.89 + i * 0.002,
                    lon=12.48, tags={"wikidata": f"Q{i}"}, popularity=200 - i * 10)
              for i in range(12)]
    food = [Place(id=f"f/{i}", name=f"Food {i}", category="restaurant" if i % 2 else "cafe",
                  lat=41.89 + i * 0.003, lon=12.482, tags={}) for i in range(8)]
    shops = [_shop(1, "street", 41.895, shops=30), _shop(2, "market", 41.897),
             _shop(3, "mall", 41.905), _shop(4, "souvenir", 41.9), _shop(5, "souvenir", 41.912),
             _shop(6, "department", 41.91)]
    return sights + food + shops


def _plan(**kw):
    req = PlanRequest(city="Rome", lang="en", **kw)
    return asyncio.run(RulePlanner().plan(req, _city()))


def _kinds(day):
    return [s.place.tags.get("shop_kind") for s in day.stops if s.place.category == "shop"]


def test_interest_words():
    assert wants_shopping(["шопинг"]) and wants_shopping(["Shopping"])
    assert is_shopping_walk(["shopping", "food"]) and not is_shopping_walk(["shopping", "art"])
    assert not is_food_walk(["food", "shopping"])  # shopping walk with meals, not a food walk
    assert [shop_stops_for_hours(h) for h in (3, 5, 9)] == [0, 1, 2]


def test_sights_day_gets_two_different_shopping_stops():
    days = _plan(days=1, hours=9, interests=["history", "shopping"])
    kinds = _kinds(days[0])
    assert len(kinds) == 2 and len(set(kinds)) == 2
    assert days[0].title.startswith("Day 1: Sight")  # a sight names the day, not a shop
    note = next(s.note for s in days[0].stops if s.place.tags.get("shop_kind") == "street")
    assert note == "Shopping street: about 30 clothing, shoe and souvenir shops along it."


def test_no_shops_without_the_interest_or_on_a_short_day():
    assert not _kinds(_plan(days=1, hours=9, interests=["history"])[0])
    assert not _kinds(_plan(days=1, hours=3, interests=["history", "shopping"])[0])


def test_shopping_walk_is_mostly_shops_and_has_meals_only_with_food():
    walk = _plan(days=2, hours=8, interests=["shopping"])
    assert walk[0].title == "Day 1: shopping walk"
    assert len(_kinds(walk[0])) >= 3
    assert not any(s.place.category in ("restaurant", "cafe") for d in walk for s in d.stops)
    first_ids = {s.place.id for s in walk[0].stops}
    assert not first_ids & {s.place.id for s in walk[1].stops}  # days do not repeat shops

    with_food = _plan(days=1, hours=8, interests=["shopping", "food"])
    assert any(s.place.category in ("restaurant", "cafe") for s in with_food[0].stops)


# --- /plan --------------------------------------------------------------------

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("PLANNER", "rule")

    async def geo(http, city):
        return 41.89, 12.48, "Rome"

    async def places(http, lat, lon):
        return [p for p in _city() if p.category != "shop"], []
    monkeypatch.setattr(main, "geocode_city", geo)
    monkeypatch.setattr(main, "fetch_city_places", places)
    return TestClient(main.app)


def test_shops_loaded_only_for_shopping_and_cached(client, monkeypatch):
    calls = []

    async def shops(http, lat, lon, radius, key, url):
        calls.append(1)
        return [p for p in _city() if p.category == "shop"]
    monkeypatch.setattr(main, "fetch_shops", shops)

    client.post("/plan", json={"city": "Rome", "days": 1, "interests": ["history"]})
    assert not calls
    body = client.post("/plan", json={"city": "Rome", "days": 1, "hours": 9,
                                      "interests": ["history", "shopping"]}).json()
    assert any(s["place"]["category"] == "shop" for s in body["days"][0]["stops"])
    client.post("/plan", json={"city": "Rome", "days": 1, "interests": ["shopping"]})
    assert len(calls) == 1  # second time from the cache


def test_shops_down_still_plans_with_a_warning(client, monkeypatch):
    async def down(*a):
        raise ShopsUnavailable("geoapify -> HTTP 429")
    monkeypatch.setattr(main, "fetch_shops", down)
    body = client.post("/plan", json={"city": "Rome", "days": 1, "interests": ["shopping"]}).json()
    assert "shops_unavailable" in body["warnings"]
    assert body["days"][0]["stops"]  # the usual famous-places day instead
