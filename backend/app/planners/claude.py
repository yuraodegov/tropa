"""Claude planner: forced tool call, the model picks and orders candidate ids."""
import anthropic
from anthropic import AsyncAnthropic

from ..models import Day, Place, PlanRequest
from .base import (ITINERARY_SCHEMA, ITINERARY_TOOL_DESCRIPTION, ITINERARY_TOOL_NAME,
                   PlannerError, assemble_days, system_prompt, user_message)


class ClaudePlanner:
    name = "claude"

    def __init__(self, api_key: str, model: str):
        if not api_key or api_key.endswith("..."):
            raise PlannerError(500, "PLANNER=claude but ANTHROPIC_API_KEY is not set in .env")
        self.model = model
        # Fail fast instead of hanging for minutes; SDK retries twice by default
        self.client = AsyncAnthropic(api_key=api_key, timeout=90.0, max_retries=1)

    async def plan(self, req: PlanRequest, places: list[Place]) -> list[Day]:
        try:
            msg = await self.client.messages.create(
                model=self.model,
                max_tokens=4000,
                system=system_prompt(req),
                tools=[{"name": ITINERARY_TOOL_NAME,
                        "description": ITINERARY_TOOL_DESCRIPTION,
                        "input_schema": ITINERARY_SCHEMA}],
                tool_choice={"type": "tool", "name": ITINERARY_TOOL_NAME},
                messages=[{"role": "user", "content": user_message(req, places)}],
            )
        except anthropic.AuthenticationError:
            raise PlannerError(502, "Claude: invalid API key (check ANTHROPIC_API_KEY in .env)") from None
        except anthropic.NotFoundError:
            raise PlannerError(502, f"Claude: model not found '{self.model}' (check CLAUDE_MODEL)") from None
        except anthropic.APIStatusError as e:
            # e.g. 400 low credit balance, 429 rate limit, 529 overloaded
            raise PlannerError(502, f"Claude: HTTP {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise PlannerError(504, f"Claude: connection failed or timed out: {e}") from e

        tool_block = next((b for b in msg.content if b.type == "tool_use"), None)
        if tool_block is None:
            raise PlannerError(502, "Claude: answered without the itinerary tool call")
        return assemble_days(tool_block.input.get("days", []), places)
