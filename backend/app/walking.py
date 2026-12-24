"""Walking paths along the streets between the stops of a day, with the turns.

Asked once, when the plan is built (at home, online). The paths and turns are saved
with the plan, so the app can show the way and the next turn in the city without
internet. Source: the FOSSGIS OSRM server with a foot profile (free, OSM data,
community-run): one request per day with all its stops, cached for 30 days.
A failure is never fatal: the plan keeps its straight lines and estimated minutes.
"""
import hashlib
import logging
import math
import os

import httpx

from .geo import WALK_SPEED_M_PER_MIN
from .models import Day, Step

log = logging.getLogger("tropa")

ROUTING_URL = os.getenv("WALK_ROUTING_URL", "https://routing.openstreetmap.de/routed-foot")
# Short: if the server refuses Render, the phone fetches the paths itself (app.js)
TIMEOUT_S = 8
# OSRM servers accept up to ~100 waypoints; a day has at most ~15 stops
MAX_STOPS = 50
# Path points closer than this to the simplified line are dropped: ~3 m on the map,
# invisible on a phone, and the saved plan stays small
SIMPLIFY_M = 3.0
COORD_DECIMALS = 5  # ~1 m


class PathsUnavailable(Exception):
    """The routing server did not answer usefully."""


def _xy(lon: float, lat: float, lat0: float) -> tuple[float, float]:
    """Degrees -> meters on a flat local projection (fine within a city)."""
    return (lon * 111_320 * math.cos(math.radians(lat0)), lat * 111_320)


def _point_segment_m(p, a, b) -> float:
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify(coords: list[list[float]], tolerance_m: float = SIMPLIFY_M) -> list[list[float]]:
    """Douglas-Peucker: keep the shape of a [[lon, lat], ...] line with fewer points."""
    if len(coords) < 3:
        return [list(c) for c in coords]
    lat0 = coords[0][1]
    pts = [_xy(lon, lat, lat0) for lon, lat in coords]
    keep = [False] * len(coords)
    keep[0] = keep[-1] = True
    stack = [(0, len(coords) - 1)]
    while stack:
        first, last = stack.pop()
        far_i, far_d = -1, tolerance_m
        for i in range(first + 1, last):
            d = _point_segment_m(pts[i], pts[first], pts[last])
            if d > far_d:
                far_i, far_d = i, d
        if far_i >= 0:
            keep[far_i] = True
            stack += [(first, far_i), (far_i, last)]
    return [list(c) for c, k in zip(coords, keep) if k]


def _round(coords: list[list[float]]) -> list[list[float]]:
    return [[round(c[0], COORD_DECIMALS), round(c[1], COORD_DECIMALS)] for c in coords]


def parse_route(data: dict, legs_expected: int) -> list[dict]:
    """OSRM answer -> one dict per leg: {"m": meters, "path": [[lon, lat]...], "steps": [Step]}."""
    if data.get("code") != "Ok" or not data.get("routes"):
        raise PathsUnavailable(f"routing -> {data.get('code', 'no route')}")
    legs = data["routes"][0].get("legs", [])
    if len(legs) != legs_expected:
        raise PathsUnavailable(f"routing -> {len(legs)} legs, expected {legs_expected}")
    out = []
    for leg in legs:
        path: list[list[float]] = []
        steps: list[Step] = []
        for st in leg.get("steps", []):
            line = (st.get("geometry") or {}).get("coordinates") or []
            # Consecutive steps share their joint point
            path += line[1:] if path and line and path[-1] == line[0] else line
            man = st.get("maneuver") or {}
            loc = man.get("location") or []
            # "depart" is the stop itself and "new name" is not a turn: nothing to say there
            if len(loc) == 2 and man.get("type") not in ("depart", "new name"):
                steps.append(Step(type=man.get("type", ""), modifier=man.get("modifier", ""),
                                  name=st.get("name", ""), lon=round(loc[0], COORD_DECIMALS),
                                  lat=round(loc[1], COORD_DECIMALS)))
        out.append({"m": round(leg.get("distance", 0)), "path": _round(simplify(path)),
                    "steps": steps})
    return out


def day_key(day: Day) -> str:
    coords = ";".join(f"{s.place.lon:.5f},{s.place.lat:.5f}" for s in day.stops)
    return "walk_v1_" + hashlib.sha1(coords.encode()).hexdigest()[:20]


async def fetch_day_legs(client: httpx.AsyncClient, day: Day) -> list[dict]:
    stops = day.stops[:MAX_STOPS]
    coords = ";".join(f"{s.place.lon:.6f},{s.place.lat:.6f}" for s in stops)
    url = f"{ROUTING_URL}/route/v1/foot/{coords}"
    try:
        resp = await client.get(url, params={"overview": "false", "steps": "true",
                                             "geometries": "geojson"}, timeout=TIMEOUT_S)
        if resp.status_code != 400:  # 400: OSRM says why in the JSON body (e.g. NoRoute)
            resp.raise_for_status()
        return parse_route(resp.json(), len(stops) - 1)
    except httpx.HTTPStatusError as e:
        raise PathsUnavailable(f"routing -> HTTP {e.response.status_code}") from e
    except (httpx.TransportError, ValueError, KeyError, TypeError) as e:
        raise PathsUnavailable(f"routing -> {type(e).__name__}") from e


def apply_legs(day: Day, legs: list[dict]) -> Day:
    """Real distances, minutes, paths and turns into the day's stops (stop 0 has none)."""
    stops = list(day.stops)
    for i, leg in enumerate(legs, start=1):
        if i >= len(stops):
            break
        meters = leg["m"]
        stops[i] = stops[i].model_copy(update={
            "walk_from_prev_m": meters,
            "walk_from_prev_min": max(1, round(meters / WALK_SPEED_M_PER_MIN)),
            "path": leg["path"],
            # From the cache the turns come back as plain dicts
            "steps": [st if isinstance(st, Step) else Step(**st) for st in leg["steps"]]})
    total = sum(s.walk_from_prev_m for s in stops)
    return day.model_copy(update={"stops": stops, "total_walk_km": round(total / 1000, 1)})
