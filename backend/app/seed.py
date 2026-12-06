"""Seed cities: places fetched once (on your laptop) and kept in git.

Why: the free OSM services (Nominatim, Overpass) often refuse requests coming
from shared cloud IPs such as Render's, and Render's disk is wiped on every
restart. A seeded city never needs those services on the server again.

Usage (from the backend folder, venv active):
    python -m app.seed Rome Barcelona "Tel Aviv" Marseille
Then commit backend/seed/*.json and push: Render picks them up on deploy.
"""
import asyncio
import json
import os
import re
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

from .geo import haversine_m
from .models import Place
from .places import fetch_city_places, geocode_city

SEED_DIR = Path(__file__).resolve().parent.parent / "seed"
# A geocoded point this close to a seed center is the same city
SAME_CITY_M = 3000


def _slug(name: str) -> str:
    """Latin-only file name part; empty for names in other scripts."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def seed_file_name(city: str, display: str, lat: float, lon: float) -> str:
    """'Rome' -> rome.json; 'Рим' -> roma.json (from the geocoder's name);
    a name with no Latin letters at all -> coordinates, never a shared name."""
    slug = _slug(city) or _slug(display.split(",")[0]) or f"{lat:.3f}_{lon:.3f}".replace("-", "m")
    return f"{slug}.json"


def normalize(city: str) -> str:
    """'  Tel  Aviv ' -> 'tel aviv'. Letters of any script are kept."""
    return " ".join(city.casefold().split())


def load_seeds(seed_dir: Path = SEED_DIR) -> list[dict]:
    """All seed files; broken ones are skipped, never crash the server."""
    seeds = []
    for path in sorted(seed_dir.glob("*.json")):
        try:
            seeds.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return seeds


def find_by_name(seeds: list[dict], city: str) -> dict | None:
    key = normalize(city)
    return next((s for s in seeds if key in s.get("names", [])), None)


def find_by_point(seeds: list[dict], lat: float, lon: float) -> dict | None:
    return next((s for s in seeds
                 if haversine_m(lat, lon, s["lat"], s["lon"]) <= SAME_CITY_M), None)


def seed_places(seed: dict) -> list[Place]:
    return [Place(**p) for p in seed["places"]]


async def seed_city(http: httpx.AsyncClient, city: str, seed_dir: Path = SEED_DIR) -> Path:
    lat, lon, display = await geocode_city(http, city)
    places, warnings = await fetch_city_places(http, lat, lon)
    if warnings:
        raise RuntimeError(f"incomplete data ({', '.join(warnings)}), not saved: try again later")
    if not any(p.popularity for p in places):
        raise RuntimeError("Wikidata gave no popularity: ranking would be poor, not saved")
    path = seed_dir / seed_file_name(city, display, lat, lon)
    # Keep names typed before (Рим, Rome...) when a city is seeded again
    names = {normalize(city)}
    if path.exists():
        try:
            names |= set(json.loads(path.read_text(encoding="utf-8")).get("names", []))
        except ValueError:
            pass
    data = {"names": sorted(names), "display": display, "lat": lat, "lon": lon,
            "places": [p.model_dump() for p in places]}
    seed_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


async def main(cities: list[str]) -> int:
    load_dotenv()
    agent = os.getenv("USER_AGENT", "TropaPlanner/0.1 (https://github.com/yuraodegov/tropa)")
    failed = 0
    async with httpx.AsyncClient(headers={"User-Agent": agent}, timeout=60) as http:
        for city in cities:
            print(f"{city}: fetching (can take a minute)...", flush=True)
            try:
                path = await seed_city(http, city)
                count = len(json.loads(path.read_text(encoding="utf-8"))["places"])
                print(f"  OK  {count} places -> seed/{path.name}")
            except Exception as e:  # pylint: disable=broad-exception-caught  # go on with the next city
                failed += 1
                print(f"  FAILED: {type(e).__name__}: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(main(sys.argv[1:])))
