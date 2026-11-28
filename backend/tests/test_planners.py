"""Offline planner tests: no network, no API keys."""
import asyncio

import httpx
import pytest

from app.models import Place, PlanRequest
from app.planners import PlannerError, make_planner
from app.planners.gemini import GeminiPlanner, to_gemini_schema
from app.planners.rule import RulePlanner, balanced_clusters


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


def test_balanced_clusters_split_by_district():
    places = [p for p in _rome_like() if p.category not in ("cafe", "restaurant")]
    groups = balanced_clusters(places, k=2, size=5)
    assert sorted(len(g) for g in groups) == [5, 5]
    # Each group is one district: same longitude inside a group
    for g in groups:
        assert len({p.lon for p in g}) == 1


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
