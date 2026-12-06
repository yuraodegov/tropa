"""Restaurants and cafes from the Geoapify Places API (free plan, key required).

Same OpenStreetMap data as Overpass, but served by a commercial provider that
does not fall over in the evening. Free plan: 3000 credits/day, no card; it
asks for a visible "Powered by Geoapify" link, which the web app shows.
"""
import asyncio
import logging
import math

import httpx

from .models import Place

log = logging.getLogger("tropa")

PLACES_URL = "https://api.geoapify.com/v2/places"
CATEGORIES = "catering.restaurant,catering.cafe,catering.ice_cream"
# One request per quarter of the circle: a single "nearest 150" request put all the
# food in the very center, and days in other districts got no meals at all
LIMIT = 200          # per quarter; 1 credit per 20 places -> ~40 credits per city
TIMEOUT_S = 20

CAFE_CATEGORIES = {"catering.cafe", "catering.ice_cream"}
# OSM tags worth keeping (same names as in places._USEFUL_TAGS)
RAW_TAGS = ("cuisine", "opening_hours", "website", "name:ru", "name:en", "name:he")


class FoodUnavailable(Exception):
    """No key configured, or Geoapify did not answer usefully."""


def _cuisine_from_categories(categories: list[str]) -> str:
    """'catering.restaurant.italian' -> 'italian' (used when OSM has no cuisine tag)."""
    subtypes = [c.split(".")[2] for c in categories
                if c.startswith("catering.") and c.count(".") == 2]
    return ", ".join(dict.fromkeys(subtypes))


def _text(value) -> str:
    """OSM data is messy: a name can arrive as a number (e.g. a cafe called 1)."""
    return str(value).strip() if value is not None else ""


def _parse_one(f: dict) -> Place | None:
    p = f.get("properties") or {}
    name, lat, lon = _text(p.get("name")), p.get("lat"), p.get("lon")
    if not name or lat is None or lon is None:
        return None
    categories = [c for c in (p.get("categories") or []) if isinstance(c, str)]
    raw = (p.get("datasource") or {}).get("raw") or {}
    tags = {k: _text(raw[k]).replace(";", ", ") for k in RAW_TAGS if raw.get(k)}
    if "cuisine" not in tags:
        cuisine = _cuisine_from_categories(categories)
        if "catering.ice_cream" in categories:
            cuisine = "ice_cream"
        if cuisine:
            tags["cuisine"] = cuisine
    if "website" not in tags and p.get("website"):
        tags["website"] = _text(p["website"])
    osm_id = raw.get("osm_id")
    return Place(
        id=f"geo/{osm_id or p.get('place_id') or name}",
        name=_text(raw.get("name:en")) or name,
        category="cafe" if CAFE_CATEGORIES & set(categories) else "restaurant",
        lat=float(lat), lon=float(lon), tags=tags,
    )


def parse_features(features: list[dict]) -> list[Place]:
    places: list[Place] = []
    seen: set[str] = set()
    for f in features:
        try:
            place = _parse_one(f)
        except (TypeError, ValueError, AttributeError) as e:
            # One broken record must not cost us the whole city's food
            log.warning("geoapify: skipped bad feature (%s: %s)", type(e).__name__, e)
            continue
        if place is None or place.name.casefold() in seen:
            continue
        seen.add(place.name.casefold())
        places.append(place)
    return places


def quarters(lat: float, lon: float, radius_m: int) -> list[str]:
    """Four "rect:lon1,lat1,lon2,lat2" filters covering the square around the circle."""
    dlat = radius_m / 111_320
    dlon = radius_m / (111_320 * math.cos(math.radians(lat)))
    return [f"rect:{lo1:.6f},{la1:.6f},{lo2:.6f},{la2:.6f}"
            for lo1, lo2 in ((lon - dlon, lon), (lon, lon + dlon))
            for la1, la2 in ((lat, lat + dlat), (lat - dlat, lat))]


async def _fetch_area(client: httpx.AsyncClient, area: str, api_key: str) -> list[dict]:
    try:
        resp = await client.get(PLACES_URL, params={
            "categories": CATEGORIES,
            "filter": area,                 # Geoapify order: lon,lat
            "limit": LIMIT,
            "apiKey": api_key,
        }, timeout=TIMEOUT_S)
        resp.raise_for_status()
        return resp.json().get("features", [])
    except httpx.HTTPStatusError as e:
        # 401/403 = bad key, 429 = daily quota used up
        raise FoodUnavailable(f"geoapify -> HTTP {e.response.status_code}") from e
    except (httpx.TransportError, ValueError) as e:
        raise FoodUnavailable(f"geoapify -> {type(e).__name__}") from e


async def fetch_geoapify_food(client: httpx.AsyncClient, lat: float, lon: float,
                              radius_m: int, api_key: str) -> list[Place]:
    """Food all over the city: four quarters in parallel; a failed quarter is skipped."""
    if not api_key:
        raise FoodUnavailable("geoapify: no GEOAPIFY_API_KEY")
    results = await asyncio.gather(*(_fetch_area(client, q, api_key)
                                     for q in quarters(lat, lon, radius_m)),
                                   return_exceptions=True)
    for res in results:  # a real bug must not hide behind "service down"
        if isinstance(res, Exception) and not isinstance(res, FoodUnavailable):
            raise res
    ok = [r for r in results if not isinstance(r, Exception)]
    if not ok:
        raise results[0]
    if len(ok) < len(results):
        log.warning("geoapify: %d of %d quarters failed", len(results) - len(ok), len(results))
    return parse_features([f for features in ok for f in features])
