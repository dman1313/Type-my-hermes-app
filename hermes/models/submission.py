"""Submission domain models."""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class AudienceType(str, Enum):
    parents = "parents"
    staff = "staff"
    community = "community"
    board = "board"
    donors = "donors"
    prospective = "prospective"


class NewsletterType(str, Enum):
    full = "full"
    section = "section"
    parent_update = "parent_update"
    feature = "feature"


class SubmissionStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    review = "review"
    approved = "approved"
    failed = "failed"


class Submission(BaseModel):
    """Normalised intake record created from a Telegram conversation."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    telegram_chat_id: int
    telegram_user_id: Optional[int] = None
    telegram_username: Optional[str] = None
    message_ids: list[int] = Field(default_factory=list)
    voice_note_path: Optional[str] = None      # relative path from media_dir
    photo_paths: list[str] = Field(default_factory=list)
    caption_text: Optional[str] = None
    target_audience: AudienceType = AudienceType.parents
    newsletter_type: NewsletterType = NewsletterType.section
    status: SubmissionStatus = SubmissionStatus.pending
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def to_db_row(self) -> dict:
        import json
        return {
            "id": self.id,
            "telegram_chat_id": self.telegram_chat_id,
            "telegram_user_id": self.telegram_user_id,
            "telegram_username": self.telegram_username,
            "message_ids": json.dumps(self.message_ids),
            "voice_note_path": self.voice_note_path,
            "photo_paths": json.dumps(self.photo_paths),
            "caption_text": self.caption_text,
            "target_audience": self.target_audience.value,
            "newsletter_type": self.newsletter_type.value,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_db_row(cls, row: dict) -> "Submission":
        import json
        return cls(
            id=row["id"],
            telegram_chat_id=row["telegram_chat_id"],
            telegram_user_id=row.get("telegram_user_id"),
            telegram_username=row.get("telegram_username"),
            message_ids=json.loads(row.get("message_ids", "[]")),
            voice_note_path=row.get("voice_note_path"),
            photo_paths=json.loads(row.get("photo_paths", "[]")),
            caption_text=row.get("caption_text"),
            target_audience=AudienceType(row.get("target_audience", "parents")),
            newsletter_type=NewsletterType(row.get("newsletter_type", "section")),
            status=SubmissionStatus(row.get("status", "pending")),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
