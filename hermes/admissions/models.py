"""Pydantic models for admissions leads and conversation history."""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class LeadStatus(str, Enum):
    new = "new"
    engaged = "engaged"
    tour_requested = "tour_requested"
    tour_completed = "tour_completed"
    applied = "applied"
    enrolled = "enrolled"
    cold = "cold"


class Language(str, Enum):
    en = "en"
    ja = "ja"
    other = "other"


class Lead(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    telegram_chat_id: int
    telegram_user_id: Optional[int] = None
    telegram_username: Optional[str] = None
    language: Language = Language.en
    status: LeadStatus = LeadStatus.new
    parent_name: Optional[str] = None
    child_name: Optional[str] = None
    child_age: Optional[str] = None
    child_dob: Optional[str] = None
    parent_email: Optional[str] = None
    parent_phone: Optional[str] = None
    preferred_tour_date: Optional[str] = None
    tour_requested: bool = False
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def to_db_row(self) -> dict:
        return {
            "id": self.id,
            "telegram_chat_id": self.telegram_chat_id,
            "telegram_user_id": self.telegram_user_id,
            "telegram_username": self.telegram_username,
            "language": self.language.value,
            "status": self.status.value,
            "parent_name": self.parent_name,
            "child_name": self.child_name,
            "child_age": self.child_age,
            "child_dob": self.child_dob,
            "parent_email": self.parent_email,
            "parent_phone": self.parent_phone,
            "preferred_tour_date": self.preferred_tour_date,
            "tour_requested": int(self.tour_requested),
            "notes": self.notes,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_db_row(cls, row: dict) -> "Lead":
        return cls(
            id=row["id"],
            telegram_chat_id=row["telegram_chat_id"],
            telegram_user_id=row.get("telegram_user_id"),
            telegram_username=row.get("telegram_username"),
            language=Language(row.get("language", "en")),
            status=LeadStatus(row.get("status", "new")),
            parent_name=row.get("parent_name"),
            child_name=row.get("child_name"),
            child_age=row.get("child_age"),
            child_dob=row.get("child_dob"),
            parent_email=row.get("parent_email"),
            parent_phone=row.get("parent_phone"),
            preferred_tour_date=row.get("preferred_tour_date"),
            tour_requested=bool(row.get("tour_requested", 0)),
            notes=row.get("notes"),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )


class ConversationMessage(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    lead_id: str
    role: str  # "user" | "assistant"
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def to_db_row(self) -> dict:
        return {
            "id": self.id,
            "lead_id": self.lead_id,
            "role": self.role,
            "content": self.content,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_db_row(cls, row: dict) -> "ConversationMessage":
        return cls(
            id=row["id"],
            lead_id=row["lead_id"],
            role=row["role"],
            content=row["content"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )
