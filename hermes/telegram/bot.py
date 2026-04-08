"""Telegram intake service.

Receives webhook events from Telegram and:
1. Groups multi-photo media groups into one submission
2. Accepts voice notes, photos, and caption text
3. Parses optional audience / newsletter-type tags from the caption
4. Creates a normalised Submission record
5. Fires the agent pipeline asynchronously
6. Replies with the review URL when the pipeline completes

Audience tag syntax (in the Telegram message caption):
  #parents  #staff  #community  #board  #donors  #prospective
Newsletter type tags:
  #full  #section  #update  #feature
"""

import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from telegram import Update, Voice, PhotoSize
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from hermes.core.config import settings
from hermes.core.database import insert_submission, update_submission_status
from hermes.core.storage import save_bytes
from hermes.models.submission import (
    AudienceType,
    NewsletterType,
    Submission,
    SubmissionStatus,
)

logger = logging.getLogger(__name__)

# ── Tag parsers ───────────────────────────────────────────────────────────────

_AUDIENCE_TAGS: dict[str, AudienceType] = {
    "#parents": AudienceType.parents,
    "#staff": AudienceType.staff,
    "#community": AudienceType.community,
    "#board": AudienceType.board,
    "#donors": AudienceType.donors,
    "#prospective": AudienceType.prospective,
}

_TYPE_TAGS: dict[str, NewsletterType] = {
    "#full": NewsletterType.full,
    "#section": NewsletterType.section,
    "#update": NewsletterType.parent_update,
    "#feature": NewsletterType.feature,
}


def _parse_tags(text: Optional[str]) -> tuple[AudienceType, NewsletterType]:
    audience = AudienceType(settings.default_audience)
    ntype = NewsletterType(settings.default_newsletter_type)
    if not text:
        return audience, ntype
    lower = text.lower()
    for tag, val in _AUDIENCE_TAGS.items():
        if tag in lower:
            audience = val
            break
    for tag, val in _TYPE_TAGS.items():
        if tag in lower:
            ntype = val
            break
    return audience, ntype


def _strip_tags(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    cleaned = re.sub(r"#\w+", "", text).strip()
    return cleaned or None


# ── Pending group accumulator ─────────────────────────────────────────────────
# Telegram sends each photo in a media group as a separate message.
# We collect them for a short window before creating the submission.

_pending: dict[str, dict] = {}  # media_group_id → partial submission data


async def _flush_pending(media_group_id: str, app: Application) -> None:
    """Called after a short delay to finalise a media-group submission."""
    await asyncio.sleep(2.0)  # wait for all photos in the group to arrive
    group = _pending.pop(media_group_id, None)
    if not group:
        return
    await _create_submission(group, app)


async def _create_submission(data: dict, app: Application) -> None:
    """Persist submission and kick off the pipeline."""
    from hermes.pipeline.runner import run_pipeline  # lazy import to avoid cycles

    now = datetime.now(timezone.utc)
    submission = Submission(
        telegram_chat_id=data["chat_id"],
        telegram_user_id=data.get("user_id"),
        telegram_username=data.get("username"),
        message_ids=data.get("message_ids", []),
        voice_note_path=data.get("voice_note_path"),
        photo_paths=data.get("photo_paths", []),
        caption_text=data.get("caption_text"),
        target_audience=data["audience"],
        newsletter_type=data["ntype"],
        status=SubmissionStatus.pending,
        created_at=now,
        updated_at=now,
    )

    await insert_submission(submission.to_db_row())
    logger.info("Submission created: %s", submission.id)

    # Acknowledge immediately
    try:
        await app.bot.send_message(
            chat_id=data["chat_id"],
            text=(
                f"Got it! I'm working on your newsletter draft.\n"
                f"Submission ID: `{submission.id}`\n\n"
                f"I'll send you a preview link when it's ready."
            ),
            parse_mode="Markdown",
        )
    except Exception as exc:
        logger.warning("Failed to send ack: %s", exc)

    # Run pipeline in background
    asyncio.create_task(
        _run_and_notify(submission, app)
    )


async def _run_and_notify(submission: Submission, app: Application) -> None:
    from hermes.pipeline.runner import run_pipeline

    try:
        run_result = await run_pipeline(submission)
        review_url = f"{settings.app_base_url}/review/{run_result.id}"
        await app.bot.send_message(
            chat_id=submission.telegram_chat_id,
            text=(
                f"Your newsletter draft is ready for review!\n\n"
                f"[Open preview]({review_url})\n\n"
                f"Submission: `{submission.id}`"
            ),
            parse_mode="Markdown",
        )
    except Exception as exc:
        logger.error("Pipeline failed for %s: %s", submission.id, exc, exc_info=True)
        try:
            await app.bot.send_message(
                chat_id=submission.telegram_chat_id,
                text=(
                    f"Sorry, something went wrong processing your submission.\n"
                    f"Error: {exc}\n"
                    f"Submission ID: `{submission.id}`"
                ),
                parse_mode="Markdown",
            )
        except Exception:
            pass


# ── Handlers ──────────────────────────────────────────────────────────────────

async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        f"👋 Hello! I'm the *{settings.school_name} Newsletter Bot*.\n\n"
        "Send me:\n"
        "• A *voice note* describing the story\n"
        "• *Photos* from the event\n"
        "• An optional caption with audience tags:\n"
        "  `#parents` `#staff` `#community` `#board`\n"
        "  `#full` `#section` `#update` `#feature`\n\n"
        "I'll produce a ready-to-review newsletter draft.",
        parse_mode="Markdown",
    )


async def voice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    voice: Voice = msg.voice
    chat_id = msg.chat_id
    user = msg.from_user

    caption = msg.caption or ""
    audience, ntype = _parse_tags(caption)
    clean_caption = _strip_tags(caption)

    # Download voice note
    file = await voice.get_file()
    audio_bytes = await file.download_as_bytearray()
    filename = f"voice_{msg.message_id}.ogg"

    from uuid import uuid4
    temp_sub_id = str(uuid4())
    saved_path = await save_bytes(temp_sub_id, filename, bytes(audio_bytes))

    data = {
        "chat_id": chat_id,
        "user_id": user.id if user else None,
        "username": user.username if user else None,
        "message_ids": [msg.message_id],
        "voice_note_path": str(saved_path),
        "photo_paths": [],
        "caption_text": clean_caption,
        "audience": audience,
        "ntype": ntype,
        "_temp_sub_id": temp_sub_id,
    }

    # Check if there are pending photos in context
    pending_key = f"voice_{chat_id}"
    context.bot_data[pending_key] = data

    # Small delay to allow any accompanying photos
    asyncio.create_task(_flush_voice_group(pending_key, context, update.get_bot()))


async def _flush_voice_group(key: str, context: ContextTypes.DEFAULT_TYPE, bot) -> None:
    await asyncio.sleep(2.0)
    data = context.bot_data.pop(key, None)
    if data:
        from telegram.ext import Application
        app_obj = context.application
        await _create_submission(data, app_obj)


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    chat_id = msg.chat_id
    user = msg.from_user
    media_group_id = msg.media_group_id

    # Get the best (largest) photo size
    photo: PhotoSize = msg.photo[-1]
    file = await photo.get_file()
    photo_bytes = await file.download_as_bytearray()
    filename = f"photo_{msg.message_id}_{photo.file_unique_id}.jpg"

    caption = msg.caption or ""
    audience, ntype = _parse_tags(caption)
    clean_caption = _strip_tags(caption)

    if media_group_id:
        # Part of a multi-photo group
        if media_group_id not in _pending:
            _pending[media_group_id] = {
                "chat_id": chat_id,
                "user_id": user.id if user else None,
                "username": user.username if user else None,
                "message_ids": [],
                "voice_note_path": None,
                "photo_paths": [],
                "caption_text": clean_caption,
                "audience": audience,
                "ntype": ntype,
                "_temp_sub_id": None,
            }
            # Schedule flush
            asyncio.create_task(_flush_pending(media_group_id, context.application))

        group = _pending[media_group_id]

        # Ensure temp_sub_id is set for storage path
        if group["_temp_sub_id"] is None:
            from uuid import uuid4
            group["_temp_sub_id"] = str(uuid4())

        saved_path = await save_bytes(
            group["_temp_sub_id"], filename, bytes(photo_bytes)
        )
        group["photo_paths"].append(str(saved_path))
        group["message_ids"].append(msg.message_id)
        if clean_caption and not group["caption_text"]:
            group["caption_text"] = clean_caption
    else:
        # Single photo message
        from uuid import uuid4
        temp_id = str(uuid4())
        saved_path = await save_bytes(temp_id, filename, bytes(photo_bytes))
        data = {
            "chat_id": chat_id,
            "user_id": user.id if user else None,
            "username": user.username if user else None,
            "message_ids": [msg.message_id],
            "voice_note_path": None,
            "photo_paths": [str(saved_path)],
            "caption_text": clean_caption,
            "audience": audience,
            "ntype": ntype,
            "_temp_sub_id": temp_id,
        }
        await _create_submission(data, context.application)


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle plain text messages as caption-only submissions."""
    msg = update.message
    text = msg.text or ""
    if text.startswith("/"):
        return

    audience, ntype = _parse_tags(text)
    clean_text = _strip_tags(text)

    data = {
        "chat_id": msg.chat_id,
        "user_id": msg.from_user.id if msg.from_user else None,
        "username": msg.from_user.username if msg.from_user else None,
        "message_ids": [msg.message_id],
        "voice_note_path": None,
        "photo_paths": [],
        "caption_text": clean_text,
        "audience": audience,
        "ntype": ntype,
        "_temp_sub_id": None,
    }
    from uuid import uuid4
    data["_temp_sub_id"] = str(uuid4())
    await _create_submission(data, context.application)


# ── Bot factory ────────────────────────────────────────────────────────────────

def build_application() -> Application:
    app = (
        Application.builder()
        .token(settings.telegram_bot_token)
        .build()
    )
    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(MessageHandler(filters.VOICE, voice_handler))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler)
    )
    return app
