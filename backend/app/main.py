"""FastAPI entry point: POST /plan builds a walking itinerary for a city."""
import asyncio
import logging
import mimetypes
import os
import re
import time
import unicodedata
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .cache import FOREVER_S, cache_get, cache_put
from .geo import haversine_m
from .geo import walk_estimate
from .models import Day, Place, PlanRequest, PlanResponse, SearchHit, Stop, Transfer
from .seed import find_by_name, find_by_point, load_seeds, seed_places
from .placeinfo import QID_RE, InfoUnavailable, NoInfo, fetch_place_info
from .places import (OVERPASS_URLS, RADIUS_M, CityNotFound, GeocoderUnavailable,
                     PlacesUnavailable, RegionTooLarge, fetch_city_places, geocode_city,
                     search_map)
from .planners import PlannerError, make_planner
from .planners.rule import NOTES, best_route, day_minutes, wants_shopping
from .shopping import ShopsUnavailable, fetch_shops
from .walking import PathsUnavailable, apply_legs, day_key, fetch_day_legs
from .transfer import StartTooFar, drive_estimate, one_way_minutes, walk_hours

load_dotenv()

# Wikimedia (Wikidata) answers 403 to a User-Agent without contact info,
# and Nominatim's policy asks for it too: "AppName/version (contact)"
USER_AGENT = os.getenv("USER_AGENT", "TropaPlanner/0.1 (https://github.com/yuraodegov/tropa)")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tropa")


class _SkipHealthChecks(logging.Filter):
    """Render calls /health every few seconds; those lines buried the useful ones."""

    def filter(self, record: logging.LogRecord) -> bool:
        return '"GET /health' not in record.getMessage()


logging.getLogger("uvicorn.access").addFilter(_SkipHealthChecks())


class _RedactKeys(logging.Filter):
    """httpx logs every request URL; Geoapify's key travels in the URL (?apiKey=...).
    Keys must never reach the Render logs."""

    _pattern = re.compile(r"(apiKey|api_key|key)=[^&\s\"']+", re.IGNORECASE)

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = self._pattern.sub(r"\1=***", message)
        if redacted != message:
            record.msg, record.args = redacted, ()
        return True


logging.getLogger("httpx").addFilter(_RedactKeys())

app = FastAPI(title="Tropa planner", version="0.3.0")


def api_error(status: int, code: str, message: str, **extra) -> HTTPException:
    """Error with a machine-readable code: clients show their own translated text
    for known codes and fall back to `message` (English) for anything else."""
    return HTTPException(status, {"code": code, "message": message, **extra})


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Last line of defence: a readable JSON error instead of a bare "500" text.
    The full traceback still goes to the server log."""
    log.exception("unhandled error on %s %s", request.method, request.url.path)
    message = f"Internal error: {type(exc).__name__}: {exc}"[:300]
    return JSONResponse(status_code=500, content={"detail": {"code": "internal", "message": message}})


# Bump when the places query or ranking changes, so old cache entries are ignored
PLACES_CACHE_VERSION = "v7"  # v7: food spread over the whole city (4 quarters, grid cap)


@app.get("/health")
async def health() -> dict:
    # Building the planner checks its config (key present) without calling any API
    try:
        planner = make_planner()
        return {"status": "ok", "planner": planner.name, "planner_ready": True}
    except PlannerError as e:
        return {"status": "ok", "planner": os.getenv("PLANNER", "rule"),
                "planner_ready": False, "error": e.message}


@app.post("/plan", response_model=PlanResponse)
async def plan(req: PlanRequest) -> PlanResponse:
    t0 = time.monotonic()
    asked = req  # hours before the transfer is taken out: the app rebuilds from this
    try:
        planner = make_planner()  # .env is read at startup: restart the server after editing it
    except PlannerError as e:
        raise api_error(e.status, "planner_error", e.message) from e

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=20) as http:
        geo_key = f"geo_v2_{req.city.strip()}"  # v2: countries are no longer cached as cities
        seed = find_by_name(SEEDS, req.city)
        # A seeded name skips the geocoder too (Nominatim refuses cloud IPs at times)
        cached_geo = [seed["lat"], seed["lon"]] if seed else cache_get(geo_key)
        if cached_geo:
            lat, lon = cached_geo
        else:
            try:
                lat, lon, _ = await geocode_city(http, req.city)
            except CityNotFound:
                raise api_error(404, "city_not_found", f"City not found: {req.city}") from None
            except RegionTooLarge as e:
                # Country or region: there is no single walkable center to plan around
                raise api_error(422, "region_too_large",
                                f"'{e.name}' is a country or region, not a city", name=e.name) from e
            except GeocoderUnavailable as e:
                # All geocoders refused or failed: a clear 503, never a bare 500
                raise api_error(503, "geocoder_down", f"Geocoding service unavailable: {e}") from e
            cache_put(geo_key, [lat, lon])
        log.info("geocode %s -> %.4f,%.4f%s (%.1fs)", req.city, lat, lon,
                 " [cache]" if cached_geo else "", time.monotonic() - t0)

        # Before the slow places fetch: a typo in the start name fails fast
        req, transfer, base = await start_point(http, req, lat, lon)

        places, source, warnings = await load_places(http, req.city, lat, lon)
        log.info("places: %d candidates [%s] (%.1fs)", len(places), source,
                 time.monotonic() - t0)
        if wants_shopping(req.interests):
            places, warnings = await with_shops(http, places, warnings, lat, lon)

    if len(places) < 5:
        raise api_error(422, "too_few_places", "Too few places found for this city")

    # Show names in the user's language when OSM has them (name:ru, name:he...).
    # Copies: the cached list stays language-neutral for other requests.
    places = [p.model_copy(update={"name": p.tags.get(f"name:{req.lang}") or p.name})
              for p in places]
    places = [*with_pins(places, req), *base]

    try:
        days = await planner.plan(req, places)
    except PlannerError as e:
        raise api_error(e.status, "planner_error", e.message) from e
    if not days:
        raise api_error(502, "empty_plan", f"{planner.name}: returned an empty itinerary")
    log.info("plan[%s]: %d days (%.1fs total)", planner.name, len(days), time.monotonic() - t0)
    days = with_base(days, base, req.lang)
    days, paths_ok = await with_walking_paths(days)
    warnings = [*warnings, *(["paths_unavailable"] if not paths_ok else []),
                *(["pinned_over_time"] if pins_over_time(req) else [])]

    return PlanResponse(city=req.city, center_lat=lat, center_lon=lon,
                        days=days, candidates_count=len(places), warnings=warnings,
                        transfer=transfer, request=asked)


def with_pins(places: list[Place], req: PlanRequest) -> list[Place]:
    """Candidates for this request: removed stops out, hand-added places in.

    A pinned place may come from the map search and not be a candidate at all;
    the planner may only use candidate ids, so it is added to the list here.
    """
    excluded = set(req.excluded) - {pin.place.id for pin in req.pinned}
    out = [p for p in places if p.id not in excluded]
    known = {p.id for p in out}
    for pin in req.pinned:
        if pin.place.id not in known:
            out.append(pin.place)
            known.add(pin.place.id)
    return out


def pins_over_time(req: PlanRequest) -> bool:
    """True when the places pinned to one day alone take longer than the day's hours.

    The planner keeps them anyway (the traveller chose them); the app says the day
    will be longer than planned, so the traveller can drop one or add hours.
    """
    by_day: dict[int, list[Place]] = {}
    for pin in req.pinned:
        by_day.setdefault(pin.day, []).append(pin.place)
    # Walking between the pins + time at each of them, meals not counted
    return any(day_minutes(best_route(places), []) > req.hours * 60
               for places in by_day.values())


# Less than this in the city after the transfers is not a walk worth planning
MIN_WALK_HOURS = 1.5


# A start point this close to the center is where you stay (a hotel in town): the walk
# starts and ends there. Farther away (a cruise port, a hotel out of town) it is a
# transfer by car or train, taken out of the time in the city.
BASE_MAX_M = 4000


async def start_point(http: httpx.AsyncClient, req: PlanRequest, lat: float,
                      lon: float) -> tuple[PlanRequest, Transfer | None, list[Place]]:
    """(request with the hours left, transfer or None, base places: [] or [start, end?])."""
    if not (req.start and req.start.strip()):
        return req, None, []
    s_lat, s_lon = await locate_start(http, req.start.strip(), lat, lon)
    if haversine_m(lat, lon, s_lat, s_lon) > BASE_MAX_M:
        transfer = await get_transfer(http, req, lat, lon, s_lat, s_lon)
        return req.model_copy(update={"hours": transfer.walk_hours}), transfer, []
    name = req.start.strip()
    base = [Place(id="base/start", name=name, category="start", lat=s_lat, lon=s_lon)]
    if req.return_to_start:
        base.append(Place(id="base/end", name=name, category="start", lat=s_lat, lon=s_lon))
    # Walking to the center and back comes out of the day's time
    _, minutes = walk_estimate(s_lat, s_lon, lat, lon)
    spent_h = minutes * (2 if req.return_to_start else 1) / 60
    log.info("base %s: %.1f km from the center", name, haversine_m(lat, lon, s_lat, s_lon) / 1000)
    return req.model_copy(update={"hours": max(MIN_WALK_HOURS, req.hours - spent_h)}), None, base


async def locate_start(http: httpx.AsyncClient, start: str, lat: float,
                       lon: float) -> tuple[float, float]:
    """Coordinates of the start point, looked up near the city first."""
    geo_key = f"geo_any_v2_{start}_{lat:.1f}_{lon:.1f}"
    cached = cache_get(geo_key)
    if cached:
        return cached[0], cached[1]
    try:
        s_lat, s_lon, _ = await geocode_city(http, start, any_place=True, near=(lat, lon))
    except CityNotFound:
        raise api_error(404, "start_not_found", f"Start point not found: {start}") from None
    except GeocoderUnavailable as e:
        raise api_error(503, "geocoder_down", f"Geocoding service unavailable: {e}") from e
    cache_put(geo_key, [s_lat, s_lon])
    return s_lat, s_lon


def with_base(days: list[Day], base: list[Place], lang: str) -> list[Day]:
    """Every day starts at the base (and ends there, if asked). The rule planner already
    puts it there; LLM planners do not know about it, so it is added here."""
    if not base:
        return days
    text = NOTES.get(lang, NOTES["en"])
    start, end = base[0], (base[1] if len(base) > 1 else None)
    out = []
    for day in days:
        stops = list(day.stops)
        if stops and stops[0].place.id != start.id:
            stops.insert(0, Stop(place=start, note=text["base_start"]))
        if end and stops[-1].place.id != end.id:
            stops.append(Stop(place=end, note=text["base_end"]))
        # Walks to and from the base are new: estimate them (real paths come next)
        for i in range(1, len(stops)):
            if stops[i].walk_from_prev_m == 0:
                a, b = stops[i - 1].place, stops[i].place
                m, minutes = walk_estimate(a.lat, a.lon, b.lat, b.lon)
                stops[i] = stops[i].model_copy(update={"walk_from_prev_m": m,
                                                       "walk_from_prev_min": minutes})
        total = sum(st.walk_from_prev_m for st in stops)
        out.append(day.model_copy(update={"stops": stops, "total_walk_km": round(total / 1000, 1)}))
    return out


async def get_transfer(http: httpx.AsyncClient, req: PlanRequest, city_lat: float,
                       city_lon: float, s_lat: float, s_lon: float) -> Transfer:
    """Estimate the drive from the start point, work out the hours left."""
    start = req.start.strip()
    drive_key = f"drive_v1_{s_lat:.3f}_{s_lon:.3f}_{city_lat:.3f}_{city_lon:.3f}"
    cached = cache_get(drive_key, ttl_s=30 * 24 * 3600)
    if cached:
        km, minutes, source = cached
    else:
        try:
            km, minutes, source = await drive_estimate(http, s_lat, s_lon, city_lat, city_lon)
        except StartTooFar as e:
            raise api_error(422, "start_too_far", f"Start point is {e.km:.0f} km from the city") from e
        if source == "osrm":  # a rough fallback is not worth keeping
            cache_put(drive_key, [km, minutes, source])

    one_way = one_way_minutes(minutes)
    left = walk_hours(req.hours, one_way, req.return_to_start)
    log.info("transfer %s -> %s: %.0f km, drive %d min [%s], %.1f h left",
             start, req.city, km, minutes, source, left)
    if left < MIN_WALK_HOURS:
        raise api_error(422, "no_time_left",
                        f"Transfers take most of the {req.hours:g} hours", one_way_min=one_way)
    return Transfer(from_name=start, from_lat=s_lat, from_lon=s_lon, distance_km=km,
                    drive_min=minutes, one_way_min=one_way, round_trip=req.return_to_start,
                    walk_hours=left, source=source)


# Cities fetched in advance and kept in git (backend/seed): no OSM calls needed
SEEDS = load_seeds()
log.info("seed cities: %d", len(SEEDS))

INFO_TTL_S = 30 * 24 * 3600  # Wikipedia lead texts and photos rarely change


@app.get("/place-info")
async def place_info(wikidata: str, lang: str = "en") -> dict:
    """Photo + short description for the place card (Wikipedia via Wikidata id)."""
    if not QID_RE.match(wikidata):
        raise api_error(422, "bad_id", "wikidata must look like Q12345")
    if lang not in ("ru", "en", "he"):
        lang = "en"
    key = f"info_v1_{wikidata}_{lang}"
    cached = cache_get(key, ttl_s=INFO_TTL_S)
    if cached:
        return cached
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=20) as http:
        try:
            info = await fetch_place_info(http, wikidata, lang)
        except NoInfo:
            raise api_error(404, "no_info", "No Wikipedia article or photo for this place") from None
        except InfoUnavailable as e:
            raise api_error(503, "info_down", f"Wikipedia unavailable: {e}") from e
    cache_put(key, info)
    return info


SEARCH_TTL_S = 7 * 24 * 3600
SEARCH_MIN_CHARS = 2
CITY_HITS = 5  # the city's own places first (they have photos and fame), then the map


def fold(text: str) -> str:
    """Case- and accent-free form for matching: "Café Ñandú" -> "cafe nandu"."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c)).replace("ё", "е")


def match_city_places(places: list[Place], query: str, lang: str) -> list[Place]:
    """The city's known places whose name (in any language) contains the query.

    A name that starts with the query beats one that only contains it; then fame.
    Names are shown in the user's language when OSM/Wikidata has one.
    """
    q = fold(query.strip())
    found: list[tuple[int, int, Place]] = []
    for p in places:
        names = [p.name, *(v for k, v in p.tags.items() if k.startswith("name:"))]
        folded = [fold(n) for n in names]
        if any(f.startswith(q) or f" {q}" in f for f in folded):
            rank = 0
        elif any(q in f for f in folded):
            rank = 1
        else:
            continue
        found.append((rank, -p.popularity, p))
    found.sort(key=lambda r: (r[0], r[1]))
    return [p.model_copy(update={"name": p.tags.get(f"name:{lang}") or p.name})
            for _, _, p in found]


@app.get("/search-place", response_model=list[SearchHit])
async def search_place(q: str, city: str, lat: float, lon: float,
                       lang: str = "en") -> list[SearchHit]:
    """Places to add to a plan: the city's known places first, then any place on the map.

    lat/lon = the plan's city center (the plan has it), so no geocoding is needed.
    """
    query = q.strip()
    if len(query) < SEARCH_MIN_CHARS or len(query) > 100:
        raise api_error(422, "bad_query", f"Query must be {SEARCH_MIN_CHARS}-100 characters")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise api_error(422, "bad_point", "lat/lon out of range")
    if lang not in ("ru", "en", "he"):
        lang = "en"

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=15) as http:
        try:
            places, _, _ = await load_places(http, city, lat, lon)
        except HTTPException:
            places = []  # places service down: the map search may still answer
        hits = [SearchHit(place=p, source="city")
                for p in match_city_places(places, query, lang)[:CITY_HITS]]

        key = f"search_v1_{lat:.3f}_{lon:.3f}_{lang}_{fold(query)}"
        cached = cache_get(key, ttl_s=SEARCH_TTL_S)
        if cached is not None:
            found = [(Place(**p), sub) for p, sub in cached]
        else:
            try:
                found = await search_map(http, query, lat, lon, lang)
                cache_put(key, [[p.model_dump(), sub] for p, sub in found])
            except (httpx.HTTPError, ValueError) as e:
                log.warning("map search failed: %s", type(e).__name__)
                found = []
                if not hits:
                    raise api_error(503, "search_down", "Map search unavailable") from e

    # The same place from both sources (or a few meters apart): keep the city's copy
    for place, subtitle in found:
        if any(h.place.name.casefold() == place.name.casefold()
               and haversine_m(h.place.lat, h.place.lon, place.lat, place.lon) < 150
               for h in hits):
            continue
        hits.append(SearchHit(place=place, subtitle=subtitle, source="map"))
    return hits


# Short map links (maps.app.goo.gl/..., maps.apple/p/...) hide the place in a redirect.
# A browser cannot follow it (no CORS), so the server does and returns where it ends.
LINK_HOSTS = {"maps.app.goo.gl", "goo.gl", "g.co", "maps.google.com", "www.google.com",
              "google.com", "maps.apple.com", "maps.apple"}


@app.get("/resolve-link")
async def resolve_link(u: str) -> dict:
    """Final URL of a short map link; the app reads the coordinates from it."""
    try:
        url = httpx.URL(u.strip())
    except (httpx.InvalidURL, ValueError) as e:
        raise api_error(422, "bad_link", "Not a link") from e
    if url.scheme not in ("http", "https") or url.host not in LINK_HOSTS:
        raise api_error(422, "bad_link", "Only Google Maps and Apple Maps links")
    async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0 (compatible; Tropa)"},
                                 follow_redirects=True, max_redirects=6, timeout=10) as http:
        try:
            resp = await http.get(url)
        except httpx.HTTPError as e:
            raise api_error(503, "link_down", f"Link not reachable: {type(e).__name__}") from e
    final = resp.url
    # In Europe Google stops at a cookie consent page; the place is in "continue"
    if final.host == "consent.google.com" and final.params.get("continue"):
        return {"url": final.params["continue"]}
    return {"url": str(final)}


# Offline maps: the web app saves the tiles of a plan's area on the phone.
# OpenFreeMap allows offline downloads (<= 3000 tiles and <= 50 MB each, <= 4 parallel
# requests) if they carry a User-Agent naming the app. A browser cannot set that
# header, so the download goes through this proxy. Only that one host is allowed.
MAP_HOST = "tiles.openfreemap.org"
MAP_PATH_RE = re.compile(r"^/[A-Za-z0-9._,@%/ -]{1,300}$")
MAP_MAX_BYTES = 5 * 1024 * 1024   # one tile/font/sprite file; real ones are < 1 MB


@app.get("/map-proxy")
async def map_proxy(u: str) -> Response:
    """Fetch one OpenFreeMap file (style, tile, font, sprite) for an offline download."""
    url = httpx.URL(u)
    if ".." in u or url.scheme != "https" or url.host != MAP_HOST or url.query \
            or not MAP_PATH_RE.match(url.path):
        raise api_error(422, "bad_map_url", "Only https://tiles.openfreemap.org/... is allowed")
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=20) as http:
        try:
            resp = await http.get(url)
        except httpx.HTTPError as e:
            raise api_error(503, "map_down", f"Map server unavailable: {type(e).__name__}") from e
    if resp.status_code != 200:
        raise api_error(resp.status_code if resp.status_code == 404 else 502, "map_error",
                        f"Map server answered HTTP {resp.status_code}")
    if len(resp.content) > MAP_MAX_BYTES:
        raise api_error(502, "map_error", "Map file too large")
    return Response(resp.content,
                    media_type=resp.headers.get("content-type", "application/octet-stream"),
                    headers={"Cache-Control": "public, max-age=86400"})


async def load_places(http: httpx.AsyncClient, city: str,
                      lat: float, lon: float) -> tuple[list[Place], str, list[str]]:
    """Places for a city center: seed -> fresh cache -> live APIs -> stale cache -> 503.

    Returns (places, source, warnings); source is "seed", "cache", "live" or "stale cache".
    """
    seed = find_by_point(SEEDS, lat, lon)
    if seed:
        return seed_places(seed), "seed", []

    key = f"places_{PLACES_CACHE_VERSION}_{lat:.3f}_{lon:.3f}"
    cached = cache_get(key)
    if cached:
        return [Place(**p) for p in cached], "cache", []

    # One fetch per city at a time: when two phones ask for the same city at
    # once, the second waits and then reads the cache instead of hitting the
    # free OSM services a second time from the same IP (they refuse that)
    lock = _city_locks.setdefault(key, asyncio.Lock())
    async with lock:
        cached = cache_get(key)
        if cached:
            return [Place(**p) for p in cached], "cache", []
        return await _fetch_and_cache(http, key, city, lat, lon)


WALK_TTL_S = 30 * 24 * 3600  # streets between two points rarely change


async def with_walking_paths(days: list) -> tuple[list, bool]:
    """Real walking paths and turns between the stops (see walking.py).

    Returns (days, ok); ok=False when some day got no paths (the plan is still fine:
    straight lines and estimated minutes). WALK_PATHS=0 switches the lookup off.
    """
    if os.getenv("WALK_PATHS", "1") == "0":
        return days, True
    ok = True
    out = []
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as http:
        for day in days:
            # After one refusal do not wait for the others: the phone fills the gaps itself
            if not ok or len(day.stops) < 2:
                out.append(day)
                continue
            key = day_key(day)
            legs = cache_get(key, ttl_s=WALK_TTL_S)
            if legs is None:
                try:
                    legs = [{**leg, "steps": [s.model_dump() for s in leg["steps"]]}
                            for leg in await fetch_day_legs(http, day)]
                except PathsUnavailable as e:
                    log.warning("walking paths: %s", e)
                    ok = False
                    out.append(day)
                    continue
                cache_put(key, legs)
            out.append(apply_legs(day, legs))
    return out, ok


async def with_shops(http: httpx.AsyncClient, places: list[Place], warnings: list[str],
                     lat: float, lon: float) -> tuple[list[Place], list[str]]:
    """Candidates plus places to shop; a warning when there are none (service down)."""
    shops = await load_shops(http, lat, lon)
    log.info("shops: %d", len(shops))
    if not shops:
        return places, [*warnings, "shops_unavailable"]
    return [*places, *shops], warnings


SHOPS_CACHE_VERSION = "v1"


async def load_shops(http: httpx.AsyncClient, lat: float, lon: float) -> list[Place]:
    """Places to shop near a city center, cached on their own for 7 days.

    Asked only for plans with "shopping". A failure gives an empty list (the plan
    is still built, with a warning) and is not cached, so the next plan tries again.
    """
    key = f"shops_{SHOPS_CACHE_VERSION}_{lat:.3f}_{lon:.3f}"
    cached = cache_get(key)
    if cached is not None:
        return [Place(**p) for p in cached]
    lock = _city_locks.setdefault(key, asyncio.Lock())
    async with lock:
        cached = cache_get(key)
        if cached is not None:
            return [Place(**p) for p in cached]
        try:
            shops = await fetch_shops(http, lat, lon, RADIUS_M,
                                      os.getenv("GEOAPIFY_API_KEY", ""), OVERPASS_URLS[0])
        except ShopsUnavailable as e:
            log.warning("shops unavailable: %s", e)
            stale = cache_get(key, ttl_s=FOREVER_S)
            return [Place(**p) for p in stale] if stale else []
        cache_put(key, [p.model_dump() for p in shops])
        return shops


# Grows by one small Lock per city ever asked: fine for this app's scale
_city_locks: dict[str, asyncio.Lock] = {}


async def _fetch_and_cache(http: httpx.AsyncClient, key: str, city: str,
                           lat: float, lon: float) -> tuple[list[Place], str, list[str]]:
    try:
        places, warnings = await fetch_city_places(http, lat, lon)
    except (PlacesUnavailable, httpx.HTTPError) as e:
        # All Overpass mirrors failed. An expired cache is still far better
        # than an error: a city center does not change in a few weeks.
        stale = cache_get(key, ttl_s=FOREVER_S)
        if not stale:
            # The message lists each mirror's error
            raise api_error(503, "places_down", f"Places service unavailable: {e}") from e
        log.warning("overpass down, using stale cache for %s", city)
        return [Place(**p) for p in stale], "stale cache", []

    # Cache only complete answers: no food or no popularity means a service
    # failed, so the next request should try again instead of reading a gap
    if warnings:
        log.warning("places not cached: %s", ", ".join(warnings))
    elif not any(p.popularity for p in places):
        log.warning("places not cached: no popularity data (Wikidata failed?)")
    else:
        cache_put(key, [p.model_dump() for p in places])
    return places, "live", warnings


# --- Web client (PWA) -------------------------------------------------------
# The same server hands out the web app: one address for the API and the site.
# Mounted LAST: a mount at "/" catches every path, so API routes must come first.
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
# Not in Python's default table; Chrome expects this type for the PWA manifest
mimetypes.add_type("application/manifest+json", ".webmanifest")
# App shell files: the browser must ask the server every time ("no-cache" still
# lets it reuse its copy when the ETag matches). Without this Safari kept an old
# app.js next to a new index.html after a deploy, and the page came up blank.
NO_CACHE_PATHS = {"/", "/index.html", "/app.js", "/guide.js", "/style.css", "/sw.js",
                  "/manifest.webmanifest"}


@app.middleware("http")
async def shell_no_cache(request: Request, call_next):
    response = await call_next(request)
    if request.method == "GET" and request.url.path in NO_CACHE_PATHS:
        response.headers["Cache-Control"] = "no-cache"
    return response
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
