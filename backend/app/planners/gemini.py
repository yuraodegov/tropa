"""Gemini planner (free tier): forced function call over the plain REST API.

No extra SDK: httpx is already a dependency, and the REST payload is small.
"""
import copy

import httpx

from ..models import Day, Place, PlanRequest
from .base import (ITINERARY_SCHEMA, ITINERARY_TOOL_DESCRIPTION, ITINERARY_TOOL_NAME,
                   PlannerError, assemble_days, system_prompt, user_message)

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def to_gemini_schema(schema: dict) -> dict:
    """Gemini 'parameters' use OpenAPI types in upper case: OBJECT, ARRAY, STRING..."""
    out = copy.deepcopy(schema)

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("type"), str):
                node["type"] = node["type"].upper()
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(out)
    return out


def build_body(req: PlanRequest, places: list[Place]) -> dict:
    return {
        "systemInstruction": {"parts": [{"text": system_prompt(req)}]},
        "contents": [{"role": "user", "parts": [{"text": user_message(req, places)}]}],
        "tools": [{"functionDeclarations": [{
            "name": ITINERARY_TOOL_NAME,
            "description": ITINERARY_TOOL_DESCRIPTION,
            "parameters": to_gemini_schema(ITINERARY_SCHEMA),
        }]}],
        # mode ANY = the model must call one of the allowed functions
        "toolConfig": {"functionCallingConfig": {
            "mode": "ANY", "allowedFunctionNames": [ITINERARY_TOOL_NAME]}},
        # Thinking models spend part of this budget on reasoning, so keep it roomy
        "generationConfig": {"maxOutputTokens": 8192},
    }


def extract_days(data: dict) -> list[dict]:
    """Pull build_itinerary args out of a generateContent response."""
    for cand in data.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            call = part.get("functionCall")
            if call and call.get("name") == ITINERARY_TOOL_NAME:
                return call.get("args", {}).get("days", [])
    reason = (data.get("candidates") or [{}])[0].get("finishReason", "no candidates")
    raise PlannerError(502, f"Gemini: answered without the itinerary function call ({reason})")


class GeminiPlanner:
    name = "gemini"

    def __init__(self, api_key: str, model: str, transport: httpx.AsyncBaseTransport | None = None):
        if not api_key:
            raise PlannerError(500, "PLANNER=gemini but GEMINI_API_KEY is not set in .env")
        self.api_key = api_key
        self.model = model
        self.transport = transport  # tests inject httpx.MockTransport here

    async def plan(self, req: PlanRequest, places: list[Place]) -> list[Day]:
        url = API_URL.format(model=self.model)
        # Key goes in a header, not the URL, so it never lands in logs
        headers = {"x-goog-api-key": self.api_key}
        try:
            async with httpx.AsyncClient(timeout=90, transport=self.transport) as http:
                resp = await http.post(url, json=build_body(req, places), headers=headers)
        except httpx.TransportError as e:
            raise PlannerError(504, f"Gemini: connection failed or timed out: {type(e).__name__}") from e

        if resp.status_code != 200:
            raise PlannerError(502, _error_text(resp, self.model))
        return assemble_days(extract_days(resp.json()), places)


def _error_text(resp: httpx.Response, model: str) -> str:
    try:
        msg = resp.json().get("error", {}).get("message", resp.text[:200])
    except ValueError:
        msg = resp.text[:200]
    hints = {
        400: "check GEMINI_API_KEY in .env",
        403: "key has no access to this API/project",
        404: f"model '{model}' not found, check GEMINI_MODEL",
        429: "free tier quota exceeded, wait or try tomorrow",
    }
    hint = hints.get(resp.status_code, "")
    return f"Gemini: HTTP {resp.status_code}: {msg}" + (f" ({hint})" if hint else "")
