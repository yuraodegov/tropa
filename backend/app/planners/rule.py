"""Rule-based planner: no LLM, no key, no cost.

Steps:
1. Score sights by the traveller's interests and pick the best N per day.
2. Split them into `days` geographic clusters of equal size (balanced k-means).
3. Order each day by nearest neighbour, then slot in a cafe and restaurants
   close to where the walker will be at that moment.
"""
from ..geo import haversine_m
from ..models import Day, Place, PlanRequest
from .base import assemble_days

SIGHTS_PER_DAY = 5
# Do not send the walker further than this for a coffee or a meal
MAX_FOOD_DETOUR_M = 1200
KMEANS_ROUNDS = 6

FOOD = ("restaurant", "cafe")

# Interest words (en + ru) -> categories they boost
INTEREST_CATEGORIES: dict[str, set[str]] = {
    "history": {"sight", "museum"}, "история": {"sight", "museum"},
    "art": {"museum"}, "искусство": {"museum"},
    "museums": {"museum"}, "музеи": {"museum"},
    "nature": {"park", "viewpoint"}, "природа": {"park", "viewpoint"},
    "parks": {"park"}, "парки": {"park"},
    "views": {"viewpoint"}, "виды": {"viewpoint"},
}

NOTES = {
    "ru": {
        "sight": "Достопримечательность: стоит посмотреть.",
        "museum": "Музей: заложи на него 1–2 часа.",
        "viewpoint": "Смотровая точка: хороший вид на город.",
        "park": "Парк: можно передохнуть в тени.",
        "cafe": "Перерыв на кофе.",
        "lunch": "Обед.",
        "dinner": "Ужин в конце дня.",
        "title": "День {n}: {a} и окрестности",
        "cuisine": "Кухня: {c}.",
    },
    "en": {
        "sight": "Landmark worth a look.",
        "museum": "Museum: plan 1-2 hours.",
        "viewpoint": "Viewpoint with a good look over the city.",
        "park": "Park: a shady place to rest.",
        "cafe": "Coffee break.",
        "lunch": "Lunch.",
        "dinner": "Dinner to end the day.",
        "title": "Day {n}: {a} and around",
        "cuisine": "Cuisine: {c}.",
    },
}


def _dist(a: Place, b: Place) -> float:
    return haversine_m(a.lat, a.lon, b.lat, b.lon)


def score(place: Place, interests: list[str]) -> int:
    boosted: set[str] = set()
    for word in interests:
        boosted |= INTEREST_CATEGORIES.get(word.strip().lower(), set())
    s = 1
    if place.category in boosted:
        s += 2
    if "wikipedia" in place.tags:  # notable enough to have an article
        s += 1
    return s


def balanced_clusters(points: list[Place], k: int, size: int) -> list[list[Place]]:
    """Split points into k geographic groups of at most `size` each."""
    if k <= 1 or len(points) <= size:
        return [points[:size]]
    # Farthest-point init: deterministic and spreads centers across the city
    centers = [(points[0].lat, points[0].lon)]
    while len(centers) < k:
        far = max(points, key=lambda p: min(haversine_m(p.lat, p.lon, c[0], c[1])
                                            for c in centers))
        centers.append((far.lat, far.lon))

    groups: list[list[Place]] = []
    for _ in range(KMEANS_ROUNDS):
        # Capacity-constrained assignment: closest (point, center) pairs first
        pairs = sorted(
            (haversine_m(p.lat, p.lon, c[0], c[1]), i, j)
            for i, p in enumerate(points) for j, c in enumerate(centers)
        )
        owner: dict[int, int] = {}
        load = [0] * k
        for _, i, j in pairs:
            if i not in owner and load[j] < size:
                owner[i] = j
                load[j] += 1
        groups = [[points[i] for i, j in owner.items() if j == g] for g in range(k)]
        centers = [
            (sum(p.lat for p in grp) / len(grp), sum(p.lon for p in grp) / len(grp))
            if grp else centers[g]
            for g, grp in enumerate(groups)
        ]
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


def _pick_food(near: Place, food: list[Place], used: set[str], kind: str) -> Place | None:
    options = [f for f in food if f.id not in used and f.category == kind]
    if not options:  # e.g. no cafes mapped: any food place will do
        options = [f for f in food if f.id not in used]
    if not options:
        return None
    best = min(options, key=lambda f: _dist(near, f))
    return best if _dist(near, best) <= MAX_FOOD_DETOUR_M else None


def build_raw_days(req: PlanRequest, places: list[Place]) -> list[dict]:
    text = NOTES.get(req.lang, NOTES["en"])
    sights = [p for p in places if p.category not in FOOD]
    food = [p for p in places if p.category in FOOD]

    # Stable sort: equal scores keep Overpass order, so results are reproducible
    ranked = sorted(sights, key=lambda p: -score(p, req.interests))
    chosen = ranked[: req.days * SIGHTS_PER_DAY]
    groups = balanced_clusters(chosen, req.days, SIGHTS_PER_DAY)

    used: set[str] = set()
    raw_days: list[dict] = []
    for n, group in enumerate(g for g in groups if g):
        route = nearest_neighbour_order(group)
        stops: list[dict] = []
        for idx, sight in enumerate(route):
            stops.append({"id": sight.id, "note": text.get(sight.category, text["sight"])})
            # Coffee after the 2nd sight, lunch after the 4th, dinner at the end
            slot = {1: ("cafe", "cafe"), 3: ("restaurant", "lunch")}.get(idx)
            if idx == len(route) - 1:
                slot = ("restaurant", "dinner")
            if slot:
                place = _pick_food(sight, food, used, slot[0])
                if place:
                    used.add(place.id)
                    note = text[slot[1]]
                    if "cuisine" in place.tags:
                        note += " " + text["cuisine"].format(c=place.tags["cuisine"])
                    stops.append({"id": place.id, "note": note})
        raw_days.append({"day": n + 1,
                         "title": text["title"].format(n=n + 1, a=route[0].name),
                         "stops": stops})
    return raw_days


class RulePlanner:
    name = "rule"

    async def plan(self, req: PlanRequest, places: list[Place]) -> list[Day]:
        return assemble_days(build_raw_days(req, places), places)
