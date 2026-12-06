"""Offline planner tests: no network, no API keys."""
import asyncio

import httpx
import pytest

from app.models import Place, PlanRequest
from app.planners import PlannerError, make_planner
from app.planners.gemini import GeminiPlanner, to_gemini_schema
from app.planners.rule import (RulePlanner, day_minutes, meals_for_hours, plan_sight_days,
                               route_m, score)


def _sight(i: int, lat: float, lon: float, cat: str = "sight") -> Place:
    return Place(id=f"node/{i}", name=f"S{i}", category=cat, lat=lat, lon=lon)


def _rome_like() -> list[Place]:
    # Two districts ~2 km apart, 5 sights each, plus food in both
    west = [_sight(i, 41.900 + i * 0.001, 12.470, "museum" if i % 2 else "sight")
            for i in range(5)]
    east = [_sight(10 + i, 41.890 + i * 0.001, 12.495) for i in range(5)]
    food = [
        Place(id="node/100", name="Cafe W", category="cafe", lat=41.902, lon=12.471),
        Place(id="node/101", name="Trat W", category="restaurant", lat=41.903, lon=12.470,
              tags={"cuisine": "italian"}),
        Place(id="node/102", name="Trat W2", category="restaurant", lat=41.904, lon=12.471),
        Place(id="node/103", name="Cafe E", category="cafe", lat=41.892, lon=12.496),
        Place(id="node/104", name="Trat E", category="restaurant", lat=41.893, lon=12.495),
        Place(id="node/105", name="Trat E2", category="restaurant", lat=41.894, lon=12.496),
    ]
    return west + east + food


# Real Rome coordinates; popularity roughly like Wikidata sitelinks
ROME = [
    ("Colosseum", 41.8902, 12.4922, 150, "sight"),
    ("Roman Forum", 41.8925, 12.4853, 90, "sight"),
    ("Palatine Hill", 41.8894, 12.4875, 80, "sight"),
    ("Arch of Constantine", 41.8898, 12.4906, 60, "sight"),
    ("Capitoline Museums", 41.8933, 12.4828, 70, "museum"),
    ("Circus Maximus", 41.8861, 12.4851, 50, "sight"),
    ("Pantheon", 41.8986, 12.4769, 140, "sight"),
    ("Trevi Fountain", 41.9009, 12.4833, 100, "sight"),
    ("Piazza Navona", 41.8992, 12.4731, 90, "sight"),
    ("Spanish Steps", 41.9060, 12.4828, 80, "sight"),
    ("Campo de' Fiori", 41.8956, 12.4722, 40, "sight"),
    ("Museo dei Bersaglieri", 41.9096, 12.5013, 4, "museum"),  # far, obscure
]


def _rome_real() -> list[Place]:
    return [Place(id=f"node/{i}", name=n, category=c, lat=la, lon=lo, popularity=pop,
                  tags={"wikipedia": "x"})
            for i, (n, la, lo, pop, c) in enumerate(ROME)]


def _ranked(places):
    return sorted(places, key=lambda p: -score(p, []))


def test_days_start_from_the_most_famous_and_split_by_area():
    days = plan_sight_days(_ranked(_rome_real()), 2, 8)
    names = [{p.name for p in d} for d in days]
    assert "Colosseum" in names[0] and "Roman Forum" in names[0]
    assert "Pantheon" in names[1] and "Trevi Fountain" in names[1]
    assert not names[0] & names[1]


def test_rating_order_wins_over_proximity():
    """Short day: the famous sights are taken, the obscure one is skipped."""
    places = _rome_real()
    day = plan_sight_days(_ranked(places), 1, 4)[0]
    names = {p.name for p in day}
    assert {"Colosseum", "Pantheon"} <= names
    assert "Museo dei Bersaglieri" not in names
    assert day_minutes(day, meals_for_hours(4)) <= 4 * 60


def test_more_hours_more_sights():
    ranked = _ranked(_rome_real())
    short = plan_sight_days(ranked, 1, 3)[0]
    long = plan_sight_days(ranked, 1, 10)[0]
    assert len(long) > len(short)


def test_route_has_no_crossings():
    """Four corners of a square: the walk goes around, not across."""
    corners = [_sight(i, 41.90 + la, 12.48 + lo) for i, (la, lo) in
               enumerate([(0, 0), (0.005, 0.005), (0, 0.005), (0.005, 0)])]
    from app.planners.rule import best_route
    route = best_route(corners)
    around = 2 * haversine(corners[0], corners[2]) + haversine(corners[0], corners[3])
    assert route_m(route) <= around + 1   # three sides, no diagonals


def haversine(a, b):
    from app.geo import haversine_m
    return haversine_m(a.lat, a.lon, b.lat, b.lon)


def test_meals_follow_hours():
    assert meals_for_hours(9) == ["breakfast", "lunch", "cafe", "dinner"]
    assert meals_for_hours(5) == ["lunch", "cafe"]
    assert meals_for_hours(2.5) == ["cafe"]


def test_five_hour_walk_has_no_breakfast_or_dinner():
    req = PlanRequest(city="Rome", days=1, interests=["history", "food"], lang="en", hours=5)
    day = asyncio.run(RulePlanner().plan(req, _rome_with_food()))[0]
    notes = " ".join(s.note for s in day.stops)
    assert "Lunch" in notes and "Breakfast" not in notes and "Dinner" not in notes


def test_rule_planner_rome_days_are_walkable():
    req = PlanRequest(city="Rome", days=2, interests=["history"], lang="ru")
    days = asyncio.run(RulePlanner().plan(req, _rome_real()))
    assert len(days) == 2
    assert days[0].title == "День 1: Colosseum и окрестности"
    for d in days:
        assert d.total_walk_km < 6.0  # was 13.3 km before areas per day


def test_interest_boost_changes_ranking():
    museum = Place(id="a", name="M", category="museum", lat=0, lon=0, popularity=20)
    church = Place(id="b", name="C", category="sight", lat=0, lon=0, popularity=60)
    assert score(church, []) > score(museum, [])
    assert score(museum, ["art"]) > score(church, ["art"])


def test_rule_planner_builds_days_with_food():
    req = PlanRequest(city="Rome", days=2, interests=["history", "food"], lang="ru")
    days = asyncio.run(RulePlanner().plan(req, _rome_like()))
    assert len(days) == 2
    all_ids = [s.place.id for d in days for s in d.stops]
    assert len(all_ids) == len(set(all_ids))  # no place repeated across days
    for d in days:
        cats = [s.place.category for s in d.stops]
        assert "cafe" in cats and "restaurant" in cats
        assert d.title.startswith(f"День {d.day}")
        assert d.total_walk_km > 0


def test_make_planner_defaults_to_rule(monkeypatch):
    monkeypatch.delenv("PLANNER", raising=False)
    assert make_planner().name == "rule"


def test_make_planner_missing_key(monkeypatch):
    monkeypatch.setenv("PLANNER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(PlannerError, match="GEMINI_API_KEY"):
        make_planner()


def test_gemini_schema_types_upper():
    s = to_gemini_schema({"type": "object", "properties": {"a": {"type": "array",
                          "items": {"type": "string"}}}})
    assert s["type"] == "OBJECT"
    assert s["properties"]["a"]["items"]["type"] == "STRING"


def test_gemini_planner_parses_function_call():
    places = _rome_like()
    answer = {"candidates": [{"content": {"parts": [{"functionCall": {
        "name": "build_itinerary",
        "args": {"days": [{"day": 1, "title": "D1", "stops": [
            {"id": "node/0", "note": "a"}, {"id": "node/999", "note": "invented"},
            {"id": "node/100", "note": "coffee"}]}]}}}]}}]}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "test-key"
        assert "key=" not in str(request.url)  # key never in the URL
        return httpx.Response(200, json=answer)

    planner = GeminiPlanner("test-key", "gemini-test", transport=httpx.MockTransport(handler))
    req = PlanRequest(city="Rome", days=1)
    days = asyncio.run(planner.plan(req, places))
    assert [s.place.id for s in days[0].stops] == ["node/0", "node/100"]


def test_gemini_planner_quota_error_is_readable():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "Resource exhausted"}})

    planner = GeminiPlanner("k", "m", transport=httpx.MockTransport(handler))
    with pytest.raises(PlannerError, match="HTTP 429.*quota"):
        asyncio.run(planner.plan(PlanRequest(city="Rome", days=1), _rome_like()))


def test_food_picked_on_the_way_not_behind():
    from app.planners.rule import _pick_food
    here = Place(id="a", name="A", category="sight", lat=41.890, lon=12.490)
    nxt = Place(id="b", name="B", category="sight", lat=41.899, lon=12.490)   # ~1 km north
    behind = Place(id="f1", name="Behind", category="cafe", lat=41.888, lon=12.490)  # closest to A
    on_way = Place(id="f2", name="OnWay", category="cafe", lat=41.8945, lon=12.4905)
    assert _pick_food(here, nxt, [behind, on_way], set(), "cafe").name == "OnWay"
    # End of day: no next stop, the closest one wins
    assert _pick_food(here, None, [behind, on_way], set(), "cafe").name == "Behind"


def test_cuisine_text_translated_and_readable():
    from app.planners.rule import cuisine_text
    assert cuisine_text("coffee_shop, italian", "ru") == "кофейня, итальянская"
    assert cuisine_text("bubble_tea", "ru") == "bubble tea"  # unknown: just readable
    assert cuisine_text("coffee_shop", "en") == "coffee shop"


def test_hebrew_titles_and_cuisine():
    from app.planners.rule import cuisine_text
    req = PlanRequest(city="Rome", days=1, interests=[], lang="he")
    days = asyncio.run(RulePlanner().plan(req, _rome_real()))
    assert days[0].title.startswith("יום 1:")
    assert cuisine_text("coffee_shop, pizza", "he") == "בית קפה, פיצה"


# --- Meals, interest filter, food walk -------------------------------------

def _food(i, lat, lon, cat, cuisine):
    return Place(id=f"f/{i}", name=f"F{i}", category=cat, lat=lat, lon=lon,
                 tags={"cuisine": cuisine})


def _rome_with_food():
    food = [
        _food(1, 41.8930, 12.4835, "cafe", "coffee_shop"),       # near Capitoline (start)
        _food(2, 41.8915, 12.4870, "restaurant", "italian"),     # Forum/Palatine
        _food(3, 41.8899, 12.4915, "cafe", "ice_cream"),         # Arch
        _food(4, 41.8905, 12.4930, "restaurant", "roman"),       # Colosseum
        _food(5, 41.8985, 12.4760, "cafe", "breakfast"),         # Pantheon
        _food(6, 41.8995, 12.4740, "restaurant", "pizza"),
        _food(7, 41.9005, 12.4825, "cafe", "ice_cream"),
        _food(8, 41.8960, 12.4725, "restaurant", "regional"),
    ]
    return _rome_real() + food


def test_meal_slots_shape():
    from app.planners.rule import meal_slots
    assert meal_slots(5) == {-1: ["breakfast"], 1: ["lunch"], 3: ["cafe"], 4: ["dinner"]}
    assert meal_slots(1) == {-1: ["breakfast"], 0: ["lunch", "dinner"]}
    assert meal_slots(4, ["lunch", "cafe"]) == {1: ["lunch"], 2: ["cafe"]}
    assert meal_slots(3, ["cafe"]) == {1: ["cafe"]}


def test_day_has_breakfast_lunch_dinner_in_order():
    req = PlanRequest(city="Rome", days=1, interests=["history", "food"], lang="en")
    day = asyncio.run(RulePlanner().plan(req, _rome_with_food()))[0]
    notes = [s.note for s in day.stops]
    assert notes[0].startswith("Breakfast")
    meals = [m for n in notes for m in ("Breakfast", "Lunch", "Dinner") if n.startswith(m)]
    assert meals == ["Breakfast", "Lunch", "Dinner"]
    assert day.stops[-1].place.category == "restaurant"


def test_food_only_gives_a_food_walk():
    req = PlanRequest(city="Rome", days=1, interests=["food"], lang="ru")
    day = asyncio.run(RulePlanner().plan(req, _rome_with_food()))[0]
    cats = [s.place.category for s in day.stops]
    food_stops = sum(c in ("cafe", "restaurant") for c in cats)
    assert food_stops >= 4                     # breakfast, lunch, dessert, dinner
    assert len(cats) - food_stops <= 1         # at most one sight in between
    assert day.title == "День 1: гастрономическая прогулка"
    assert day.stops[0].note.startswith("Завтрак")


def test_interest_filter_keeps_only_asked_kinds_when_enough():
    from app.planners.rule import filter_by_interest
    parks = [Place(id=f"p/{i}", name=f"P{i}", category="park", lat=0, lon=0) for i in range(3)]
    churches = [Place(id=f"c/{i}", name=f"C{i}", category="sight", lat=0, lon=0) for i in range(5)]
    assert {p.category for p in filter_by_interest(parks + churches, ["nature"], 1)} == {"park"}
    # 2 days need >= 6 matches: only 3 parks -> keep everything rather than an empty day
    assert len(filter_by_interest(parks + churches, ["nature"], 2)) == 8


def test_food_cap_keeps_every_district():
    """80 'best' restaurants all sat in the center; districts got no meals (Barcelona)."""
    from app.models import Place
    from app.places import spread_food
    center = [Place(id=f"c{i}", name=f"C{i}", category="restaurant", lat=41.39 + i * 1e-5,
                    lon=2.17, tags={"cuisine": "x", "website": "y", "opening_hours": "z"})
              for i in range(100)]
    far = [Place(id="far", name="Far", category="restaurant", lat=41.41, lon=2.19, tags={})]
    kept = spread_food(center + far, 20)
    assert len(kept) == 20 and "far" in {p.id for p in kept}


def test_meal_is_found_a_bit_off_the_way():
    from app.models import Place
    from app.planners.rule import _pick_food
    a = _sight(1, 41.400, 2.170)
    b = _sight(2, 41.401, 2.170)
    rest = Place(id="r", name="R", category="restaurant", lat=41.405, lon=2.170)  # ~500 m off
    assert _pick_food(a, b, [rest], set(), "lunch") is rest


def test_no_food_when_only_views_are_chosen():
    """Bug from the phone: "Views" only, and the day still had breakfast and dinner."""
    req = PlanRequest(city="Rome", days=1, interests=["views"], lang="en")
    day = asyncio.run(RulePlanner().plan(req, _rome_with_food()))[0]
    assert all(s.place.category not in ("restaurant", "cafe") for s in day.stops)


def test_food_on_the_way_when_nothing_is_chosen():
    req = PlanRequest(city="Rome", days=1, interests=[], lang="en")
    day = asyncio.run(RulePlanner().plan(req, _rome_with_food()))[0]
    assert any(s.place.category in ("restaurant", "cafe") for s in day.stops)
