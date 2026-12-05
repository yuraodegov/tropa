"""Request/response schemas shared by the API and the Android client."""
from pydantic import BaseModel, Field


class PlanRequest(BaseModel):
    city: str = Field(min_length=2, max_length=80, examples=["Rome"])
    days: int = Field(ge=1, le=5, examples=[2])
    interests: list[str] = Field(default_factory=list, max_length=8,
                                 examples=[["history", "food"]])
    lang: str = Field(default="ru", pattern="^(ru|en|he)$")
    # Time for the city per day, transfers included (e.g. a cruise stop: 9 hours)
    hours: float = Field(default=8, ge=2, le=14, examples=[8])
    # Optional place you come from and go back to: a cruise port, a hotel outside town
    start: str | None = Field(default=None, max_length=120, examples=["Civitavecchia"])
    return_to_start: bool = True


class Place(BaseModel):
    id: str          # OSM id, e.g. "node/123" — the only key the LLM may use
    name: str
    category: str    # sight | museum | viewpoint | park | restaurant | cafe
    lat: float
    lon: float
    tags: dict[str, str] = Field(default_factory=dict)
    popularity: int = 0  # Wikipedia language editions with an article (Wikidata sitelinks)


class Stop(BaseModel):
    place: Place
    note: str                     # LLM tip: why go, what to see/order
    walk_from_prev_m: int = 0     # computed by code, not by the LLM
    walk_from_prev_min: int = 0


class Day(BaseModel):
    day: int
    title: str
    stops: list[Stop]
    total_walk_km: float = 0.0


class Transfer(BaseModel):
    """Trip from the start point (e.g. a cruise port) to the city and back."""
    from_name: str
    from_lat: float
    from_lon: float
    distance_km: float
    drive_min: int        # by car, from OSRM (or a rough estimate if it was down)
    one_way_min: int      # what the plan reserves: drive + margin for transit/waiting
    round_trip: bool
    walk_hours: float     # what is left for the city itself
    source: str           # "osrm" | "estimate"


class PlanResponse(BaseModel):
    city: str
    center_lat: float
    center_lon: float
    days: list[Day]
    candidates_count: int
    # Soft problems the app should mention, e.g. "food_unavailable"
    warnings: list[str] = Field(default_factory=list)
    transfer: Transfer | None = None
