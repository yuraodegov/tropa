"""Rule-based planner: no LLM, no key, no cost.

Steps:
1. Score sights: fame (Wikidata popularity) boosted by the traveller's interests.
2. Each day is anchored on the best unused sight that is far enough from the
   other days' anchors; the day takes only sights within a walking radius of it.
3. Order each day by nearest neighbour, then slot in a cafe and restaurants
   close to where the walker will be at that moment.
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


def score(place: Place, interests: list[str]) -> float:
    boosted: set[str] = set()
    for word in interests:
        boosted |= INTEREST_CATEGORIES.get(word.strip().lower(), set())
    # log keeps a 150-language landmark ahead, but not infinitely ahead:
    # a matching museum with 20 languages can beat a famous church with 60
    s = 1.0 + math.log2(1 + place.popularity)
    if "wikipedia" in place.tags:
        s += 0.5
    if place.category in boosted:
        s *= INTEREST_BOOST
    return s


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


def _pick_food(here: Place, nxt: Place | None, food: list[Place], used: set[str],
               kind: str) -> Place | None:
    """Food place with the smallest detour on the way from `here` to `nxt`.

    Detour = here->food->next minus here->next. Picking simply the closest place
    to `here` made the route zigzag back and forth.
    """
    options = [f for f in food if f.id not in used and f.category == kind]
    if not options:  # e.g. no cafes mapped: any food place will do
        options = [f for f in food if f.id not in used]
    if not options:
        return None

    def detour(f: Place) -> float:
        if nxt is None:  # end of day: just close to the last sight
            return _dist(here, f)
        return _dist(here, f) + _dist(f, nxt) - _dist(here, nxt)

    best = min(options, key=detour)
    return best if detour(best) <= MAX_FOOD_DETOUR_M else None


def build_raw_days(req: PlanRequest, places: list[Place]) -> list[dict]:
    text = NOTES.get(req.lang, NOTES["en"])
    sights = [p for p in places if p.category not in FOOD]
    food = [p for p in places if p.category in FOOD]

    # Stable sort: equal scores keep input order, so results are reproducible
    ranked = sorted(sights, key=lambda p: -score(p, req.interests))
    groups = pick_days(ranked, req.days)

    used: set[str] = set()
    raw_days: list[dict] = []
    for n, group in enumerate(g for g in groups if g):
        # Title names the day's most important sight, not the first stop
        title_place = group[0]
        route = nearest_neighbour_order(group)
        stops: list[dict] = []
        for idx, sight in enumerate(route):
            stops.append({"id": sight.id, "note": text.get(sight.category, "")})
            # Coffee after the 2nd sight, lunch after the 4th, dinner at the end
            slot = {1: ("cafe", "cafe"), 3: ("restaurant", "lunch")}.get(idx)
            if idx == len(route) - 1:
                slot = ("restaurant", "dinner")
            if slot:
                nxt = route[idx + 1] if idx + 1 < len(route) else None
                place = _pick_food(sight, nxt, food, used, slot[0])
                if place:
                    used.add(place.id)
                    note = text[slot[1]]
                    if "cuisine" in place.tags:
                        cuisine = cuisine_text(place.tags["cuisine"], req.lang)
                        note += " " + text["cuisine"].format(c=cuisine)
                    stops.append({"id": place.id, "note": note})
        raw_days.append({"day": n + 1,
                         "title": text["title"].format(n=n + 1, a=title_place.name),
                         "stops": stops})
    return raw_days


class RulePlanner:
    name = "rule"

    async def plan(self, req: PlanRequest, places: list[Place]) -> list[Day]:
        return assemble_days(build_raw_days(req, places), places)
