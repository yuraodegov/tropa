"""Real places from OpenStreetMap: Nominatim (geocoding) + Overpass (POIs),
ranked by Wikidata popularity."""
import asyncio
import logging
import os

import httpx

from .geo import haversine_m
from .models import Place
from .geoapify_food import FoodUnavailable, fetch_geoapify_food
from .wikidata_sights import SightsUnavailable, fetch_wikidata_sights

log = logging.getLogger("tropa")

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
# Photon (komoot): free OSM geocoder, no key. Fallback when Nominatim refuses
# requests from shared cloud IPs (seen on Render: non-standard HTTP 629)
PHOTON_URL = "https://photon.komoot.io/api/"
# Public Overpass servers are free and often overloaded (429/502/504),
# so we try mirrors in order until one answers
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

MAIN_OVERPASS_TIMEOUT_S = 70
MIRROR_TIMEOUT_S = 30

# Search radius around the city center; tourist cores fit well inside 3 km
RADIUS_M = 3000
# Hard caps keep the LLM prompt small (cost) and focused (quality).
# Sights are cut by popularity, so famous places are never dropped.
MAX_SIGHTS = 60
# More food than sights: a food walk needs several options per meal and area
MAX_FOOD = 300
# Food is spread over a grid of cells this size before the cap: every district keeps
# its restaurants instead of the best-described ones, which cluster in the center
FOOD_CELL_M = 400

WIKIDATA_URL = "https://www.wikidata.org/w/api.php"
WIKIDATA_BATCH = 50      # wbgetentities accepts at most 50 ids per call
WIKIDATA_PARALLEL = 3    # be polite to a free public API


class CityNotFound(Exception):
    pass


class GeocoderUnavailable(Exception):
    """Every geocoding service failed (blocked, down, garbage); message lists why."""


class RegionTooLarge(Exception):
    """The name is a country or a region, not a city: a 3 km walk around its
    geometric center lands in the middle of nowhere (Israel -> Negev desert)."""

    def __init__(self, name: str):
        super().__init__(name)
        self.name = name


# Place types that are bigger than a walkable city center (Nominatim "addresstype",
# Photon "type"). Deliberately NOT the numeric place_rank: capitals such as Kyiv,
# Tbilisi, Berlin or Vienna are cities AND first-level regions, so their rank
# looks like a region's while their type is still "city".
TOO_LARGE_TYPES = {"country", "state", "region", "province", "state_district", "continent"}


# A start point (hotel, port) is looked up near the city first: "Central stay" exists
# in many cities, and the one in the city being planned is the one meant
NEAR_DEG = 0.5  # ~50 km around the city


async def _nominatim(client: httpx.AsyncClient, city: str, any_place: bool = False,
                     near: tuple[float, float] | None = None) -> tuple[float, float, str] | None:
    data = []
    if near:
        lat, lon = near
        resp = await client.get(NOMINATIM_URL, params={
            "q": city, "format": "jsonv2", "limit": 1, "bounded": 1,
            "viewbox": f"{lon - NEAR_DEG},{lat + NEAR_DEG},{lon + NEAR_DEG},{lat - NEAR_DEG}"})
        resp.raise_for_status()
        data = resp.json()
    if not data:
        resp = await client.get(NOMINATIM_URL, params={"q": city, "format": "jsonv2", "limit": 1})
        resp.raise_for_status()
        data = resp.json()
    if not data:
        return None
    if not any_place and data[0].get("addresstype") in TOO_LARGE_TYPES:
        # Moscow, Saint Petersburg, Vienna, Hamburg: a city AND a region with the same
        # name, and the region comes first. Ask again for the city itself.
        resp = await client.get(NOMINATIM_URL, params={"q": city, "format": "jsonv2", "limit": 1,
                                                       "featureType": "city"})
        resp.raise_for_status()
        retry = resp.json()
        if not retry or retry[0].get("addresstype") in TOO_LARGE_TYPES:
            raise RegionTooLarge(data[0].get("name") or city)
        data = retry
    return float(data[0]["lat"]), float(data[0]["lon"]), data[0]["display_name"]


async def _photon(client: httpx.AsyncClient, city: str, any_place: bool = False,
                  near: tuple[float, float] | None = None) -> tuple[float, float, str] | None:
    # osm_tag=place: prefer cities/towns over shops or streets with the same name
    params = {"q": city, "limit": 1}
    if not any_place:
        params["osm_tag"] = "place"
    if near:  # a bias, not a limit: the nearest match wins
        params["lat"], params["lon"] = near
    resp = await client.get(PHOTON_URL, params=params)
    resp.raise_for_status()
    features = resp.json().get("features", [])
    if not features:
        return None
    lon, lat = features[0]["geometry"]["coordinates"]  # GeoJSON order: [lon, lat]
    props = features[0].get("properties", {})
    if not any_place and props.get("type") in TOO_LARGE_TYPES:
        # Same city-and-region case as in _nominatim: ask for a city explicitly
        resp = await client.get(PHOTON_URL, params={"q": city, "limit": 1, "osm_tag": "place:city"})
        resp.raise_for_status()
        retry = resp.json().get("features", [])
        if not retry or retry[0].get("properties", {}).get("type") in TOO_LARGE_TYPES:
            raise RegionTooLarge(props.get("name") or city)
        lon, lat = retry[0]["geometry"]["coordinates"]
        props = retry[0].get("properties", {})
    name = ", ".join(x for x in (props.get("name"), props.get("country")) if x)
    return float(lat), float(lon), name


GEOCODERS = (("nominatim", _nominatim), ("photon", _photon))


async def geocode_city(client: httpx.AsyncClient, city: str, any_place: bool = False,
                       near: tuple[float, float] | None = None) -> tuple[float, float, str]:
    """Return (lat, lon, display_name) of the city center.

    any_place=True: any named point (a port, a station, a hotel), not only a city.

    Tries each geocoder in order. "Not found" from a working service is final;
    errors (blocked, 5xx, bad JSON, timeout) move on to the next service.
    """
    errors: list[str] = []
    for name, geocode in GEOCODERS:
        try:
            result = await (geocode(client, city, any_place, near) if near
                            else geocode(client, city, any_place))
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as e:
            # HTTPStatusError's text is long; the status code is what matters
            reason = (f"HTTP {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError)
                      else type(e).__name__)
            errors.append(f"{name} -> {reason}")
            log.warning("geocoder failed: %s", errors[-1])
            continue
        if result is None:
            raise CityNotFound(city)
        return result
    raise GeocoderUnavailable("; ".join(errors))


def _build_query(lat: float, lon: float, part: str = "all") -> str:
    """part="all": sights + food (fallback path); part="food": restaurants and cafes only."""
    around = f"(around:{RADIUS_M},{lat},{lon})"
    # Sights require a wikidata tag: a cheap but effective "is it notable" filter.
    # Food requires a cuisine tag: filters out half-empty entries.
    sights = f"""
  nwr["tourism"~"^(attraction|museum|viewpoint|gallery)$"]["name"]["wikidata"]{around};
  nwr["historic"~"^(monument|castle|ruins|archaeological_site|memorial)$"]["name"]["wikidata"]{around};
  nwr["leisure"="park"]["name"]["wikidata"]{around};""" if part == "all" else ""
    # Restaurants and cafes are almost always mapped as points: "nw" is lighter than "nwr"
    food = f"""
  nw["amenity"~"^(restaurant|cafe)$"]["name"]["cuisine"]{around};
  nw["amenity"="ice_cream"]["name"]{around};"""
    return f"""
[out:json][timeout:60];
({sights}{food}
);
out center tags;
"""


def _category(tags: dict[str, str]) -> str:
    amenity = tags.get("amenity")
    if amenity in ("restaurant", "cafe"):
        return amenity
    if amenity == "ice_cream":  # gelato shop: a "cafe" stop for the planner
        return "cafe"
    tourism = tags.get("tourism")
    if tourism in ("museum", "gallery"):
        return "museum"
    if tourism == "viewpoint":
        return "viewpoint"
    if tags.get("leisure") == "park":
        return "park"
    return "sight"


# Only tags that help the LLM decide; drop the rest to save tokens
_USEFUL_TAGS = ("cuisine", "opening_hours", "historic", "tourism", "wikipedia", "wikidata", "fee",
                "website",
                # Names in the app's languages: shown instead of the local name when present
                "name:ru", "name:en", "name:he")


def parse_overpass(elements: list[dict]) -> list[Place]:
    """Convert Overpass elements to deduplicated places (no caps, no ranking)."""
    places: list[Place] = []
    seen_names: set[str] = set()
    for el in elements:
        tags = el.get("tags", {})
        name = tags.get("name")
        # Ways/relations carry coordinates in "center"
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        if not name or lat is None or lon is None:
            continue
        # Same object is often mapped twice (node + building way)
        key = name.casefold()
        if key in seen_names:
            continue
        seen_names.add(key)
        place = Place(
            id=f"{el['type']}/{el['id']}",
            name=tags.get("name:en") or name,
            category=_category(tags),
            lat=float(lat),
            lon=float(lon),
            # OSM writes multi-values as "a;b"; make them readable once, here
            tags={k: tags[k].replace(";", ", ") for k in _USEFUL_TAGS if k in tags},
        )
        if tags.get("amenity") == "ice_cream" and "cuisine" not in place.tags:
            place.tags["cuisine"] = "ice_cream"
        places.append(place)
    return places


def rank_and_cap(places: list[Place]) -> list[Place]:
    """Most popular sights first, then food; both capped."""
    sights = [p for p in places if p.category not in ("restaurant", "cafe")]
    food = [p for p in places if p.category in ("restaurant", "cafe")]
    # sorted() is stable: equal popularity keeps Overpass order
    sights = sorted(sights, key=lambda p: -p.popularity)
    return sights[:MAX_SIGHTS] + spread_food(food, MAX_FOOD)


def spread_food(food: list[Place], cap: int) -> list[Place]:
    """Cap food evenly over the map: round-robin over grid cells.

    Inside a cell, well-described places (hours, site, cuisine) go first: they are
    usually the established ones. Food has no fame signal like sights do.
    """
    cells: dict[tuple[int, int], list[Place]] = {}
    for p in sorted(food, key=lambda p: -len(p.tags)):
        key = (int(p.lat * 111_320 // FOOD_CELL_M), int(p.lon * 111_320 // FOOD_CELL_M))
        cells.setdefault(key, []).append(p)
    out: list[Place] = []
    queues = list(cells.values())
    while queues and len(out) < cap:
        for q in queues:
            if q and len(out) < cap:
                out.append(q.pop(0))
        queues = [q for q in queues if q]
    return out


def count_sitelinks(entity: dict) -> int:
    """Wikipedia editions only: 'enwiki', 'itwiki'... (skip wikivoyage, wikiquote, commons)."""
    links = entity.get("sitelinks", {})
    return sum(1 for k in links if k.endswith("wiki") and k != "commonswiki")


async def add_popularity(client: httpx.AsyncClient, places: list[Place]) -> None:
    """Fill Place.popularity from Wikidata. Best effort: on failure values stay 0."""
    by_qid: dict[str, list[Place]] = {}
    for p in places:
        qid = p.tags.get("wikidata", "")
        if qid.startswith("Q"):
            by_qid.setdefault(qid, []).append(p)
    qids = list(by_qid)
    if not qids:
        return

    sem = asyncio.Semaphore(WIKIDATA_PARALLEL)

    async def fetch(batch: list[str]) -> dict:
        async with sem:
            resp = await client.get(WIKIDATA_URL, params={
                "action": "wbgetentities", "ids": "|".join(batch),
                "props": "sitelinks", "format": "json"}, timeout=15)
            resp.raise_for_status()
            return resp.json().get("entities", {})

    batches = [qids[i:i + WIKIDATA_BATCH] for i in range(0, len(qids), WIKIDATA_BATCH)]
    results = await asyncio.gather(*(fetch(b) for b in batches), return_exceptions=True)
    failed = 0
    for res in results:
        if isinstance(res, Exception):
            failed += 1
            continue
        for qid, entity in res.items():
            for p in by_qid.get(qid, []):
                p.popularity = count_sitelinks(entity)
    if failed:
        log.warning("wikidata: %d of %d batches failed, ranking is partial",
                    failed, len(batches))


class PlacesUnavailable(Exception):
    pass


async def fetch_food(client: httpx.AsyncClient, lat: float, lon: float) -> list[Place]:
    """Restaurants/cafes: Geoapify first (reliable, needs a free key), Overpass second."""
    try:
        return await fetch_geoapify_food(client, lat, lon, RADIUS_M,
                                         os.getenv("GEOAPIFY_API_KEY", ""))
    except FoodUnavailable as e:
        log.warning("food via geoapify failed: %s; trying overpass", e)
    try:
        places = await fetch_overpass(client, lat, lon, part="food")
    except PlacesUnavailable as e:
        raise PlacesUnavailable(f"food: {e}") from e
    return [p for p in places if p.category in ("restaurant", "cafe")]


async def fetch_city_places(client: httpx.AsyncClient, lat: float,
                            lon: float) -> tuple[list[Place], list[str]]:
    """Sights from Wikidata + food (Geoapify, else Overpass), in parallel.
    Returns (places, warnings).

    - both OK: the normal case;
    - food failed: plan with sights only, warning "food_unavailable";
    - sights failed: old path, everything from Overpass + popularity lookups;
    - both failed: PlacesUnavailable listing every reason.
    """
    sights_res, food_res = await asyncio.gather(
        fetch_wikidata_sights(client, lat, lon, RADIUS_M),
        fetch_food(client, lat, lon),
        return_exceptions=True,
    )
    for res in (sights_res, food_res):  # real bugs must not hide behind "service down"
        if isinstance(res, Exception) and not isinstance(res, (SightsUnavailable, PlacesUnavailable)):
            raise res

    if isinstance(sights_res, SightsUnavailable):
        log.warning("wikidata sights failed: %s", sights_res)
        if isinstance(food_res, PlacesUnavailable):
            raise PlacesUnavailable(f"{sights_res}; {food_res}")
        try:
            return await fetch_places(client, lat, lon), []
        except PlacesUnavailable:
            # Overpass is down for sights too, but we do have food: plan around food
            return rank_and_cap(food_res), ["sights_unavailable"]

    warnings: list[str] = []
    food: list[Place] = []
    if isinstance(food_res, PlacesUnavailable):
        log.warning("food unavailable: %s", food_res)
        warnings.append("food_unavailable")
    else:
        food = food_res
    return rank_and_cap(sights_res + food), warnings


async def fetch_places(client: httpx.AsyncClient, lat: float, lon: float,
                       urls: list[str] | None = None) -> list[Place]:
    """Old path, now the fallback: everything from Overpass, popularity from Wikidata."""
    places = await fetch_overpass(client, lat, lon, urls)
    await add_popularity(client, places)
    return rank_and_cap(places)


async def fetch_overpass(client: httpx.AsyncClient, lat: float, lon: float,
                         urls: list[str] | None = None, part: str = "all") -> list[Place]:
    """Query Overpass, falling back to the next mirror on overload or network error."""
    query = _build_query(lat, lon, part)
    errors: list[str] = []
    for i, url in enumerate(urls or OVERPASS_URLS):
        # The main server gets more time: in the evening it is slow, not dead.
        # Mirrors keep 30 s so the whole chain stays under ~3 minutes.
        timeout = MAIN_OVERPASS_TIMEOUT_S if i == 0 else MIRROR_TIMEOUT_S
        try:
            resp = await client.post(url, data={"data": query}, timeout=timeout)
            # 429 = rate limited, 5xx = overloaded: try the next mirror
            if resp.status_code == 429 or resp.status_code >= 500:
                errors.append(f"{url} -> HTTP {resp.status_code}")
            else:
                resp.raise_for_status()
                try:
                    data = resp.json()
                except ValueError:
                    # 200 with an HTML page instead of JSON: keep its start, it says why
                    snippet = " ".join(resp.text[:120].split())
                    errors.append(f"{url} -> not JSON: {snippet!r}")
                    log.warning("overpass failed: %s", errors[-1])
                    continue
                return parse_overpass(data.get("elements", []))
        except httpx.TransportError as e:
            errors.append(f"{url} -> {type(e).__name__}")
        log.warning("overpass failed: %s", errors[-1])
    raise PlacesUnavailable("; ".join(errors))


# --- Map search: any named place near the city (for "add a place") -----------

# Farther than this from the city center is another trip, not a stop of this walk
SEARCH_RADIUS_KM = 30
SEARCH_LIMIT = 8
# Photon knows these result languages; others get the local names ("default")
PHOTON_LANGS = {"en", "de", "fr"}

# (OSM key, value) -> our category; "*" matches any value of that key
_SEARCH_CATEGORIES = {
    ("tourism", "museum"): "museum", ("tourism", "gallery"): "museum",
    ("tourism", "viewpoint"): "viewpoint",
    ("leisure", "park"): "park", ("leisure", "garden"): "park",
    ("boundary", "national_park"): "park",
    ("amenity", "restaurant"): "restaurant", ("amenity", "fast_food"): "restaurant",
    ("amenity", "pub"): "restaurant", ("amenity", "bar"): "restaurant",
    ("amenity", "cafe"): "cafe", ("amenity", "ice_cream"): "cafe",
    ("shop", "*"): "shop",
}
# Whole cities, regions, countries are not a stop of a walk
_SEARCH_SKIP_TYPES = {"country", "state", "region", "province", "county", "city", "continent"}


def search_category(osm_key: str, osm_value: str) -> str:
    return (_SEARCH_CATEGORIES.get((osm_key, osm_value))
            or _SEARCH_CATEGORIES.get((osm_key, "*"))
            or "sight")


def _photon_hit(feature: dict) -> tuple[Place, str] | None:
    props = feature.get("properties", {})
    name = props.get("name")
    coords = feature.get("geometry", {}).get("coordinates") or []
    if not name or len(coords) != 2 or props.get("type") in _SEARCH_SKIP_TYPES:
        return None
    lon, lat = coords
    osm = f"{props.get('osm_type', '')}{props.get('osm_id', '')}"
    place = Place(id=f"osm/{osm}" if osm else f"pt/{lat:.5f},{lon:.5f}", name=name,
                  category=search_category(props.get("osm_key", ""), props.get("osm_value", "")),
                  lat=float(lat), lon=float(lon))
    street = " ".join(x for x in (props.get("street"), props.get("housenumber")) if x)
    subtitle = ", ".join(x for x in (street, props.get("district") or props.get("city")) if x)
    return place, subtitle


async def search_map(client: httpx.AsyncClient, query: str, lat: float, lon: float,
                     lang: str = "en") -> list[tuple[Place, str]]:
    """Named places matching `query` near (lat, lon): Photon geocoder with a location bias.

    Returns (place, subtitle) pairs, nearest first, at most SEARCH_LIMIT.
    """
    params = {"q": query, "lat": lat, "lon": lon, "limit": 15,
              "lang": lang if lang in PHOTON_LANGS else "default"}
    resp = await client.get(PHOTON_URL, params=params)
    resp.raise_for_status()
    hits = [h for h in map(_photon_hit, resp.json().get("features", [])) if h]
    near = [(p, sub) for p, sub in hits
            if haversine_m(lat, lon, p.lat, p.lon) <= SEARCH_RADIUS_KM * 1000]
    near.sort(key=lambda h: haversine_m(lat, lon, h[0].lat, h[0].lon))
    return near[:SEARCH_LIMIT]
