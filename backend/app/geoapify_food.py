"""Restaurants and cafes from the Geoapify Places API (free plan, key required).

Same OpenStreetMap data as Overpass, but served by a commercial provider that
does not fall over in the evening. Free plan: 3000 credits/day, no card; it
asks for a visible "Powered by Geoapify" link, which the web app shows.
"""
import logging

import httpx

from .models import Place

log = logging.getLogger("tropa")

PLACES_URL = "https://api.geoapify.com/v2/places"
CATEGORIES = "catering.restaurant,catering.cafe,catering.ice_cream"
LIMIT = 150          # cheap: a few credits per call, plenty of choice per meal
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


async def fetch_geoapify_food(client: httpx.AsyncClient, lat: float, lon: float,
                              radius_m: int, api_key: str) -> list[Place]:
    if not api_key:
        raise FoodUnavailable("geoapify: no GEOAPIFY_API_KEY")
    try:
        resp = await client.get(PLACES_URL, params={
            "categories": CATEGORIES,
            "filter": f"circle:{lon},{lat},{radius_m}",   # Geoapify order: lon,lat
            "bias": f"proximity:{lon},{lat}",
            "limit": LIMIT,
            "apiKey": api_key,
        }, timeout=TIMEOUT_S)
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except httpx.HTTPStatusError as e:
        # 401/403 = bad key, 429 = daily quota used up
        raise FoodUnavailable(f"geoapify -> HTTP {e.response.status_code}") from e
    except (httpx.TransportError, ValueError) as e:
        raise FoodUnavailable(f"geoapify -> {type(e).__name__}") from e
    return parse_features(features)
