"""Rule-based planner: no LLM, no key, no cost.

Steps:
1. Score sights: fame (Wikidata popularity) boosted by the traveller's interests.
2. Split the city into one area per day around the most famous sights that are
   far enough apart (each sight goes to the area of its closest "seed").
3. Fill each day in rating order: the most famous sight first, then the next one,
   as long as the day still fits the time budget (walking + visits + meals).
   A far-away famous place is taken if there is time for it, an obscure place
   next door only if there is time left after the famous ones.
4. Order the chosen sights for the shortest walk (nearest neighbour + 2-opt),
   then slot meals into the walk where the walker will be.

Only "food" selected (no sight interests) = a food walk instead: breakfast,
lunch, dessert and dinner in a dense food area, at most one sight in between.

"Shopping" with other interests = 1-2 shopping stops a day on the way (a mall,
a market, a shopping street, souvenirs), slotted like meals: the smallest detour.
"Shopping" alone (food allowed) = a shopping walk around the best shopping area.

Places the traveller added by hand ("pinned") go into their day before anything
else and stay there even when the day runs over its hours; the rest of the day is
filled around them in rating order, within the time that is left.
"""
import math

from ..geo import WALK_DETOUR_FACTOR, WALK_SPEED_M_PER_MIN, haversine_m
from ..models import Day, Place, PlanRequest
from .base import assemble_days

DEFAULT_HOURS = 8.0
MAX_SIGHTS_PER_DAY = 10
# Only the best candidates are tried for a day: obscure places never win anyway
DAY_CANDIDATES = 60
# Food-walk area around its food street: ~15 min walk edge to center
DAY_RADIUS_M = 1200
MIN_SIGHTS_PER_DAY = 3
# Minutes spent at a place (rough averages, enough to judge "does it fit the day")
VISIT_MIN = {"museum": 90, "sight": 30, "viewpoint": 15, "park": 30,
             # Only pinned places can be food or shops inside the sights route
             "restaurant": 60, "cafe": 20, "shop": 45}
MEAL_MIN = {"breakfast": 30, "lunch": 60, "cafe": 20, "dessert": 20, "dinner": 75}
MEAL_DETOUR_MIN = 8  # a meal is rarely exactly on the way
ALL_MEALS = ("breakfast", "lunch", "cafe", "dinner")
# Anchors of different days must be this far apart, so days cover different areas
ANCHOR_MIN_SEP_M = 1500
# Max extra distance (straight line) a coffee or a meal may add to the route;
# ~800 m is about 10 extra minutes on foot
MAX_FOOD_DETOUR_M = 800      # food-walk radius
# Meal on a sights day: the closest-to-the-way place, if it is at most this far off.
# Was 800 m: in districts with few restaurants whole days got no meals.
MAX_FOOD_DETOUR_FAR_M = 1500

FOOD = ("restaurant", "cafe")
INTEREST_BOOST = 2.0
FOOD_WORDS = {"food", "еда"}
SHOP_WORDS = {"shopping", "шопинг"}
# Shopping stops: where travellers go first; a street with more shops ranks higher
SHOP_KIND_SCORE = {"street": 3.0, "market": 3.0, "mall": 2.0, "department": 2.0, "souvenir": 1.0}
# Extra walking a shopping stop may add to a sights day (~20 min there and back)
MAX_SHOP_DETOUR_M = 1500
# Shopping walk: at most this many shops a day, all within the day's area
MAX_SHOPS_PER_WALK = 5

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
        "pinned": "Ты добавил это место сам.",
        "base_start": "Отсюда начинается день.",
        "base_end": "Сюда возвращаешься в конце дня.",
        # Empty = the app's category label ("Market") already says it all
        "shop_mall": "",
        "shop_department": "",
        "shop_market": "",
        "shop_souvenir": "",
        "shop_street": "Торговая улица: рядом около {n} магазинов одежды, обуви и сувениров.",
        "shop_title": "День {n}: шопинг",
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
        "pinned": "You added this place.",
        "base_start": "The day starts here.",
        "base_end": "Back here at the end of the day.",
        "shop_mall": "",
        "shop_department": "",
        "shop_market": "",
        "shop_souvenir": "",
        "shop_street": "Shopping street: about {n} clothing, shoe and souvenir shops along it.",
        "shop_title": "Day {n}: shopping walk",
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
        "pinned": "הוספת את המקום הזה בעצמך.",
        "base_start": "כאן מתחיל היום.",
        "base_end": "חוזרים לכאן בסוף היום.",
        "shop_mall": "",
        "shop_department": "",
        "shop_market": "",
        "shop_souvenir": "",
        "shop_street": "רחוב קניות: כ-{n} חנויות בגדים, נעליים ומזכרות לאורכו.",
        "shop_title": "יום {n}: סיור קניות",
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
    return (bool(words & FOOD_WORDS) and not sight_categories(interests)
            and not wants_shopping(interests))


def wants_shopping(interests: list[str]) -> bool:
    return bool({w.strip().lower() for w in interests} & SHOP_WORDS)


def is_shopping_walk(interests: list[str]) -> bool:
    """Shopping without any sight interest (food allowed): a day around the shops."""
    return wants_shopping(interests) and not sight_categories(interests)


def shop_score(place: Place) -> float:
    kind = place.tags.get("shop_kind", "")
    s = SHOP_KIND_SCORE.get(kind, 1.0)
    if kind == "street":
        s += math.log2(1 + int(place.tags.get("shops", "0") or 0)) / 2
    if "wikidata" in place.tags:
        s += 1.0
    return s


def shop_stops_for_hours(hours: float) -> int:
    """Shopping stops on a sights day: a short day has room for one, a long one for two."""
    if hours >= 7:
        return 2
    return 1 if hours >= 4 else 0


def stop_note(place: Place, text: dict, pinned_ids: frozenset[str] = frozenset()) -> str:
    """Note under a stop of the route (not a meal): pinned, shop kind or category."""
    if place.id in pinned_ids:
        return text["pinned"]
    kind = place.tags.get("shop_kind")
    if place.category == "shop" and kind:
        return text[f"shop_{kind}"].format(n=place.tags.get("shops", ""))
    return text.get(place.category, "")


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


def meals_for_hours(hours: float) -> list[str]:
    """Which meals a walk of this length needs: a 5-hour walk has no breakfast."""
    if hours >= 8:
        return list(ALL_MEALS)
    if hours >= 6:
        return ["lunch", "cafe", "dinner"]
    if hours >= 4:
        return ["lunch", "cafe"]
    if hours >= 2:
        return ["cafe"]
    return []


def choose_seeds(ranked: list[Place], days: int,
                 fixed: dict[int, Place] | None = None) -> list[Place]:
    """One seed per day: the best sight far enough from the other seeds.

    `fixed` = day index -> seed chosen in advance (a day with pinned places is
    centred on them); the other days keep away from those seeds too.
    """
    seeds: list[Place | None] = [None] * days
    for d, place in (fixed or {}).items():
        if 0 <= d < days:
            seeds[d] = place
    for d in range(days):
        if seeds[d] is not None:
            continue
        taken = [s for s in seeds if s is not None]
        free = [p for p in ranked if all(p.id != s.id for s in taken)]
        if not free:
            break
        seeds[d] = next((p for p in free
                         if all(_dist(p, s) >= ANCHOR_MIN_SEP_M for s in taken)), free[0])
    # A city with fewer sights than days: the days without a seed are dropped
    return [s for s in seeds if s is not None]


def route_m(route: list[Place]) -> float:
    return sum(_dist(a, b) for a, b in zip(route, route[1:]))


def day_minutes(route: list[Place], meals: list[str]) -> float:
    """Estimated length of a day: walking + time at each sight + meals."""
    walk = route_m(route) * WALK_DETOUR_FACTOR / WALK_SPEED_M_PER_MIN
    visits = sum(VISIT_MIN.get(p.category, 30) for p in route)
    food = sum(MEAL_MIN[m] + MEAL_DETOUR_MIN for m in meals)
    return walk + visits + food


def cheapest_insertion(route: list[Place], place: Place) -> list[Place]:
    """Put `place` where it lengthens the walk least (start, end or between two stops)."""
    best, best_cost = None, float("inf")
    for i in range(len(route) + 1):
        trial = route[:i] + [place] + route[i:]
        cost = route_m(trial)
        if cost < best_cost:
            best, best_cost = trial, cost
    return best


def two_opt(route: list[Place]) -> list[Place]:
    """Remove crossings: reverse a piece of the path while that makes it shorter."""
    best = list(route)
    improved = True
    while improved:
        improved = False
        for i in range(len(best) - 1):
            for k in range(i + 1, len(best)):
                trial = best[:i] + best[i:k + 1][::-1] + best[k + 1:]
                if route_m(trial) < route_m(best) - 1:
                    best, improved = trial, True
    return best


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


def best_route(group: list[Place]) -> list[Place]:
    return two_opt(nearest_neighbour_order(group))


def wants_meals(interests: list[str]) -> bool:
    """Meals on the way: when "food" is chosen, or nothing is (= show the usual day).

    "Views" alone means views only: the traveller asked for no restaurants.
    """
    return not interests or "food" in interests


def plan_sight_days(ranked: list[Place], days: int, hours: float,
                    with_meals: bool = True,
                    pinned: dict[int, list[Place]] | None = None,
                    reserved_min: float = 0) -> list[list[Place]]:
    """Routes per day, most famous sights first, each day within `hours`.

    `pinned` = day index -> places that must be in that day (added by hand).
    They are placed first and never dropped; the budget only limits the rest.
    `reserved_min` = minutes kept free in every day (for shopping stops added later).
    """
    budget = hours * 60 - reserved_min
    meals = meals_for_hours(hours) if with_meals else []
    pinned = {d: ps for d, ps in (pinned or {}).items() if ps and 0 <= d < days}
    # A day with pins is centred on its first pin, so it grows around the traveller's choice
    seeds = choose_seeds(ranked, days, {d: ps[0] for d, ps in pinned.items()})
    if not seeds:
        return []
    def closest_seed(place: Place) -> int:
        return min(range(len(seeds)), key=lambda i: _dist(place, seeds[i]))

    area = {p.id: closest_seed(p) for p in ranked}
    used: set[str] = set()
    routes: list[list[Place]] = [[] for _ in seeds]
    # Seeds keep day order, so day index d is still routes[d] when every day has a seed;
    # otherwise map each pinned day to the route of its own seed
    for d, places in pinned.items():
        r = next(i for i, s in enumerate(seeds) if s.id == places[0].id)
        routes[r] = best_route(places)
        used.update(p.id for p in places)

    def fill(d: int, candidates: list[Place]) -> None:
        route = routes[d]
        for place in candidates[:DAY_CANDIDATES]:
            if len(route) >= MAX_SIGHTS_PER_DAY:
                break
            if place.id in used:
                continue
            trial = cheapest_insertion(route, place)
            # The day's best sight is always taken, even if the budget is tiny
            if not route or day_minutes(trial, meals) <= budget:
                route = two_opt(trial)
                used.add(place.id)
        routes[d] = route

    # Pass 1: each day only in its own area, so day 1 cannot eat day 2's sights
    for d in range(len(seeds)):
        fill(d, [p for p in ranked if area[p.id] == d])
    # Pass 2: time left in a day? Add the best remaining sights from anywhere
    for d in range(len(seeds)):
        fill(d, [p for p in ranked if p.id not in used])
    return routes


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
    # Normally <= 800 m off the way; up to ~10 min more still beats skipping the meal
    return best if detour(best) <= MAX_FOOD_DETOUR_FAR_M else None


def meal_slots(n_sights: int, meals=ALL_MEALS) -> dict[int, list[str]]:
    """Which meals go after which sight. Key -1 = before the first sight.

    5 sights, all meals: breakfast, S1, S2, lunch, S3, S4, coffee, S5, dinner.
    Shorter walks have fewer meals (see meals_for_hours).
    """
    slots: dict[int, list[str]] = {}
    if "breakfast" in meals:
        slots[-1] = ["breakfast"]
    last = n_sights - 1
    lunch_after = max(0, n_sights // 2 - 1)
    if "lunch" in meals:
        slots.setdefault(lunch_after, []).append("lunch")
    if "cafe" in meals:
        if "lunch" not in meals:
            slots.setdefault(max(0, (n_sights - 1) // 2), []).append("cafe")
        elif n_sights - 2 > lunch_after:
            slots.setdefault(n_sights - 2, []).append("cafe")
    if "dinner" in meals:
        slots.setdefault(last, []).append("dinner")
    return slots


def _food_note(place: Place, meal: str, text: dict, lang: str) -> str:
    note = text[meal]
    if "cuisine" in place.tags:
        note += " " + text["cuisine"].format(c=cuisine_text(place.tags["cuisine"], lang))
    return note


def sights_day(route: list[Place], food: list[Place], used: set[str],
               text: dict, lang: str, meals=ALL_MEALS,
               pinned_ids: frozenset[str] = frozenset()) -> list[dict]:
    """Sights in walking order with meals slotted where the walker will be."""
    slots = meal_slots(len(route), meals)
    stops: list[dict] = []
    for idx in range(-1, len(route)):
        if idx >= 0:
            sight = route[idx]
            stops.append({"id": sight.id, "note": stop_note(sight, text, pinned_ids)})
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
        cur = (min(breakfast_options, key=lambda f, a=anchor: _dist(f, a))
               if breakfast_options else anchor)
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


# --- Shopping ----------------------------------------------------------------

def add_shops(route: list[Place], shops: list[Place], used: set[str], count: int) -> list[Place]:
    """Insert up to `count` shopping stops where they add the least walking.

    Value = shop score minus a penalty for the detour (1 point per 500 m), so a market
    next door beats a mall 1.4 km away. Two stops in one day are of different kinds
    when the city allows (a street and a market rather than two malls).
    """
    kinds: set[str] = set()
    for _ in range(count):
        best, best_value, best_route_ = None, -math.inf, route
        free = [s for s in shops if s.id not in used]
        varied = [s for s in free if s.tags.get("shop_kind") not in kinds] or free
        for shop in varied:
            trial = cheapest_insertion(route, shop)
            detour = route_m(trial) - route_m(route)
            if route and detour > MAX_SHOP_DETOUR_M * 2:  # there and back
                continue
            value = shop_score(shop) - detour / 500
            if value > best_value:
                best, best_value, best_route_ = shop, value, trial
        if best is None:
            break
        used.add(best.id)
        kinds.add(best.tags.get("shop_kind", ""))
        route = two_opt(best_route_)
    return route


def shopping_walk_routes(shops: list[Place], sights: list[Place], days: int, hours: float,
                         meals: list[str]) -> list[list[Place]]:
    """Per day: the best shopping place not used yet, the shops around it that fit the
    time, and one famous sight close by as a point between the shops."""
    budget = hours * 60
    used: set[str] = set()
    anchors: list[Place] = []
    routes: list[list[Place]] = []
    ranked = sorted(shops, key=lambda p: -shop_score(p))
    ranked_sights = sorted(sights, key=lambda p: -score(p, []))
    for _ in range(days):
        free = [p for p in ranked if p.id not in used]
        if not free:
            break
        anchor = next((p for p in free if all(_dist(p, a) >= ANCHOR_MIN_SEP_M for a in anchors)),
                      free[0])
        anchors.append(anchor)
        used.add(anchor.id)
        route = [anchor]
        area = [p for p in free if p is not anchor and _dist(p, anchor) <= DAY_RADIUS_M]
        kinds = {anchor.tags.get("shop_kind")}
        # Other kinds first: a market and a street beat three souvenir shops
        area.sort(key=lambda p, k=kinds: (p.tags.get("shop_kind") in k, -shop_score(p)))
        for shop in area:
            if len(route) >= MAX_SHOPS_PER_WALK:
                break
            trial = cheapest_insertion(route, shop)
            if day_minutes(trial, meals) <= budget:
                route = trial
                used.add(shop.id)
        sight = next((s for s in ranked_sights
                      if s.id not in used and _dist(s, anchor) <= MAX_FOOD_DETOUR_M), None)
        if sight and day_minutes(cheapest_insertion(route, sight), meals) <= budget:
            route = cheapest_insertion(route, sight)
            used.add(sight.id)
        routes.append(two_opt(route))
    return routes


def insert_pins(raw_days: list[dict], pins: dict[int, list[Place]],
                by_id: dict[str, Place], text: dict) -> list[dict]:
    """Put pinned places into already built days where they lengthen the walk least.

    Used by the food walk, whose days are built meal by meal, not from a route.
    """
    for d, places in pins.items():
        if d >= len(raw_days):
            raw_days.append({"day": len(raw_days) + 1, "title": "", "stops": []})
            d = len(raw_days) - 1
        stops = raw_days[d]["stops"]
        for place in places:
            route = [by_id[s["id"]] for s in stops if s["id"] in by_id]
            at = cheapest_insertion(route, place).index(place)
            stops.insert(at, {"id": place.id, "note": text["pinned"]})
    return raw_days


def pins_by_day(req: PlanRequest) -> dict[int, list[Place]]:
    """Day index (0-based) -> pinned places, in the order they were added."""
    out: dict[int, list[Place]] = {}
    for pin in req.pinned:
        out.setdefault(min(pin.day, req.days) - 1, []).append(pin.place)
    return out


def build_raw_days(req: PlanRequest, places: list[Place]) -> list[dict]:
    text = NOTES.get(req.lang, NOTES["en"])
    pins = pins_by_day(req)
    pinned_ids = frozenset(p.id for ps in pins.values() for p in ps)
    # Pinned places are placed by hand: keep them out of the automatic picks
    free = [p for p in places if p.id not in pinned_ids]
    sights = [p for p in free if p.category not in FOOD and p.category not in ("shop", "start")]
    base = next((p for p in places if p.id == "base/start"), None)
    base_end = next((p for p in places if p.id == "base/end"), None)
    food = [p for p in free if p.category in FOOD]
    shops = [p for p in free if p.category == "shop"] if wants_shopping(req.interests) else []
    hours = req.hours or DEFAULT_HOURS
    with_meals = wants_meals(req.interests)
    meals = meals_for_hours(hours) if with_meals else []

    if shops and is_shopping_walk(req.interests):
        used: set[str] = set()
        raw = [{"day": n + 1, "title": text["shop_title"].format(n=n + 1),
                "stops": sights_day(route, food, used, text, req.lang, meals, pinned_ids)}
               for n, route in enumerate(shopping_walk_routes(shops, sights, req.days,
                                                              hours, meals))]
        return insert_pins(raw, pins, {p.id: p for p in places}, text)

    if is_food_walk(req.interests):
        raw = insert_pins(food_walk_days(req, food, sights, text), pins,
                          {p.id: p for p in places}, text)
        for n, day in enumerate(raw):
            day["day"] = n + 1
            day["title"] = day["title"] or text["food_title"].format(n=n + 1)
        return raw

    sights = filter_by_interest(sights, req.interests, req.days)
    # Stable sort: equal scores keep input order, so results are reproducible
    ranked = sorted(sights, key=lambda p: -score(p, req.interests))
    n_shops = shop_stops_for_hours(hours) if shops else 0
    reserved = n_shops * (VISIT_MIN["shop"] + MEAL_DETOUR_MIN)

    used: set[str] = set()
    used_shops: set[str] = set()
    raw_days: list[dict] = []
    routes = plan_sight_days(ranked, req.days, hours, with_meals, pins, reserved)
    if n_shops:
        routes = [add_shops(r, shops, used_shops, n_shops) if r else r for r in routes]
    if base:
        # Start each day at the end of its walk that is closer to where you stay
        routes = [r[::-1] if len(r) > 1 and _dist(base, r[-1]) < _dist(base, r[0]) else r
                  for r in routes]
    for n, route in enumerate(r for r in routes if r):
        # Title names the day's most important sight, not the first stop.
        # A pinned place with no fame data still wins: it is what the day is about.
        # A point the traveller marked by hand ("My point") does not name the day
        title_place = max(route, key=lambda p: (p.id in pinned_ids and p.category != "custom",
                                                p.category not in ("shop", "custom"),
                                                score(p, req.interests)))
        raw_days.append({"day": n + 1,
                         "title": text["title"].format(n=n + 1, a=title_place.name),
                         "stops": with_base_stops(sights_day(route, food, used, text, req.lang,
                                                             meals, pinned_ids),
                                                  base, base_end, text)})
    return raw_days


def with_base_stops(stops: list[dict], base: Place | None, base_end: Place | None,
                    text: dict) -> list[dict]:
    """The day starts (and ends) where the traveller stays."""
    if base is None:
        return stops
    out = [{"id": base.id, "note": text["base_start"]}, *stops]
    if base_end is not None:
        out.append({"id": base_end.id, "note": text["base_end"]})
    return out


class RulePlanner:
    name = "rule"

    async def plan(self, req: PlanRequest, places: list[Place]) -> list[Day]:
        return assemble_days(build_raw_days(req, places), places)
