"""Rule-based planner: no LLM, no key, no cost.

Steps:
1. Score sights: fame (Wikidata popularity) boosted by the traveller's interests.
2. Each day is anchored on the best unused sight that is far enough from the
   other days' anchors; the day takes only sights within a walking radius of it.
3. Order each day by nearest neighbour, then slot meals into the walk:
   breakfast -> sights -> lunch -> sights -> coffee -> sight -> dinner,
   each meal picked with the smallest detour from where the walker is.

Only "food" selected (no sight interests) = a food walk instead: breakfast,
lunch, dessert and dinner in a dense food area, at most one sight in between.
"""
import math

from ..geo import haversine_m
from ..models import Day, Place, PlanRequest
from .base import assemble_days

SIGHTS_PER_DAY = 5
# A day stays inside this circle around its anchor: ~15 min walk edge to center
DAY_RADIUS_M = 1200
# Used only if the anchor has too few neighbours (sparse city)
DAY_RADIUS_WIDE_M = 2000
MIN_SIGHTS_PER_DAY = 3
# Anchors of different days must be this far apart, so days cover different areas
ANCHOR_MIN_SEP_M = 1500
# Max extra distance (straight line) a coffee or a meal may add to the route;
# ~800 m is about 10 extra minutes on foot
MAX_FOOD_DETOUR_M = 800

FOOD = ("restaurant", "cafe")
INTEREST_BOOST = 2.0
FOOD_WORDS = {"food", "еда"}

# Food walk: a short stroll between stops (~8 min) beats "next door" and "far away"
FOOD_WALK_STEP_M = 600
# Radius that counts as "this food place has many neighbours" (food street, market)
FOOD_DENSITY_RADIUS_M = 500

# Interest words (en + ru) -> categories they boost
INTEREST_CATEGORIES: dict[str, set[str]] = {
    "history": {"sight", "museum"}, "история": {"sight", "museum"},
    "art": {"museum"}, "искусство": {"museum"},
    "museums": {"museum"}, "музеи": {"museum"},
    "nature": {"park", "viewpoint"}, "природа": {"park", "viewpoint"},
    "parks": {"park"}, "парки": {"park"},
    "views": {"viewpoint"}, "виды": {"viewpoint"},
}

# Empty note = nothing useful to add: the app already shows the category
NOTES = {
    "ru": {
        "sight": "",
        "museum": "Заложи на него 1–2 часа.",
        "viewpoint": "Хороший вид на город.",
        "park": "Можно передохнуть в тени.",
        "cafe": "Перерыв на кофе.",
        "breakfast": "Завтрак.",
        "dessert": "Десерт или кофе.",
        "food_title": "День {n}: гастрономическая прогулка",
        "lunch": "Обед.",
        "dinner": "Ужин в конце дня.",
        "title": "День {n}: {a} и окрестности",
        "cuisine": "Кухня: {c}.",
    },
    "en": {
        "sight": "",
        "museum": "Plan 1-2 hours.",
        "viewpoint": "Good view over the city.",
        "park": "A shady place to rest.",
        "cafe": "Coffee break.",
        "breakfast": "Breakfast.",
        "dessert": "Dessert or coffee.",
        "food_title": "Day {n}: food walk",
        "lunch": "Lunch.",
        "dinner": "Dinner to end the day.",
        "title": "Day {n}: {a} and around",
        "cuisine": "Cuisine: {c}.",
    },
    "he": {
        "sight": "",
        "museum": "כדאי להקדיש שעה–שעתיים.",
        "viewpoint": "תצפית יפה על העיר.",
        "park": "מקום לנוח בצל.",
        "cafe": "הפסקת קפה.",
        "breakfast": "ארוחת בוקר.",
        "dessert": "קינוח או קפה.",
        "food_title": "יום {n}: סיור אוכל",
        "lunch": "ארוחת צהריים.",
        "dinner": "ארוחת ערב בסוף היום.",
        "title": "יום {n}: {a} והסביבה",
        "cuisine": "מטבח: {c}.",
    },
}

# Most common OSM cuisine values; unknown ones are shown as is
CUISINE_RU = {
    "middle_eastern": "ближневосточная", "israeli": "израильская", "falafel": "фалафель",
    "italian": "итальянская", "pizza": "пицца", "coffee_shop": "кофейня",
    "regional": "местная", "roman": "римская", "breakfast": "завтраки",
    "seafood": "морепродукты", "japanese": "японская", "chinese": "китайская",
    "indian": "индийская", "french": "французская", "spanish": "испанская",
    "greek": "греческая", "mediterranean": "средиземноморская",
    "vegetarian": "вегетарианская", "vegan": "веганская", "burger": "бургеры",
    "ice_cream": "мороженое", "sandwich": "сэндвичи", "cake": "выпечка",
    "international": "международная", "sushi": "суши", "kebab": "кебаб",
}


CUISINE_HE = {
    "italian": "איטלקי", "pizza": "פיצה", "coffee_shop": "בית קפה",
    "regional": "מקומי", "breakfast": "ארוחות בוקר", "seafood": "פירות ים",
    "japanese": "יפני", "chinese": "סיני", "indian": "הודי", "french": "צרפתי",
    "greek": "יווני", "mediterranean": "ים תיכוני", "vegetarian": "צמחוני",
    "vegan": "טבעוני", "burger": "המבורגר", "ice_cream": "גלידה", "sushi": "סושי",
    "middle_eastern": "מזרח תיכוני", "israeli": "ישראלי", "falafel": "פלאפל",
}
CUISINE_BY_LANG = {"ru": CUISINE_RU, "he": CUISINE_HE}


def cuisine_text(raw: str, lang: str) -> str:
    """'coffee_shop, italian' -> 'кофейня, итальянская'; unknown values just readable."""
    table = CUISINE_BY_LANG.get(lang, {})
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    return ", ".join(table.get(p, p.replace("_", " ")) for p in parts)


def _dist(a: Place, b: Place) -> float:
    return haversine_m(a.lat, a.lon, b.lat, b.lon)


def sight_categories(interests: list[str]) -> set[str]:
    """Sight categories the traveller asked for (empty = no sight preference)."""
    cats: set[str] = set()
    for word in interests:
        cats |= INTEREST_CATEGORIES.get(word.strip().lower(), set())
    return cats


def is_food_walk(interests: list[str]) -> bool:
    """Food is the only interest: plan a day around eating, not around sights."""
    words = {w.strip().lower() for w in interests}
    return bool(words & FOOD_WORDS) and not sight_categories(interests)


def score(place: Place, interests: list[str]) -> float:
    boosted = sight_categories(interests)
    # log keeps a 150-language landmark ahead, but not infinitely ahead:
    # a matching museum with 20 languages can beat a famous church with 60
    s = 1.0 + math.log2(1 + place.popularity)
    if "wikipedia" in place.tags:
        s += 0.5
    if place.category in boosted:
        s *= INTEREST_BOOST
    return s


def filter_by_interest(sights: list[Place], interests: list[str], days: int) -> list[Place]:
    """Keep only the asked-for kinds of sights, if there are enough of them.

    Interests used to only boost the score, so "nature" still got churches.
    Falls back to everything when the city has too few matches to fill the days.
    """
    cats = sight_categories(interests)
    if not cats:
        return sights
    matching = [p for p in sights if p.category in cats]
    return matching if len(matching) >= days * MIN_SIGHTS_PER_DAY else sights


def pick_days(ranked: list[Place], days: int) -> list[list[Place]]:
    """Choose an anchor per day and the best sights within walking radius of it."""
    used: set[str] = set()
    anchors: list[Place] = []
    groups: list[list[Place]] = []
    for _ in range(days):
        free = [p for p in ranked if p.id not in used]
        if not free:
            break
        # Best free sight far enough from previous anchors; else just the best free
        anchor = next((p for p in free
                       if all(_dist(p, a) >= ANCHOR_MIN_SEP_M for a in anchors)), free[0])
        group: list[Place] = []
        for radius in (DAY_RADIUS_M, DAY_RADIUS_WIDE_M):
            # `free` is already ranked, so the first matches are the best ones
            group = [p for p in free if _dist(p, anchor) <= radius][:SIGHTS_PER_DAY]
            if len(group) >= MIN_SIGHTS_PER_DAY:
                break
        anchors.append(anchor)
        used.update(p.id for p in group)
        groups.append(group)
    return groups


def nearest_neighbour_order(group: list[Place]) -> list[Place]:
    """Start at the edge of the group and always walk to the closest unvisited place."""
    if len(group) <= 2:
        return list(group)
    clat = sum(p.lat for p in group) / len(group)
    clon = sum(p.lon for p in group) / len(group)
    current = max(group, key=lambda p: haversine_m(p.lat, p.lon, clat, clon))
    route = [current]
    left = [p for p in group if p is not current]
    while left:
        current = min(left, key=lambda p: _dist(current, p))
        route.append(current)
        left.remove(current)
    return route


# --- Meals ----------------------------------------------------------------

def _cuisines(place: Place) -> set[str]:
    return {c.strip() for c in place.tags.get("cuisine", "").split(",") if c.strip()}


def fits_meal(place: Place, meal: str) -> bool:
    """Is this food place a natural choice for the meal?"""
    cuisines = _cuisines(place)
    if meal == "breakfast":
        return place.category == "cafe" or bool(cuisines & {"breakfast", "coffee_shop", "bakery", "cake"})
    if meal in ("dessert", "cafe"):
        return place.category == "cafe" or bool(cuisines & {"ice_cream", "cake", "dessert", "coffee_shop"})
    return place.category == "restaurant"  # lunch, dinner


def _pick_food(here: Place | None, nxt: Place | None, food: list[Place], used: set[str],
               meal: str) -> Place | None:
    """Food place with the smallest detour on the way from `here` to `nxt`.

    Detour = here->food->next minus here->next. Picking simply the closest place
    to `here` made the route zigzag back and forth. `here` is None for breakfast
    (before the first sight), `nxt` is None for dinner (after the last one).
    """
    free = [f for f in food if f.id not in used]
    options = [f for f in free if fits_meal(f, meal)] or free  # any food beats no meal
    if not options:
        return None

    def detour(f: Place) -> float:
        if here is None:
            return _dist(f, nxt)
        if nxt is None:
            return _dist(here, f)
        return _dist(here, f) + _dist(f, nxt) - _dist(here, nxt)

    best = min(options, key=detour)
    return best if detour(best) <= MAX_FOOD_DETOUR_M else None


def meal_slots(n_sights: int) -> dict[int, list[str]]:
    """Which meals go after which sight. Key -1 = before the first sight.

    5 sights: breakfast, S1, S2, lunch, S3, S4, coffee, S5, dinner.
    """
    slots: dict[int, list[str]] = {-1: ["breakfast"]}
    last = n_sights - 1
    lunch_after = max(0, n_sights // 2 - 1)
    slots.setdefault(lunch_after, []).append("lunch")
    coffee_after = n_sights - 2
    if coffee_after > lunch_after:
        slots.setdefault(coffee_after, []).append("cafe")
    slots.setdefault(last, []).append("dinner")
    return slots


def _food_note(place: Place, meal: str, text: dict, lang: str) -> str:
    note = text[meal]
    if "cuisine" in place.tags:
        note += " " + text["cuisine"].format(c=cuisine_text(place.tags["cuisine"], lang))
    return note


def sights_day(route: list[Place], food: list[Place], used: set[str],
               text: dict, lang: str) -> list[dict]:
    """Sights in walking order with meals slotted where the walker will be."""
    slots = meal_slots(len(route))
    stops: list[dict] = []
    for idx in range(-1, len(route)):
        if idx >= 0:
            sight = route[idx]
            stops.append({"id": sight.id, "note": text.get(sight.category, "")})
        here = route[idx] if idx >= 0 else None
        nxt = route[idx + 1] if idx + 1 < len(route) else None
        for meal in slots.get(idx, []):
            place = _pick_food(here, nxt, food, used, meal)
            if place:
                used.add(place.id)
                stops.append({"id": place.id, "note": _food_note(place, meal, text, lang)})
    return stops


# --- Food walk (only "food" selected) ---------------------------------------

def _food_anchor(food: list[Place], used: set[str], anchors: list[Place]) -> Place | None:
    """Food place with the most food neighbours (a food street), away from other days."""
    free = [f for f in food if f.id not in used]
    if not free:
        return None

    def density(f: Place) -> int:
        return sum(1 for g in free if _dist(f, g) <= FOOD_DENSITY_RADIUS_M)

    ranked = sorted(free, key=density, reverse=True)
    return next((f for f in ranked if all(_dist(f, a) >= ANCHOR_MIN_SEP_M for a in anchors)),
                ranked[0])


def _next_food(cur: Place, area: list[Place], used: set[str], meal: str) -> Place | None:
    """Next meal about one short walk away from the current stop."""
    free = [f for f in area if f.id not in used]
    options = [f for f in free if fits_meal(f, meal)] or free
    if not options:
        return None
    return min(options, key=lambda f: abs(_dist(cur, f) - FOOD_WALK_STEP_M))


def food_walk_days(req: PlanRequest, food: list[Place], sights: list[Place],
                   text: dict) -> list[dict]:
    """Breakfast -> (one sight) -> lunch -> dessert -> dinner, in a dense food area."""
    used: set[str] = set()
    anchors: list[Place] = []
    raw_days: list[dict] = []
    ranked_sights = sorted(sights, key=lambda p: -score(p, []))
    for n in range(req.days):
        anchor = _food_anchor(food, used, anchors)
        if anchor is None:
            break
        anchors.append(anchor)
        area = [f for f in food if _dist(f, anchor) <= DAY_RADIUS_M]

        # Breakfast: the breakfast-friendly place closest to the food street
        breakfast_options = [f for f in area if f.id not in used and fits_meal(f, "breakfast")]
        cur = min(breakfast_options, key=lambda f: _dist(f, anchor)) if breakfast_options else anchor
        used.add(cur.id)
        meal0 = "breakfast" if fits_meal(cur, "breakfast") else "lunch"
        stops = [{"id": cur.id, "note": _food_note(cur, meal0, text, req.lang)}]

        # One famous sight close by gives the walk a point between meals
        sight = next((s for s in ranked_sights
                      if s.id not in used and _dist(s, cur) <= MAX_FOOD_DETOUR_M), None)
        if sight:
            used.add(sight.id)
            stops.append({"id": sight.id, "note": text.get(sight.category, "")})
            cur = sight

        for meal in ("lunch", "dessert", "dinner"):
            place = _next_food(cur, area, used, meal)
            if place is None:
                break
            used.add(place.id)
            stops.append({"id": place.id, "note": _food_note(place, meal, text, req.lang)})
            cur = place
        raw_days.append({"day": n + 1, "title": text["food_title"].format(n=n + 1),
                         "stops": stops})
    return raw_days


def build_raw_days(req: PlanRequest, places: list[Place]) -> list[dict]:
    text = NOTES.get(req.lang, NOTES["en"])
    sights = [p for p in places if p.category not in FOOD]
    food = [p for p in places if p.category in FOOD]

    if is_food_walk(req.interests):
        return food_walk_days(req, food, sights, text)

    sights = filter_by_interest(sights, req.interests, req.days)
    # Stable sort: equal scores keep input order, so results are reproducible
    ranked = sorted(sights, key=lambda p: -score(p, req.interests))
    groups = pick_days(ranked, req.days)

    used: set[str] = set()
    raw_days: list[dict] = []
    for n, group in enumerate(g for g in groups if g):
        # Title names the day's most important sight, not the first stop
        title_place = group[0]
        route = nearest_neighbour_order(group)
        raw_days.append({"day": n + 1,
                         "title": text["title"].format(n=n + 1, a=title_place.name),
                         "stops": sights_day(route, food, used, text, req.lang)})
    return raw_days


class RulePlanner:
    name = "rule"

    async def plan(self, req: PlanRequest, places: list[Place]) -> list[Day]:
        return assemble_days(build_raw_days(req, places), places)
