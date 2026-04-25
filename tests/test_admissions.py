"""Tests for the admissions module."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from hermes.admissions.knowledge import build_system_prompt, SCHOOL, PROGRAMS, FEES, TOUR_SLOTS
from hermes.admissions.models import Lead, ConversationMessage, LeadStatus, Language
from hermes.admissions.agent import _sanitise_lead_updates, _fallback_reply


# ── Knowledge base tests ──────────────────────────────────────────────────────

def test_build_system_prompt_contains_school_name():
    prompt = build_system_prompt("Test KG", "Test Tagline")
    assert "Test KG" in prompt
    assert "Test Tagline" in prompt


def test_build_system_prompt_contains_programs():
    prompt = build_system_prompt("S", "T")
    for p in PROGRAMS:
        assert p["name"] in prompt


def test_build_system_prompt_contains_tour_slots():
    prompt = build_system_prompt("S", "T")
    for slot in TOUR_SLOTS:
        assert slot in prompt


def test_school_profile_has_required_keys():
    required = ["name_en", "name_ja", "location_en", "phone", "email"]
    for key in required:
        assert key in SCHOOL, f"Missing key: {key}"


def test_fees_not_empty():
    assert len(FEES) > 0
    for k, v in FEES.items():
        assert v  # no empty values


# ── Model tests ───────────────────────────────────────────────────────────────

def test_lead_defaults():
    lead = Lead(telegram_chat_id=12345)
    assert lead.status == LeadStatus.new
    assert lead.language == Language.en
    assert lead.tour_requested is False
    assert lead.id  # uuid generated


def test_lead_roundtrip_db():
    now = datetime.now(timezone.utc)
    lead = Lead(
        telegram_chat_id=999,
        parent_name="Yuki Tanaka",
        child_name="Hana",
        child_age="3",
        language=Language.ja,
        status=LeadStatus.tour_requested,
        tour_requested=True,
        created_at=now,
        updated_at=now,
    )
    row = lead.to_db_row()
    recovered = Lead.from_db_row(row)
    assert recovered.parent_name == "Yuki Tanaka"
    assert recovered.language == Language.ja
    assert recovered.status == LeadStatus.tour_requested
    assert recovered.tour_requested is True


def test_conversation_message_roundtrip():
    msg = ConversationMessage(lead_id="abc-123", role="user", content="Hello!")
    row = msg.to_db_row()
    recovered = ConversationMessage.from_db_row(row)
    assert recovered.content == "Hello!"
    assert recovered.role == "user"


# ── Agent helper tests ────────────────────────────────────────────────────────

def test_sanitise_lead_updates_maps_status():
    raw = {"lead_status": "tour_requested", "parent_name": "Alice"}
    result = _sanitise_lead_updates(raw)
    assert result["status"] == "tour_requested"
    assert result["parent_name"] == "Alice"
    assert "lead_status" not in result


def test_sanitise_lead_updates_coerces_tour_requested():
    raw = {"tour_requested": True}
    result = _sanitise_lead_updates(raw)
    assert result["tour_requested"] == 1

    raw2 = {"tour_requested": False}
    result2 = _sanitise_lead_updates(raw2)
    assert result2["tour_requested"] == 0


def test_sanitise_lead_updates_drops_unknown_fields():
    raw = {"unknown_field": "value", "parent_name": "Bob"}
    result = _sanitise_lead_updates(raw)
    assert "unknown_field" not in result
    assert result["parent_name"] == "Bob"


def test_sanitise_lead_updates_skips_none_values():
    raw = {"parent_name": "Alice", "parent_email": None}
    result = _sanitise_lead_updates(raw)
    assert result["parent_name"] == "Alice"
    assert "parent_email" not in result


def test_fallback_reply_english():
    lead = Lead(telegram_chat_id=1, language=Language.en)
    reply = _fallback_reply(lead)
    assert "Thank you" in reply


def test_fallback_reply_japanese():
    lead = Lead(telegram_chat_id=1, language=Language.ja)
    reply = _fallback_reply(lead)
    assert "ありがとう" in reply


# ── API route tests ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_admissions_routes_registered():
    from hermes.api.main import create_app
    app = create_app()
    paths = [r.path for r in app.routes]
    assert "/api/admissions/leads" in paths
    assert "/api/admissions/leads/{lead_id}" in paths
    assert "/api/admissions/stats" in paths
    assert "/admissions/webhook" in paths
