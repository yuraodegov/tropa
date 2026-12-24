"""Request/response schemas shared by the API and the Android client."""
from pydantic import BaseModel, Field, model_validator


class Place(BaseModel):
    id: str          # OSM id, e.g. "node/123" — the only key the LLM may use
    name: str
    category: str    # sight | museum | viewpoint | park | restaurant | cafe | shop
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    tags: dict[str, str] = Field(default_factory=dict)
    popularity: int = 0  # Wikipedia language editions with an article (Wikidata sitelinks)


class PinnedPlace(BaseModel):
    """A place the traveller added by hand: it must be on that day, whatever its rating."""
    day: int = Field(ge=1, le=5)
    place: Place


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
    # Rebuild of an existing plan: places added by hand (kept first) and stops removed
    pinned: list[PinnedPlace] = Field(default_factory=list, max_length=20)
    excluded: list[str] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def _fit_pins(self) -> "PlanRequest":
        # Fewer days than before (or a typo): a pin for day 4 of 2 goes to the last day.
        # One place pinned twice keeps its first day only.
        seen: set[str] = set()
        fitted: list[PinnedPlace] = []
        for pin in self.pinned:
            if pin.place.id in seen:
                continue
            seen.add(pin.place.id)
            fitted.append(pin if pin.day <= self.days else pin.model_copy(update={"day": self.days}))
        self.pinned = fitted
        return self


class Step(BaseModel):
    """One turn of the walk from the previous stop: shown as "In 80 m turn left onto ..."."""
    type: str                     # OSRM maneuver: depart, turn, continue, end of road, arrive...
    modifier: str = ""            # left, right, slight left, straight, uturn...
    name: str = ""                # street to take
    lon: float
    lat: float


class Stop(BaseModel):
    place: Place
    note: str                     # LLM tip: why go, what to see/order
    walk_from_prev_m: int = 0     # computed by code, not by the LLM
    walk_from_prev_min: int = 0
    # Walking path from the previous stop along the streets, [[lon, lat], ...], and its turns.
    # Saved with the plan, so the app can guide the walk without internet. Empty = unknown
    # (first stop, or the routing service was down): the app draws a straight line.
    path: list[list[float]] = Field(default_factory=list)
    steps: list[Step] = Field(default_factory=list)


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
    # What the plan was built from (hours before transfers): the app rebuilds from it
    request: PlanRequest | None = None


class SearchHit(BaseModel):
    """One answer of /search-place: a place to add plus a line that tells it apart."""
    place: Place
    subtitle: str = ""      # street / district for map search results
    source: str             # "city" = one of the city's known places, "map" = map search
