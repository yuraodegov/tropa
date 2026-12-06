"""/plan end to end with fake geocoder/places: errors, names, concurrency."""
import asyncio

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.models import Place
from app.places import RegionTooLarge


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("PLANNER", "rule")
    return TestClient(main.app)


def _rome_places():
    names = [("Colosseum", "Колизей", "הקולוסיאום"), ("Pantheon", "Пантеон", None),
             ("Trevi Fountain", None, None), ("Roman Forum", None, None),
             ("Piazza Navona", None, None), ("Spanish Steps", None, None)]
    out = []
    for i, (name, ru, he) in enumerate(names):
        tags = {"wikidata": f"Q{i}"}
        if ru:
            tags["name:ru"] = ru
        if he:
            tags["name:he"] = he
        out.append(Place(id=f"n/{i}", name=name, category="sight", lat=41.89 + i * 0.002,
                         lon=12.48, tags=tags, popularity=100 - i))
    return out


def test_country_gives_coded_error(client, monkeypatch):
    async def geo(http, city):
        raise RegionTooLarge("Israel")
    monkeypatch.setattr(main, "geocode_city", geo)
    resp = client.post("/plan", json={"city": "Israel", "days": 1})
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "region_too_large"
    assert resp.json()["detail"]["name"] == "Israel"


def test_names_follow_language(client, monkeypatch):
    async def geo(http, city):
        return 41.89, 12.48, "Rome"

    async def places(http, lat, lon):
        return _rome_places(), []
    monkeypatch.setattr(main, "geocode_city", geo)
    monkeypatch.setattr(main, "fetch_city_places", places)

    ru = client.post("/plan", json={"city": "Rome", "days": 1, "lang": "ru"}).json()
    names_ru = {s["place"]["name"] for d in ru["days"] for s in d["stops"]}
    assert "Колизей" in names_ru and "Trevi Fountain" in names_ru  # fallback to local name

    he = client.post("/plan", json={"city": "Rome", "days": 1, "lang": "he"}).json()
    names_he = {s["place"]["name"] for d in he["days"] for s in d["stops"]}
    assert "הקולוסיאום" in names_he and "Pantheon" in names_he


def test_same_city_fetched_once_when_asked_concurrently(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    calls = 0

    async def places(http, lat, lon):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.05)  # second request arrives while the first fetches
        return _rome_places(), []
    monkeypatch.setattr(main, "fetch_city_places", places)

    async def run():
        return await asyncio.gather(main.load_places(None, "Rome", 41.89, 12.48),
                                    main.load_places(None, "Rome", 41.89, 12.48))

    (_, src_a, _), (_, src_b, _) = asyncio.run(run())
    assert calls == 1
    assert sorted([src_a, src_b]) == ["cache", "live"]
