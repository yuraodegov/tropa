"""FastAPI entry point: POST /plan builds a walking itinerary for a city."""
import asyncio
import logging
import mimetypes
import os
import re
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .cache import FOREVER_S, cache_get, cache_put
from .models import Place, PlanRequest, PlanResponse
from .seed import find_by_name, find_by_point, load_seeds, seed_places
from .placeinfo import QID_RE, InfoUnavailable, NoInfo, fetch_place_info
from .places import (CityNotFound, GeocoderUnavailable, PlacesUnavailable, RegionTooLarge,
                     fetch_city_places, geocode_city)
from .planners import PlannerError, make_planner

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
PLACES_CACHE_VERSION = "v5"  # v5: sights from Wikidata SPARQL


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
    try:
        planner = make_planner()  # .env is read at startup: restart the server after editing it
    except PlannerError as e:
        raise api_error(e.status, "planner_error", e.message)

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
                raise api_error(404, "city_not_found", f"City not found: {req.city}")
            except RegionTooLarge as e:
                # Country or region: there is no single walkable center to plan around
                raise api_error(422, "region_too_large",
                                f"'{e.name}' is a country or region, not a city", name=e.name)
            except GeocoderUnavailable as e:
                # All geocoders refused or failed: a clear 503, never a bare 500
                raise api_error(503, "geocoder_down", f"Geocoding service unavailable: {e}")
            cache_put(geo_key, [lat, lon])
        log.info("geocode %s -> %.4f,%.4f%s (%.1fs)", req.city, lat, lon,
                 " [cache]" if cached_geo else "", time.monotonic() - t0)

        places, source, warnings = await load_places(http, req.city, lat, lon)
        log.info("places: %d candidates [%s] (%.1fs)", len(places), source,
                 time.monotonic() - t0)

    if len(places) < 5:
        raise api_error(422, "too_few_places", "Too few places found for this city")

    # Show names in the user's language when OSM has them (name:ru, name:he...).
    # Copies: the cached list stays language-neutral for other requests.
    places = [p.model_copy(update={"name": p.tags.get(f"name:{req.lang}") or p.name})
              for p in places]

    try:
        days = await planner.plan(req, places)
    except PlannerError as e:
        raise api_error(e.status, "planner_error", e.message)
    if not days:
        raise api_error(502, "empty_plan", f"{planner.name}: returned an empty itinerary")
    log.info("plan[%s]: %d days (%.1fs total)", planner.name, len(days), time.monotonic() - t0)

    return PlanResponse(city=req.city, center_lat=lat, center_lon=lon,
                        days=days, candidates_count=len(places), warnings=warnings)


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
            raise api_error(404, "no_info", "No Wikipedia article or photo for this place")
        except InfoUnavailable as e:
            raise api_error(503, "info_down", f"Wikipedia unavailable: {e}")
    cache_put(key, info)
    return info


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
            raise api_error(503, "places_down", f"Places service unavailable: {e}")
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
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
