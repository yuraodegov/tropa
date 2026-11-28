"""FastAPI entry point: POST /plan builds a walking itinerary for a city."""
import logging
import os
import time

import anthropic
import httpx
from anthropic import AsyncAnthropic
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

from .models import PlanRequest, PlanResponse
from .places import CityNotFound, PlacesUnavailable, fetch_places, geocode_city
from .planner import plan_days

load_dotenv()

MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
USER_AGENT = os.getenv("USER_AGENT", "TropaPlanner/0.1")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tropa")

app = FastAPI(title="Tropa planner", version="0.1.1")
# Fail fast instead of hanging for minutes; SDK retries twice by default
llm = AsyncAnthropic(timeout=90.0, max_retries=1)  # reads ANTHROPIC_API_KEY from env


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "model": MODEL,
            "api_key_set": bool(os.getenv("ANTHROPIC_API_KEY"))}


@app.post("/plan", response_model=PlanResponse)
async def plan(req: PlanRequest) -> PlanResponse:
    t0 = time.monotonic()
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
        days = await plan_days(llm, MODEL, req, places)
    except anthropic.AuthenticationError:
        raise HTTPException(502, "Claude: invalid API key (check ANTHROPIC_API_KEY in .env)")
    except anthropic.NotFoundError:
        raise HTTPException(502, f"Claude: model not found '{MODEL}' (check CLAUDE_MODEL)")
    except anthropic.APIStatusError as e:
        # e.g. 400 low credit balance, 429 rate limit, 529 overloaded
        raise HTTPException(502, f"Claude: HTTP {e.status_code}: {e.message}")
    except anthropic.APIConnectionError as e:
        raise HTTPException(504, f"Claude: connection failed or timed out: {e}")
    except StopIteration:
        raise HTTPException(502, "Claude: answered without the itinerary tool call")
    log.info("plan: %d days (%.1fs total)", len(days), time.monotonic() - t0)

    return PlanResponse(city=req.city, center_lat=lat, center_lon=lon,
                        days=days, candidates_count=len(places))
