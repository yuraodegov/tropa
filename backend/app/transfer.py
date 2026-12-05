"""Getting from a start point (cruise port, hotel out of town) to the city and back.

Driving time comes from OSRM (free public routing on OpenStreetMap data).
There is no free worldwide timetable API for trains and buses, so the app
gives a Google Maps link for the real public transport options and plans
with a safety margin on top of the driving time.
"""
import logging

import httpx

from .geo import haversine_m

log = logging.getLogger("tropa")

OSRM_URL = "https://router.project-osrm.org/route/v1/driving/{lon1},{lat1};{lon2},{lat2}"
OSRM_TIMEOUT_S = 15
# Beyond this a day trip makes no sense (and it is probably a typo)
MAX_TRANSFER_KM = 250
# Fallback when OSRM is down: roads are ~1.3x the straight line, ~55 km/h door to door
ROAD_FACTOR = 1.3
FALLBACK_SPEED_KMH = 55
# A train or a taxi is rarely as fast as an empty road: waiting, getting to the
# station, traffic. Planned one-way time = drive * factor + extra.
SAFETY_FACTOR = 1.3
SAFETY_EXTRA_MIN = 15
# Back at the port well before the ship leaves
RETURN_BUFFER_MIN = 30


class StartTooFar(Exception):
    def __init__(self, km: float):
        super().__init__(f"{km:.0f} km")
        self.km = km


async def drive_estimate(client: httpx.AsyncClient, a_lat: float, a_lon: float,
                         b_lat: float, b_lon: float) -> tuple[float, int, str]:
    """(distance km, minutes, source) of a drive from A to B."""
    straight_km = haversine_m(a_lat, a_lon, b_lat, b_lon) / 1000
    if straight_km > MAX_TRANSFER_KM:
        raise StartTooFar(straight_km)
    url = OSRM_URL.format(lon1=a_lon, lat1=a_lat, lon2=b_lon, lat2=b_lat)
    try:
        resp = await client.get(url, params={"overview": "false"}, timeout=OSRM_TIMEOUT_S)
        resp.raise_for_status()
        route = resp.json()["routes"][0]
        return round(route["distance"] / 1000, 1), max(1, round(route["duration"] / 60)), "osrm"
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as e:
        log.warning("osrm failed (%s), using a straight-line estimate", type(e).__name__)
    km = straight_km * ROAD_FACTOR
    return round(km, 1), max(1, round(km / FALLBACK_SPEED_KMH * 60)), "estimate"


def one_way_minutes(drive_min: int) -> int:
    """Minutes to plan for one transfer, with a margin for transit and waiting."""
    return round(drive_min * SAFETY_FACTOR + SAFETY_EXTRA_MIN)


def walk_hours(total_hours: float, one_way_min: int, round_trip: bool) -> float:
    """Hours left for the city after the transfer(s) and the return buffer."""
    spent = one_way_min * (2 if round_trip else 1) + (RETURN_BUFFER_MIN if round_trip else 0)
    return round(total_hours - spent / 60, 1)
