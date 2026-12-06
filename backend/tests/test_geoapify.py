"""Food from Geoapify, fallback to Overpass, and keys kept out of logs."""
import asyncio
import logging

import httpx
import pytest

from app import places as places_mod
from app.geoapify_food import FoodUnavailable, fetch_geoapify_food, parse_features
from app.places import PlacesUnavailable, fetch_food

FEATURES = [
    {"properties": {"name": "Trattoria", "lat": 41.9, "lon": 12.48,
                    "categories": ["catering", "catering.restaurant", "catering.restaurant.italian"],
                    "datasource": {"raw": {"osm_id": 11, "opening_hours": "Mo-Su 12:00-23:00",
                                           "name:ru": "Траттория"}}}},
    {"properties": {"name": "Gelato", "lat": 41.9, "lon": 12.49,
                    "categories": ["catering", "catering.ice_cream"], "datasource": {"raw": {}}}},
    {"properties": {"name": "Bar X", "lat": 41.9, "lon": 12.47,
                    "categories": ["catering", "catering.cafe"],
                    "datasource": {"raw": {"cuisine": "coffee_shop;cake"}}}},
    {"properties": {"name": "trattoria", "lat": 41.9, "lon": 12.48, "categories": []}},  # duplicate
    {"properties": {"lat": 41.9, "lon": 12.48}},                                          # no name
]


def test_parse_features():
    places = parse_features(FEATURES)
    assert [p.name for p in places] == ["Trattoria", "Gelato", "Bar X"]
    trattoria, gelato, bar = places
    assert trattoria.category == "restaurant" and trattoria.tags["cuisine"] == "italian"
    assert trattoria.tags["opening_hours"] == "Mo-Su 12:00-23:00"
    assert trattoria.tags["name:ru"] == "Траттория" and trattoria.id == "geo/11"
    assert gelato.category == "cafe" and gelato.tags["cuisine"] == "ice_cream"
    assert bar.tags["cuisine"] == "coffee_shop, cake"   # OSM value wins, made readable


def test_request_shape_and_errors():
    filters = []

    def handler(request: httpx.Request) -> httpx.Response:
        filters.append(request.url.params["filter"])
        return httpx.Response(200, json={"features": FEATURES})

    async def run(handler, key="k"):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await fetch_geoapify_food(c, 41.89, 12.48, 3000, key)

    # Four quarters asked; the same places in each are merged into one list
    assert len(asyncio.run(run(handler))) == 3
    assert len(filters) == 4 and all(f.startswith("rect:") for f in filters)
    lon1, lat1, lon2, lat2 = map(float, filters[0][5:].split(","))   # lon,lat order
    assert 12.44 < lon1 < lon2 <= 12.48 and 41.89 <= lat1 < lat2 < 41.92
    with pytest.raises(FoodUnavailable, match="no GEOAPIFY_API_KEY"):
        asyncio.run(run(handler, key=""))
    with pytest.raises(FoodUnavailable, match="HTTP 429"):
        asyncio.run(run(lambda r: httpx.Response(429)))


def test_fetch_food_falls_back_to_overpass(monkeypatch):
    async def geo_down(*a, **k):
        raise FoodUnavailable("geoapify -> HTTP 503")

    async def overpass(*a, **k):
        return parse_features(FEATURES)
    monkeypatch.setattr(places_mod, "fetch_geoapify_food", geo_down)
    monkeypatch.setattr(places_mod, "fetch_overpass", overpass)
    assert len(asyncio.run(fetch_food(None, 41.9, 12.48))) == 3


def test_fetch_food_both_down(monkeypatch):
    async def geo_down(*a, **k):
        raise FoodUnavailable("x")

    async def overpass_down(*a, **k):
        raise PlacesUnavailable("overpass -> HTTP 504")
    monkeypatch.setattr(places_mod, "fetch_geoapify_food", geo_down)
    monkeypatch.setattr(places_mod, "fetch_overpass", overpass_down)
    with pytest.raises(PlacesUnavailable, match="food: overpass -> HTTP 504"):
        asyncio.run(fetch_food(None, 41.9, 12.48))


def test_api_key_is_redacted_in_logs(caplog):
    # Importing app.main installs the log filter
    import app.main  # noqa: F401  pylint: disable=unused-import,import-outside-toplevel
    logger = logging.getLogger("httpx")
    with caplog.at_level(logging.INFO, logger="httpx"):
        logger.info('HTTP Request: GET %s "%s"',
                    "https://api.geoapify.com/v2/places?categories=x&apiKey=SECRET123&limit=5",
                    "HTTP/1.1 200 OK")
    text = caplog.text
    assert "SECRET123" not in text and "apiKey=***" in text


def test_parse_features_survives_messy_osm_data():
    # Real case (Minsk): Geoapify sent a numeric name, which crashed the whole /plan
    features = [
        {"properties": {"name": 1, "lat": 53.9, "lon": 27.56, "categories": ["catering.cafe"],
                        "datasource": {"raw": {"name:en": 1, "cuisine": 5}}}},
        {"properties": {"name": "Broken", "lat": "not-a-number", "lon": 27.5}},  # skipped
        {"properties": None},                                                    # skipped
        {"properties": {"name": "Kitchen", "lat": 53.9, "lon": 27.57,
                        "categories": ["catering.restaurant"]}},
    ]
    places = parse_features(features)
    assert [p.name for p in places] == ["1", "Kitchen"]
    assert places[0].tags["cuisine"] == "5" and places[0].category == "cafe"


def test_one_failed_quarter_does_not_lose_the_city():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"features": FEATURES})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await fetch_geoapify_food(c, 41.89, 12.48, 3000, "k")
    assert len(asyncio.run(run())) == 3
