"""Offline tests for Wikidata ranking and the file cache."""
import asyncio
import os
import time

import httpx

from app.cache import cache_get, cache_put
from app.models import Place
from app.places import add_popularity, count_sitelinks, parse_overpass, rank_and_cap


def test_count_sitelinks_only_wikipedias():
    entity = {"sitelinks": {"enwiki": {}, "itwiki": {}, "enwikivoyage": {},
                            "commonswiki": {}, "ruwikiquote": {}}}
    assert count_sitelinks(entity) == 2


def test_add_popularity_and_rank():
    places = [
        Place(id="n/1", name="Small", category="museum", lat=0, lon=0, tags={"wikidata": "Q1"}),
        Place(id="n/2", name="Big", category="sight", lat=0, lon=0, tags={"wikidata": "Q2"}),
        Place(id="n/3", name="Food", category="cafe", lat=0, lon=0),
    ]
    entities = {"Q1": {"sitelinks": {"enwiki": {}}},
                "Q2": {"sitelinks": {f"w{i}wiki": {} for i in range(30)}}}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["ids"] == "Q1|Q2"
        return httpx.Response(200, json={"entities": entities})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            await add_popularity(c, places)

    asyncio.run(run())
    assert [p.popularity for p in places] == [1, 30, 0]
    assert [p.name for p in rank_and_cap(places)] == ["Big", "Small", "Food"]


def test_add_popularity_survives_wikidata_down():
    places = [Place(id="n/1", name="A", category="sight", lat=0, lon=0, tags={"wikidata": "Q1"})]

    async def run():
        transport = httpx.MockTransport(lambda r: httpx.Response(503))
        async with httpx.AsyncClient(transport=transport) as c:
            await add_popularity(c, places)  # must not raise

    asyncio.run(run())
    assert places[0].popularity == 0


def test_cuisine_multi_value_is_readable():
    places = parse_overpass([{"type": "node", "id": 1, "lat": 1, "lon": 2, "tags": {
        "name": "Bar", "amenity": "cafe", "cuisine": "breakfast;italian"}}])
    assert places[0].tags["cuisine"] == "breakfast, italian"


def test_cache_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    assert cache_get("places_v2_41.900_12.480") is None
    cache_put("places_v2_41.900_12.480", [{"a": 1}])
    assert cache_get("places_v2_41.900_12.480") == [{"a": 1}]
    assert cache_get("places_v2_41.900_12.480", ttl_s=-1) is None  # expired


def test_stale_cache_used_when_overpass_down(tmp_path, monkeypatch):
    import app.main as main
    from app.places import PlacesUnavailable

    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    key = f"places_{main.PLACES_CACHE_VERSION}_41.893_12.483"
    cache_put(key, [{"id": "n/1", "name": "Colosseum", "category": "sight",
                     "lat": 41.89, "lon": 12.49, "popularity": 150}])

    async def down(*args, **kwargs):
        raise PlacesUnavailable("all mirrors -> HTTP 504")

    monkeypatch.setattr(main, "fetch_city_places", down)
    # Age the file past the normal TTL: fresh lookup misses, stale one must win
    old = time.time() - 30 * 24 * 3600
    os.utime(next(tmp_path.glob("*.json")), (old, old))

    async def run():
        async with httpx.AsyncClient() as http:
            return await main.load_places(http, "Rome", 41.893, 12.483)

    places, source, _ = asyncio.run(run())
    assert source == "stale cache"
    assert places[0].name == "Colosseum"
