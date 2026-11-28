"""Planner factory: PLANNER in .env picks who builds the itinerary."""
import os

from .base import Planner, PlannerError
from .claude import ClaudePlanner
from .gemini import GeminiPlanner
from .rule import RulePlanner

__all__ = ["Planner", "PlannerError", "make_planner"]


def make_planner(name: str | None = None) -> Planner:
    name = (name or os.getenv("PLANNER", "rule")).strip().lower()
    if name == "rule":
        return RulePlanner()
    if name == "gemini":
        return GeminiPlanner(os.getenv("GEMINI_API_KEY", ""),
                             os.getenv("GEMINI_MODEL", "gemini-flash-latest"))
    if name == "claude":
        return ClaudePlanner(os.getenv("ANTHROPIC_API_KEY", ""),
                             os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5"))
    raise PlannerError(500, f"Unknown PLANNER '{name}' (use rule | gemini | claude)")
