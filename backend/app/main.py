"""FastAPI entry point: POST /plan builds a walking itinerary for a city."""
import logging
import os
import time

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

from .models import PlanRequest, PlanResponse
from .places import CityNotFound, PlacesUnavailable, fetch_places, geocode_city
from .planners import PlannerError, make_planner

load_dotenv()

USER_AGENT = os.getenv("USER_AGENT", "TropaPlanner/0.1")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tropa")

app = FastAPI(title="Tropa planner", version="0.2.0")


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
        planner = make_planner()  # per request: .env edits apply after --reload
    except PlannerError as e:
        raise HTTPException(e.status, e.message)

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=20) as http:
        try:
            lat, lon, _ = await geocode_city(http, req.city)
        except CityNotFound:
            raise HTTPException(404, f"City not found: {req.city}")
        log.info("geocode %s -> %.4f,%.4f (%.1fs)", req.city, lat, lon, time.monotonic() - t0)

        try:
            places = await fetch_places(http, lat, lon)
        except (PlacesUnavailable, httpx.HTTPError) as e:
            # All Overpass mirrors failed; the message lists each one's error
            raise HTTPException(503, f"Places service unavailable: {e}")
        log.info("places: %d candidates (%.1fs)", len(places), time.monotonic() - t0)

    if len(places) < 5:
        raise HTTPException(422, "Too few places found for this city")

    try:
        days = await planner.plan(req, places)
    except PlannerError as e:
        raise HTTPException(e.status, e.message)
    if not days:
        raise HTTPException(502, f"{planner.name}: returned an empty itinerary")
    log.info("plan[%s]: %d days (%.1fs total)", planner.name, len(days), time.monotonic() - t0)

    return PlanResponse(city=req.city, center_lat=lat, center_lon=lon,
                        days=days, candidates_count=len(places))
