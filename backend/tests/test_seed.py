"""Seed cities: kept in git, used before any OSM call."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

import app.main as main
import app.seed as seed_mod
from app.models import Place
from app.seed import find_by_name, find_by_point, load_seeds, normalize

SEED = {"names": ["rome", "рим"], "display": "Roma", "lat": 41.8933, "lon": 12.4829,
        "places": [Place(id=f"n/{i}", name=f"S{i}", category="sight", lat=41.89 + i * 0.002,
                         lon=12.48, tags={"wikidata": f"Q{i}"}, popularity=50 - i).model_dump()
                   for i in range(6)]}


def test_lookup_by_name_and_point(tmp_path):
    (tmp_path / "rome.json").write_text(json.dumps(SEED), encoding="utf-8")
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    seeds = load_seeds(tmp_path)
    assert len(seeds) == 1                      # the broken file is skipped
    assert find_by_name(seeds, "  РИМ ") is not None
    assert find_by_name(seeds, "Paris") is None
    assert find_by_point(seeds, 41.90, 12.49) is not None    # ~1 km from center
    assert find_by_point(seeds, 45.46, 9.19) is None          # Milan
    assert normalize("  Tel   Aviv ") == "tel aviv"


def test_plan_uses_seed_without_any_osm_call(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(main, "SEEDS", [SEED])

    async def must_not_call(*a, **k):
        raise AssertionError("OSM must not be called for a seeded city")
    monkeypatch.setattr(main, "geocode_city", must_not_call)
    monkeypatch.setattr(main, "fetch_city_places", must_not_call)

    resp = TestClient(main.app).post("/plan", json={"city": "Рим", "days": 1})
    assert resp.status_code == 200
    assert resp.json()["days"][0]["stops"]


def test_seed_city_writes_file_and_keeps_old_names(monkeypatch, tmp_path):
    async def geo(http, city):
        return 41.8933, 12.4829, "Roma, Lazio, Italia"

    async def places(http, lat, lon):
        return [Place(**p) for p in SEED["places"]], []
    monkeypatch.setattr(seed_mod, "geocode_city", geo)
    monkeypatch.setattr(seed_mod, "fetch_city_places", places)

    asyncio.run(seed_mod.seed_city(None, "Рим", tmp_path))
    path = asyncio.run(seed_mod.seed_city(None, "Рим", tmp_path))
    assert path.name == "roma.json"  # Cyrillic name -> geocoder's Latin name
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "рим" in data["names"] and len(data["places"]) == 6


def test_seed_refuses_unranked_places(monkeypatch, tmp_path):
    async def geo(http, city):
        return 1.0, 2.0, "X"

    async def places(http, lat, lon):
        return [Place(id="n/1", name="A", category="sight", lat=1, lon=2)], []
    monkeypatch.setattr(seed_mod, "geocode_city", geo)
    monkeypatch.setattr(seed_mod, "fetch_city_places", places)
    with pytest.raises(RuntimeError, match="popularity"):
        asyncio.run(seed_mod.seed_city(None, "X", tmp_path))


def test_file_names_never_collide():
    from app.seed import seed_file_name
    assert seed_file_name("Tel Aviv", "x", 1, 2) == "tel-aviv.json"
    assert seed_file_name("Рим", "Roma, Lazio, Italia", 1, 2) == "roma.json"
    assert seed_file_name("תל אביב", "תל אביב-יפו", 32.08, 34.78) == "32.080_34.780.json"
