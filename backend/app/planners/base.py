"""Shared planner pieces: interface, error type, LLM prompt/schema, output validation."""
import json
from typing import Protocol

from ..geo import walk_estimate
from ..models import Day, Place, PlanRequest, Stop


class PlannerError(Exception):
    """Planner failure that main.py turns into an HTTP error as is."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class Planner(Protocol):
    name: str

    async def plan(self, req: PlanRequest, places: list[Place]) -> list[Day]: ...


# --- Shared by LLM planners (Claude, Gemini) ------------------------------

ITINERARY_TOOL_NAME = "build_itinerary"
ITINERARY_TOOL_DESCRIPTION = "Return a walking itinerary built ONLY from the candidate place ids."

# Plain JSON Schema; each LLM adapter converts it to its own format if needed
ITINERARY_SCHEMA = {
    "type": "object",
    "properties": {
        "days": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "day": {"type": "integer"},
                    "title": {"type": "string"},
                    "stops": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string"},
                                "note": {"type": "string"},
                            },
                            "required": ["id", "note"],
                        },
                    },
                },
                "required": ["day", "title", "stops"],
            },
        }
    },
    "required": ["days"],
}

SYSTEM_PROMPT = """You are a local city guide planning walking days.
Rules:
- Use ONLY place ids from the candidate list. Never invent places.
- Each day: 5-8 stops, geographically clustered, ordered to minimise walking.
- Put a cafe mid-morning or afternoon and a restaurant around lunch and/or dinner.
- Match the traveller's interests; prefer famous places (high "pop"), skip weak candidates.
- Never repeat a place across days.
- "note": one or two practical sentences (what to see/order, tip). Write titles and notes in language: {lang}.
- Do not state opening hours or prices unless they are in the candidate tags."""


def system_prompt(req: PlanRequest) -> str:
    return SYSTEM_PROMPT.format(lang=req.lang)


def user_message(req: PlanRequest, places: list[Place]) -> str:
    interests = ", ".join(req.interests) or "general sightseeing"
    # Compact JSON lines: fewer tokens than pretty JSON
    # "pop" = Wikipedia editions with an article: a cheap fame signal for the LLM.
    # wikidata ids mean nothing to the model, so they are left out to save tokens.
    rows = [
        {"id": p.id, "name": p.name, "cat": p.category,
         "lat": round(p.lat, 5), "lon": round(p.lon, 5), "pop": p.popularity,
         # Skip ids and other-language names: they mean nothing to the model
         **{k: v for k, v in p.tags.items() if k != "wikidata" and not k.startswith("name:")}}
        for p in places
    ]
    candidates = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows)
    # Places the traveller added by hand: the model must keep them on their day
    required = "".join(f"\n- day {pin.day}: id {pin.place.id} ({pin.place.name})"
                       for pin in req.pinned)
    if required:
        required = ("\nRequired stops (the traveller chose them, always include them "
                    f"on that day):{required}\n")
    return (f"City: {req.city}\nDays: {req.days}\nInterests: {interests}\n{required}\n"
            f"Candidates (one JSON per line):\n{candidates}")


# --- Shared by all planners -------------------------------------------------

def assemble_days(raw_days: list[dict], places: list[Place]) -> list[Day]:
    """Validate planner output against real candidates and compute walking distances."""
    by_id = {p.id: p for p in places}
    used: set[str] = set()
    days: list[Day] = []
    for raw in raw_days:
        stops: list[Stop] = []
        prev: Place | None = None
        total_m = 0
        for s in raw.get("stops", []):
            place = by_id.get(s.get("id"))
            # Drop hallucinated or duplicated ids instead of failing the whole plan
            if place is None or place.id in used:
                continue
            used.add(place.id)
            meters, minutes = (0, 0)
            if prev is not None:
                meters, minutes = walk_estimate(prev.lat, prev.lon, place.lat, place.lon)
                total_m += meters
            stops.append(Stop(place=place, note=s.get("note", ""),
                              walk_from_prev_m=meters, walk_from_prev_min=minutes))
            prev = place
        if stops:
            days.append(Day(day=len(days) + 1, title=raw.get("title", ""),
                            stops=stops, total_walk_km=round(total_m / 1000, 1)))
    return days
