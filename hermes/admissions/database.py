"""Database operations for the admissions module."""

from datetime import datetime, timezone
from typing import Any, Optional

from hermes.core.database import get_db
from hermes.admissions.models import Lead, ConversationMessage


# ── Leads ─────────────────────────────────────────────────────────────────────

async def upsert_lead_by_chat_id(chat_id: int, **defaults) -> Lead:
    """Get existing lead for chat_id or create a new one."""
    async with get_db() as conn:
        async with conn.execute(
            "SELECT * FROM admissions_leads WHERE telegram_chat_id = ?", (chat_id,)
        ) as cur:
            row = await cur.fetchone()

    if row:
        return Lead.from_db_row(dict(row))

    lead = Lead(telegram_chat_id=chat_id, **defaults)
    await insert_lead(lead.to_db_row())
    return lead


async def insert_lead(row: dict[str, Any]) -> None:
    async with get_db() as conn:
        cols = ", ".join(row.keys())
        placeholders = ", ".join(f":{k}" for k in row)
        await conn.execute(
            f"INSERT INTO admissions_leads ({cols}) VALUES ({placeholders})", row
        )
        await conn.commit()


async def get_lead(lead_id: str) -> Optional[Lead]:
    async with get_db() as conn:
        async with conn.execute(
            "SELECT * FROM admissions_leads WHERE id = ?", (lead_id,)
        ) as cur:
            row = await cur.fetchone()
            return Lead.from_db_row(dict(row)) if row else None


async def get_lead_by_chat_id(chat_id: int) -> Optional[Lead]:
    async with get_db() as conn:
        async with conn.execute(
            "SELECT * FROM admissions_leads WHERE telegram_chat_id = ?", (chat_id,)
        ) as cur:
            row = await cur.fetchone()
            return Lead.from_db_row(dict(row)) if row else None


async def update_lead(lead_id: str, fields: dict[str, Any]) -> None:
    if not fields:
        return
    fields["updated_at"] = datetime.now(timezone.utc).isoformat()
    set_clause = ", ".join(f"{k} = :{k}" for k in fields)
    fields["_id"] = lead_id
    async with get_db() as conn:
        await conn.execute(
            f"UPDATE admissions_leads SET {set_clause} WHERE id = :_id", fields
        )
        await conn.commit()


async def list_leads(
    limit: int = 100,
    offset: int = 0,
    status: Optional[str] = None,
) -> list[Lead]:
    async with get_db() as conn:
        if status:
            query = (
                "SELECT * FROM admissions_leads WHERE status = ? "
                "ORDER BY created_at DESC LIMIT ? OFFSET ?"
            )
            params = (status, limit, offset)
        else:
            query = (
                "SELECT * FROM admissions_leads "
                "ORDER BY created_at DESC LIMIT ? OFFSET ?"
            )
            params = (limit, offset)
        async with conn.execute(query, params) as cur:
            rows = await cur.fetchall()
            return [Lead.from_db_row(dict(r)) for r in rows]


# ── Conversation messages ─────────────────────────────────────────────────────

async def append_message(lead_id: str, role: str, content: str) -> ConversationMessage:
    msg = ConversationMessage(lead_id=lead_id, role=role, content=content)
    async with get_db() as conn:
        row = msg.to_db_row()
        cols = ", ".join(row.keys())
        placeholders = ", ".join(f":{k}" for k in row)
        await conn.execute(
            f"INSERT INTO admissions_messages ({cols}) VALUES ({placeholders})", row
        )
        await conn.commit()
    return msg


async def get_conversation(lead_id: str, limit: int = 40) -> list[ConversationMessage]:
    """Return last `limit` messages for a lead, oldest first."""
    async with get_db() as conn:
        async with conn.execute(
            """
            SELECT * FROM (
                SELECT * FROM admissions_messages
                WHERE lead_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            ) ORDER BY created_at ASC
            """,
            (lead_id, limit),
        ) as cur:
            rows = await cur.fetchall()
            return [ConversationMessage.from_db_row(dict(r)) for r in rows]


async def get_lead_with_conversation(lead_id: str) -> Optional[dict]:
    lead = await get_lead(lead_id)
    if not lead:
        return None
    messages = await get_conversation(lead_id)
    return {
        "lead": lead.model_dump(),
        "messages": [m.model_dump() for m in messages],
    }
