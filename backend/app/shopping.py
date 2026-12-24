"""Places to shop: malls, department stores, markets, souvenir shops and shopping streets.

Source: Geoapify Places (same free key and OSM data as the food), Overpass as a fallback.
Fetched only when the traveller picks "shopping", and cached apart from the city's
sights and food, so a shop failure never blocks the normal plan.

Shopping streets have no reliable class in Wikidata or OSM (a famous street is just
"a street"). So they are found from the data: the streets with the most clothing,
shoe, jewellery and souvenir shops. Geoapify gives every shop its street name.
"""
import asyncio
import logging
import math
import re
import statistics

import httpx

from .geoapify_food import PLACES_URL, quarters
from .models import Place

log = logging.getLogger("tropa")

TIMEOUT_S = 20
LIMIT = 200  # per quarter of the circle; 1 credit per 20 places -> ~40 credits per city

# Stops of their own
STOP_KINDS = {
    "commercial.shopping_mall": "mall",
    "commercial.department_store": "department",
    "commercial.marketplace": "market",
    "commercial.gift_and_souvenir": "souvenir",
}
# Only counted to find shopping streets (a single clothes shop is not a stop)
STREET_SHOPS = (
    "commercial.clothing", "commercial.jewelry", "commercial.bag", "commercial.watches",
    "commercial.antiques", "commercial.second_hand",
)
CATEGORIES = ",".join([*STOP_KINDS, *STREET_SHOPS])

# A street is a "shopping street" with at least this many shops on it
STREET_MIN_SHOPS = 8
MAX_STREETS = 8
# Kinds of stops; markets and streets are what travellers remember
MAX_PER_KIND = {"mall": 10, "department": 6, "market": 10, "souvenir": 12, "street": MAX_STREETS}

OVERPASS_SHOPS = '"shop"~"^(mall|department_store|gift|souvenir|clothes|shoes|jewelry|bag)$"'

RAW_TAGS = ("opening_hours", "website", "wikidata", "name:ru", "name:en", "name:he")


class ShopsUnavailable(Exception):
    """No key, or neither Geoapify nor Overpass answered usefully."""


def _text(value) -> str:
    return str(value).strip() if value is not None else ""


def _slug(text: str) -> str:
    return re.sub(r"[^\w]+", "-", text.casefold()).strip("-")[:40]


def stop_place(osm_id: str, name: str, kind: str, lat: float, lon: float,
               tags: dict[str, str]) -> Place:
    return Place(id=f"shop/{osm_id}", name=name, category="shop", lat=lat, lon=lon,
                 tags={**tags, "shop_kind": kind})


def find_streets(shops: list[tuple[str, float, float]]) -> list[Place]:
    """(street name, lat, lon) of single shops -> the busiest streets as places.

    The point is the median of the street's shops (the middle of its busy part);
    "shops" = how many were counted there, shown in the note and used for ranking.
    A city may have two streets with one name far apart: only shops within 600 m
    of the median count.
    """
    by_street: dict[str, list[tuple[float, float]]] = {}
    for street, lat, lon in shops:
        if street:
            by_street.setdefault(street, []).append((lat, lon))
    found: list[Place] = []
    for street, points in by_street.items():
        if len(points) < STREET_MIN_SHOPS:
            continue
        mlat = statistics.median(p[0] for p in points)
        mlon = statistics.median(p[1] for p in points)
        near = [p for p in points
                if math.hypot((p[0] - mlat) * 111_320,
                              (p[1] - mlon) * 111_320 * math.cos(math.radians(mlat))) <= 600]
        if len(near) < STREET_MIN_SHOPS:
            continue
        found.append(Place(id=f"street/{_slug(street)}", name=street, category="shop",
                           lat=statistics.median(p[0] for p in near),
                           lon=statistics.median(p[1] for p in near),
                           tags={"shop_kind": "street", "shops": str(len(near))},
                           popularity=len(near)))
    found.sort(key=lambda p: -p.popularity)
    return found[:MAX_STREETS]


def _cap(places: list[Place]) -> list[Place]:
    """At most MAX_PER_KIND of each kind; inside a kind, well-described places first."""
    out: list[Place] = []
    counts: dict[str, int] = {}
    for p in sorted(places, key=lambda p: (-p.popularity, -len(p.tags))):
        kind = p.tags.get("shop_kind", "")
        if counts.get(kind, 0) < MAX_PER_KIND.get(kind, 0):
            counts[kind] = counts.get(kind, 0) + 1
            out.append(p)
    return out


def parse_geoapify(features: list[dict]) -> list[Place]:
    stops: list[Place] = []
    street_shops: list[tuple[str, float, float]] = []
    seen: set[str] = set()
    for f in features:
        p = f.get("properties") or {}
        lat, lon = p.get("lat"), p.get("lon")
        if lat is None or lon is None:
            continue
        categories = {c for c in (p.get("categories") or []) if isinstance(c, str)}
        kind = next((k for c, k in STOP_KINDS.items() if c in categories), None)
        street = _text(p.get("street"))
        if kind is None:
            street_shops.append((street, float(lat), float(lon)))
            continue
        raw = (p.get("datasource") or {}).get("raw") or {}
        name = _text(raw.get("name:en")) or _text(p.get("name"))
        if not name or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        tags = {k: _text(raw[k]) for k in RAW_TAGS if raw.get(k)}
        stops.append(stop_place(_text(raw.get("osm_id") or p.get("place_id") or _slug(name)),
                                name, kind, float(lat), float(lon), tags))
        if kind == "souvenir":  # souvenir shops also make a street a shopping street
            street_shops.append((street, float(lat), float(lon)))
    return _cap(stops + find_streets(street_shops))


def _overpass_kind(tags: dict[str, str]) -> str | None:
    if tags.get("amenity") == "marketplace":
        return "market"
    return {"mall": "mall", "department_store": "department",
            "gift": "souvenir", "souvenir": "souvenir"}.get(tags.get("shop", ""))


def parse_overpass_shops(elements: list[dict]) -> list[Place]:
    stops: list[Place] = []
    street_shops: list[tuple[str, float, float]] = []
    seen: set[str] = set()
    for el in elements:
        tags = el.get("tags", {})
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        if lat is None or lon is None:
            continue
        kind = _overpass_kind(tags)
        if kind in (None, "souvenir"):
            street_shops.append((tags.get("addr:street", ""), float(lat), float(lon)))
        name = tags.get("name:en") or tags.get("name")
        if kind is None or not name or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        stops.append(stop_place(f"{el['type'][0]}{el['id']}", name, kind, float(lat), float(lon),
                                {k: tags[k] for k in RAW_TAGS if k in tags}))
    return _cap(stops + find_streets(street_shops))


async def _geoapify_area(client: httpx.AsyncClient, area: str, api_key: str) -> list[dict]:
    try:
        resp = await client.get(PLACES_URL, params={
            "categories": CATEGORIES, "filter": area, "limit": LIMIT, "apiKey": api_key,
        }, timeout=TIMEOUT_S)
        resp.raise_for_status()
        return resp.json().get("features", [])
    except httpx.HTTPStatusError as e:
        raise ShopsUnavailable(f"geoapify shops -> HTTP {e.response.status_code}") from e
    except (httpx.TransportError, ValueError) as e:
        raise ShopsUnavailable(f"geoapify shops -> {type(e).__name__}") from e


async def fetch_geoapify_shops(client: httpx.AsyncClient, lat: float, lon: float,
                               radius_m: int, api_key: str) -> list[Place]:
    if not api_key:
        raise ShopsUnavailable("geoapify: no GEOAPIFY_API_KEY")
    results = await asyncio.gather(*(_geoapify_area(client, q, api_key)
                                     for q in quarters(lat, lon, radius_m)),
                                   return_exceptions=True)
    for res in results:  # a real bug must not hide behind "service down"
        if isinstance(res, Exception) and not isinstance(res, ShopsUnavailable):
            raise res
    ok = [r for r in results if not isinstance(r, Exception)]
    if not ok:
        raise results[0]
    return parse_geoapify([f for features in ok for f in features])


async def fetch_overpass_shops(client: httpx.AsyncClient, lat: float, lon: float,
                               radius_m: int, url: str) -> list[Place]:
    around = f"(around:{radius_m},{lat},{lon})"
    query = f"""
[out:json][timeout:60];
(
  nw[{OVERPASS_SHOPS}]{around};
  nwr["amenity"="marketplace"]["name"]{around};
);
out center tags;
"""
    try:
        resp = await client.post(url, data={"data": query}, timeout=70)
        resp.raise_for_status()
        return parse_overpass_shops(resp.json().get("elements", []))
    except httpx.HTTPStatusError as e:
        raise ShopsUnavailable(f"overpass shops -> HTTP {e.response.status_code}") from e
    except (httpx.TransportError, ValueError) as e:
        raise ShopsUnavailable(f"overpass shops -> {type(e).__name__}") from e


async def fetch_shops(client: httpx.AsyncClient, lat: float, lon: float, radius_m: int,
                      api_key: str, overpass_url: str) -> list[Place]:
    """Geoapify first (reliable), Overpass second; ShopsUnavailable when both fail."""
    try:
        return await fetch_geoapify_shops(client, lat, lon, radius_m, api_key)
    except ShopsUnavailable as e:
        log.warning("shops via geoapify failed: %s; trying overpass", e)
        first = str(e)
    try:
        return await fetch_overpass_shops(client, lat, lon, radius_m, overpass_url)
    except ShopsUnavailable as e:
        raise ShopsUnavailable(f"{first}; {e}") from e
