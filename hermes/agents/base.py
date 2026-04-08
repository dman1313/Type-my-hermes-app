"""Base agent class and shared Claude client."""

import json
import logging
from typing import Any

import anthropic

from hermes.core.config import settings

logger = logging.getLogger(__name__)


def get_anthropic_client() -> anthropic.AsyncAnthropic:
    return anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)


class BaseAgent:
    """Shared infrastructure for all Claude-powered agents."""

    model: str = settings.anthropic_model
    max_tokens: int = 4096

    def __init__(self) -> None:
        self.client = get_anthropic_client()

    async def _call(
        self,
        system: str,
        user: str,
        tools: list[dict] | None = None,
        tool_choice: dict | None = None,
    ) -> anthropic.types.Message:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        if tools:
            kwargs["tools"] = tools
        if tool_choice:
            kwargs["tool_choice"] = tool_choice
        return await self.client.messages.create(**kwargs)

    def _extract_tool_result(self, message: anthropic.types.Message) -> dict[str, Any]:
        """Pull the first tool_use block's input dict."""
        for block in message.content:
            if block.type == "tool_use":
                return block.input  # type: ignore[attr-defined]
        raise ValueError("No tool_use block found in response")

    def _extract_text(self, message: anthropic.types.Message) -> str:
        """Pull the first text block."""
        for block in message.content:
            if block.type == "text":
                return block.text  # type: ignore[attr-defined]
        return ""

    def _extract_json(self, message: anthropic.types.Message) -> Any:
        """Parse JSON from first text block."""
        raw = self._extract_text(message)
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start == -1 or end == 0:
            raise ValueError(f"No JSON object found in: {raw[:200]}")
        return json.loads(raw[start:end])
