"""Async SQLite persistence layer.

Schema
------
submissions   — one row per Telegram intake event
pipeline_runs — tracks stage-by-stage progress for each submission
"""

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Optional

import aiosqlite

from hermes.core.config import settings

logger = logging.getLogger(__name__)

# ── DDL ───────────────────────────────────────────────────────────────────────

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS submissions (
    id                  TEXT PRIMARY KEY,
    telegram_chat_id    INTEGER NOT NULL,
    telegram_user_id    INTEGER,
    telegram_username   TEXT,
    message_ids         TEXT NOT NULL DEFAULT '[]',   -- JSON array
    voice_note_path     TEXT,
    photo_paths         TEXT NOT NULL DEFAULT '[]',   -- JSON array
    caption_text        TEXT,
    target_audience     TEXT NOT NULL DEFAULT 'parents',
    newsletter_type     TEXT NOT NULL DEFAULT 'section',
    status              TEXT NOT NULL DEFAULT 'pending',
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id                   TEXT PRIMARY KEY,
    submission_id        TEXT NOT NULL REFERENCES submissions(id),
    stage                TEXT NOT NULL DEFAULT 'intake',
    transcript_json      TEXT,
    image_analysis_json  TEXT,
    analysis_json        TEXT,
    research_json        TEXT,
    editorial_json       TEXT,
    composition_json     TEXT,
    rendered_html        TEXT,
    rendered_eml         TEXT,
    rendered_text        TEXT,
    warnings_json        TEXT NOT NULL DEFAULT '[]',
    error_message        TEXT,
    started_at           TEXT NOT NULL,
    completed_at         TEXT
);

CREATE INDEX IF NOT EXISTS idx_pipeline_submission
    ON pipeline_runs(submission_id);
CREATE INDEX IF NOT EXISTS idx_submissions_status
    ON submissions(status);

-- ── Admissions / marketing bot ────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS admissions_leads (
    id                   TEXT PRIMARY KEY,
    telegram_chat_id     INTEGER NOT NULL UNIQUE,
    telegram_user_id     INTEGER,
    telegram_username    TEXT,
    language             TEXT NOT NULL DEFAULT 'en',
    status               TEXT NOT NULL DEFAULT 'new',
    parent_name          TEXT,
    child_name           TEXT,
    child_age            TEXT,
    child_dob            TEXT,
    parent_email         TEXT,
    parent_phone         TEXT,
    preferred_tour_date  TEXT,
    tour_requested       INTEGER NOT NULL DEFAULT 0,
    notes                TEXT,
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_admissions_leads_status
    ON admissions_leads(status);
CREATE INDEX IF NOT EXISTS idx_admissions_leads_chat
    ON admissions_leads(telegram_chat_id);

CREATE TABLE IF NOT EXISTS admissions_messages (
    id           TEXT PRIMARY KEY,
    lead_id      TEXT NOT NULL REFERENCES admissions_leads(id),
    role         TEXT NOT NULL,
    content      TEXT NOT NULL,
    created_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_admissions_messages_lead
    ON admissions_messages(lead_id);
"""


async def init_db() -> None:
    """Create tables and ensure the db directory exists."""
    db_file = settings.db_path
    db_file.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(db_file) as conn:
        await conn.executescript(SCHEMA_SQL)
        await conn.commit()
    logger.info("Database initialised at %s", db_file)


# ── Connection helper ─────────────────────────────────────────────────────────

@asynccontextmanager
async def get_db() -> AsyncIterator[aiosqlite.Connection]:
    db_file = settings.db_path
    async with aiosqlite.connect(db_file) as conn:
        conn.row_factory = aiosqlite.Row
        yield conn


# ── Submissions CRUD ──────────────────────────────────────────────────────────

async def insert_submission(row: dict[str, Any]) -> None:
    async with get_db() as conn:
        placeholders = ", ".join(f":{k}" for k in row)
        cols = ", ".join(row.keys())
        await conn.execute(
            f"INSERT INTO submissions ({cols}) VALUES ({placeholders})", row
        )
        await conn.commit()


async def get_submission(submission_id: str) -> Optional[dict[str, Any]]:
    async with get_db() as conn:
        async with conn.execute(
            "SELECT * FROM submissions WHERE id = ?", (submission_id,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def update_submission_status(submission_id: str, status: str, updated_at: str) -> None:
    async with get_db() as conn:
        await conn.execute(
            "UPDATE submissions SET status = ?, updated_at = ? WHERE id = ?",
            (status, updated_at, submission_id),
        )
        await conn.commit()


async def list_submissions(limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    async with get_db() as conn:
        async with conn.execute(
            "SELECT * FROM submissions ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ) as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]


# ── Pipeline runs CRUD ────────────────────────────────────────────────────────

async def insert_pipeline_run(row: dict[str, Any]) -> None:
    async with get_db() as conn:
        placeholders = ", ".join(f":{k}" for k in row)
        cols = ", ".join(row.keys())
        await conn.execute(
            f"INSERT INTO pipeline_runs ({cols}) VALUES ({placeholders})", row
        )
        await conn.commit()


async def get_pipeline_run(run_id: str) -> Optional[dict[str, Any]]:
    async with get_db() as conn:
        async with conn.execute(
            "SELECT * FROM pipeline_runs WHERE id = ?", (run_id,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_pipeline_run_by_submission(submission_id: str) -> Optional[dict[str, Any]]:
    async with get_db() as conn:
        async with conn.execute(
            "SELECT * FROM pipeline_runs WHERE submission_id = ? ORDER BY started_at DESC LIMIT 1",
            (submission_id,),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def update_pipeline_run(run_id: str, fields: dict[str, Any]) -> None:
    if not fields:
        return
    set_clause = ", ".join(f"{k} = :{k}" for k in fields)
    fields["_id"] = run_id
    async with get_db() as conn:
        await conn.execute(
            f"UPDATE pipeline_runs SET {set_clause} WHERE id = :_id", fields
        )
        await conn.commit()


def _json(val: Any) -> str:
    return json.dumps(val)
