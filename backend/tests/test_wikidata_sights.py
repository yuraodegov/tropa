"""Sights from Wikidata SPARQL and the combined fetch with fallbacks."""
import asyncio

import httpx
import pytest

from app import places as places_mod
from app.places import PlacesUnavailable, fetch_city_places
from app.wikidata_sights import (SightsUnavailable, build_query, category_for,
                                 fetch_wikidata_sights, parse_bindings, parse_point)


def _row(qid, wkt, sitelinks, types="", **names):
    row = {"item": {"value": f"http://www.wikidata.org/entity/{qid}"},
           "coord": {"value": wkt}, "sitelinks": {"value": str(sitelinks)},
           "types": {"value": types}}
    for lang, name in names.items():
        row[f"name{lang.capitalize()}"] = {"value": name}
    return row


BINDINGS = [
    _row("Q10285", "Point(12.4922 41.8902)", 150, "Q570116 Q839954", en="Colosseum", ru="Колизей"),
    _row("Q190", "Point(12.48 41.89)", 40, "Q33506", ru="Музей без английского имени"),
    _row("Q10285", "Point(12.4923 41.8903)", 150, "", en="Colosseum"),   # duplicate coordinate
    _row("Q999", "Point(12.48 41.89)", 10, "", ),                         # no name in our languages
    _row("Q5", "not a point", 10, "", en="Broken"),
]


def test_parse_point_order():
    assert parse_point("Point(12.4922 41.8902)") == (41.8902, 12.4922)


def test_parse_bindings():
    places = parse_bindings(BINDINGS)
    assert [p.tags["wikidata"] for p in places] == ["Q10285", "Q190"]
    colosseum, museum = places
    assert colosseum.popularity == 150 and colosseum.tags["name:ru"] == "Колизей"
    assert colosseum.id == "wd/Q10285" and colosseum.category == "sight"
    assert museum.category == "museum" and museum.name == "Музей без английского имени"


def test_category_mapping():
    assert category_for({"Q22698"}) == "park"
    assert category_for({"Q6017969"}) == "viewpoint"
    assert category_for({"Q16970"}) == "sight"


def test_query_has_point_and_radius_in_wkt_order():
    q = build_query(41.89, 12.48, 3000)
    assert 'Point(12.48 41.89)' in q and 'wikibase:radius "3.0"' in q
    assert "wd:Q79007" in q  # streets excluded


def test_http_error_becomes_sights_unavailable():
    async def run():
        transport = httpx.MockTransport(lambda r: httpx.Response(429))
        async with httpx.AsyncClient(transport=transport) as c:
            await fetch_wikidata_sights(c, 41.89, 12.48, 3000)
    with pytest.raises(SightsUnavailable, match="HTTP 429"):
        asyncio.run(run())


def _patch(monkeypatch, sights, food, legacy=None):
    async def fake_sights(*a, **k):
        if isinstance(sights, Exception):
            raise sights
        return sights

    async def fake_overpass(*a, **k):
        if isinstance(food, Exception):
            raise food
        return food

    async def fake_legacy(*a, **k):
        return legacy or []
    monkeypatch.delenv("GEOAPIFY_API_KEY", raising=False)  # food goes to (fake) Overpass
    monkeypatch.setattr(places_mod, "fetch_wikidata_sights", fake_sights)
    monkeypatch.setattr(places_mod, "fetch_overpass", fake_overpass)
    monkeypatch.setattr(places_mod, "fetch_places", fake_legacy)


def _food():
    from app.models import Place
    return [Place(id="n/1", name="Bar", category="cafe", lat=41.89, lon=12.48)]


def test_combined_normal_case(monkeypatch):
    _patch(monkeypatch, parse_bindings(BINDINGS), _food())
    places, warnings = asyncio.run(fetch_city_places(None, 41.89, 12.48))
    assert warnings == [] and {p.category for p in places} == {"sight", "museum", "cafe"}


def test_food_down_still_gives_sights(monkeypatch):
    _patch(monkeypatch, parse_bindings(BINDINGS), PlacesUnavailable("overpass -> HTTP 504"))
    places, warnings = asyncio.run(fetch_city_places(None, 41.89, 12.48))
    assert warnings == ["food_unavailable"] and len(places) == 2


def test_wikidata_down_falls_back_to_overpass(monkeypatch):
    _patch(monkeypatch, SightsUnavailable("wikidata -> HTTP 503"), _food(), legacy=_food())
    places, warnings = asyncio.run(fetch_city_places(None, 41.89, 12.48))
    assert places[0].name == "Bar" and warnings == []


def test_both_down_lists_both_reasons(monkeypatch):
    _patch(monkeypatch, SightsUnavailable("wikidata -> HTTP 503"), PlacesUnavailable("overpass -> HTTP 504"))
    with pytest.raises(PlacesUnavailable, match="wikidata -> HTTP 503; food: overpass -> HTTP 504"):
        asyncio.run(fetch_city_places(None, 41.89, 12.48))


def test_query_drops_companies_and_metro_systems():
    q = build_query(53.9, 27.56, 3000)
    # Belarusian Railway (industry/HQ) and Minsk Metro (number of stations) are not sights
    for prop in ("P452", "P159", "P1103"):
        assert f"wdt:{prop} []" in q
    assert "wd:Q5503" in q
