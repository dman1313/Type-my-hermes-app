"""Telegram message parsing utilities.

Kept separate from bot.py so they can be imported and tested
without pulling in the full python-telegram-bot dependency chain.
"""

import re
from typing import Optional

from hermes.core.config import settings
from hermes.models.submission import AudienceType, NewsletterType

# ── Audience / type tag tables ─────────────────────────────────────────────────

AUDIENCE_TAGS: dict[str, AudienceType] = {
    "#parents": AudienceType.parents,
    "#staff": AudienceType.staff,
    "#community": AudienceType.community,
    "#board": AudienceType.board,
    "#donors": AudienceType.donors,
    "#prospective": AudienceType.prospective,
}

TYPE_TAGS: dict[str, NewsletterType] = {
    "#full": NewsletterType.full,
    "#section": NewsletterType.section,
    "#update": NewsletterType.parent_update,
    "#feature": NewsletterType.feature,
}


def parse_tags(text: Optional[str]) -> tuple[AudienceType, NewsletterType]:
    """Extract audience and newsletter-type tags from a Telegram caption."""
    audience = AudienceType(settings.default_audience)
    ntype = NewsletterType(settings.default_newsletter_type)
    if not text:
        return audience, ntype
    lower = text.lower()
    for tag, val in AUDIENCE_TAGS.items():
        if tag in lower:
            audience = val
            break
    for tag, val in TYPE_TAGS.items():
        if tag in lower:
            ntype = val
            break
    return audience, ntype


def strip_tags(text: Optional[str]) -> Optional[str]:
    """Remove hashtag tokens from a caption, returning clean prose."""
    if not text:
        return None
    cleaned = re.sub(r"#\w+", "", text).strip()
    return cleaned or None
