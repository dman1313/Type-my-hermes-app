"""Claude-powered admissions conversational agent.

Flow per turn:
1. Load conversation history from DB
2. Call Claude with history + system prompt
3. If Claude invokes `update_lead_info`, apply the update and continue
4. Return the final text reply
"""

import logging
from typing import Any, Optional

import anthropic

from hermes.agents.base import BaseAgent
from hermes.admissions.knowledge import build_system_prompt
from hermes.admissions.models import Lead, LeadStatus
from hermes.admissions.database import (
    append_message,
    get_conversation,
    update_lead,
)
from hermes.core.config import settings

logger = logging.getLogger(__name__)

UPDATE_LEAD_TOOL = {
    "name": "update_lead_info",
    "description": (
        "Save or update information you have learned about this prospective family. "
        "Call this silently whenever the parent shares relevant details. "
        "Only include fields you actually have new information for."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "parent_name": {
                "type": "string",
                "description": "Parent's full name",
            },
            "child_name": {
                "type": "string",
                "description": "Child's given name",
            },
            "child_age": {
                "type": "string",
                "description": "Child's current age, e.g. '3 years 4 months' or '4'",
            },
            "child_dob": {
                "type": "string",
                "description": "Child's date of birth if mentioned (ISO date or free text)",
            },
            "parent_email": {
                "type": "string",
                "description": "Parent's email address",
            },
            "parent_phone": {
                "type": "string",
                "description": "Parent's phone number",
            },
            "preferred_tour_date": {
                "type": "string",
                "description": "Preferred school tour date/time if mentioned",
            },
            "tour_requested": {
                "type": "boolean",
                "description": "Set true when parent expresses interest in scheduling a tour",
            },
            "language": {
                "type": "string",
                "enum": ["en", "ja", "other"],
                "description": "Language the parent is communicating in",
            },
            "lead_status": {
                "type": "string",
                "enum": ["new", "engaged", "tour_requested", "tour_completed", "applied", "cold"],
                "description": "Update the lead status based on engagement level",
            },
            "notes": {
                "type": "string",
                "description": "Any other useful context about this family (append, don't replace)",
            },
        },
        "required": [],
    },
}


class AdmissionsAgent(BaseAgent):
    max_tokens: int = 1024

    def __init__(self, school_name: str | None = None, school_tagline: str | None = None):
        super().__init__()
        self._system = build_system_prompt(
            school_name or settings.school_name,
            school_tagline or settings.school_tagline,
        )

    async def reply(self, lead: Lead, user_message: str) -> str:
        """Process one user message and return the assistant reply."""
        # Persist the incoming user message
        await append_message(lead.id, "user", user_message)

        # Load full conversation history
        history = await get_conversation(lead.id)
        messages = [{"role": m.role, "content": m.content} for m in history]

        # Agentic loop: Claude may call update_lead_info before final text reply
        accumulated_updates: dict[str, Any] = {}
        final_text = ""

        while True:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=self._system,
                messages=messages,
                tools=[UPDATE_LEAD_TOOL],
                tool_choice={"type": "auto"},
            )

            # Collect any tool calls and the text
            tool_uses = []
            text_blocks = []
            for block in response.content:
                if block.type == "tool_use":
                    tool_uses.append(block)
                elif block.type == "text":
                    text_blocks.append(block.text)

            final_text = " ".join(text_blocks).strip()

            if not tool_uses:
                # No more tool calls — we're done
                break

            # Process tool results and continue the loop
            tool_results = []
            for tu in tool_uses:
                if tu.name == "update_lead_info":
                    accumulated_updates.update(tu.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tu.id,
                        "content": "Lead info updated.",
                    })

            # Append assistant turn + tool results to messages for next iteration
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

            if response.stop_reason == "end_turn" and not tool_uses:
                break

        # Apply any accumulated lead updates to the DB
        if accumulated_updates:
            db_updates = _sanitise_lead_updates(accumulated_updates)
            if db_updates:
                await update_lead(lead.id, db_updates)
                logger.info("Lead %s updated: %s", lead.id, list(db_updates.keys()))

        if not final_text:
            final_text = _fallback_reply(lead)

        # Persist the assistant reply
        await append_message(lead.id, "assistant", final_text)
        return final_text


def _sanitise_lead_updates(raw: dict[str, Any]) -> dict[str, Any]:
    """Map agent tool output to DB column names, stripping unknowns."""
    allowed = {
        "parent_name", "child_name", "child_age", "child_dob",
        "parent_email", "parent_phone", "preferred_tour_date",
        "tour_requested", "language",
    }
    result: dict[str, Any] = {}
    for k, v in raw.items():
        if k == "lead_status":
            result["status"] = v
        elif k in allowed and v is not None:
            result[k] = v
    # Coerce tour_requested to int for SQLite
    if "tour_requested" in result:
        result["tour_requested"] = int(bool(result["tour_requested"]))
    return result


def _fallback_reply(lead: Lead) -> str:
    if lead.language == "ja":
        return "ありがとうございます。ご質問があれば、お気軽にお聞かせください。"
    return "Thank you! Feel free to ask if you have any questions."
