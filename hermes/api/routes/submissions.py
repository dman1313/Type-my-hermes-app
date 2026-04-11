"""REST endpoints for submission management."""

import json
from typing import Optional

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel

from hermes.core.database import (
    get_pipeline_run_by_submission,
    get_submission,
    insert_submission,
    list_submissions,
    update_submission_status,
)
from hermes.core.storage import save_bytes
from hermes.models.submission import (
    AudienceType,
    NewsletterType,
    Submission,
    SubmissionStatus,
)

router = APIRouter(prefix="/submissions", tags=["submissions"])


class SubmissionOut(BaseModel):
    id: str
    status: str
    target_audience: str
    newsletter_type: str
    has_voice_note: bool
    photo_count: int
    caption_text: Optional[str]
    created_at: str
    updated_at: str


def _to_out(row: dict) -> SubmissionOut:
    return SubmissionOut(
        id=row["id"],
        status=row["status"],
        target_audience=row["target_audience"],
        newsletter_type=row["newsletter_type"],
        has_voice_note=bool(row.get("voice_note_path")),
        photo_count=len(json.loads(row.get("photo_paths", "[]"))),
        caption_text=row.get("caption_text"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.get("/", response_model=list[SubmissionOut])
async def list_all(limit: int = 20, offset: int = 0):
    rows = await list_submissions(limit=limit, offset=offset)
    return [_to_out(r) for r in rows]


@router.get("/{submission_id}", response_model=SubmissionOut)
async def get_one(submission_id: str):
    row = await get_submission(submission_id)
    if not row:
        raise HTTPException(404, "Submission not found")
    return _to_out(row)


@router.post("/", response_model=SubmissionOut, status_code=201)
async def create_manual(
    audience: str = Form(default="parents"),
    newsletter_type: str = Form(default="section"),
    caption: Optional[str] = Form(default=None),
    voice_note: Optional[UploadFile] = File(default=None),
    photos: list[UploadFile] = File(default=[]),
):
    """Create a submission via HTTP multipart (for testing / web intake)."""
    from datetime import datetime, timezone
    from uuid import uuid4

    sub_id = str(uuid4())
    voice_path = None
    photo_paths = []

    if voice_note:
        data = await voice_note.read()
        saved = await save_bytes(sub_id, voice_note.filename or "voice.ogg", data)
        voice_path = str(saved)

    for idx, photo in enumerate(photos):
        data = await photo.read()
        saved = await save_bytes(sub_id, f"photo_{idx}_{photo.filename}", data)
        photo_paths.append(str(saved))

    now = datetime.now(timezone.utc)
    submission = Submission(
        id=sub_id,
        telegram_chat_id=0,
        voice_note_path=voice_path,
        photo_paths=photo_paths,
        caption_text=caption,
        target_audience=AudienceType(audience),
        newsletter_type=NewsletterType(newsletter_type),
        created_at=now,
        updated_at=now,
    )
    await insert_submission(submission.to_db_row())
    row = await get_submission(sub_id)
    return _to_out(row)


@router.post("/{submission_id}/run", status_code=202)
async def trigger_pipeline(submission_id: str):
    """Manually trigger the agent pipeline for a submission."""
    import asyncio
    from hermes.core.database import get_submission as _get
    from hermes.models.submission import Submission as Sub
    from hermes.pipeline.runner import run_pipeline

    row = await _get(submission_id)
    if not row:
        raise HTTPException(404, "Submission not found")

    sub = Sub.from_db_row(row)

    async def _bg():
        try:
            await run_pipeline(sub)
        except Exception:
            pass  # already logged in runner

    asyncio.create_task(_bg())
    return {"message": "Pipeline started", "submission_id": submission_id}


class BatchRequest(BaseModel):
    audiences: list[str]


@router.post("/{submission_id}/batch", status_code=202)
async def batch_generate(submission_id: str, body: BatchRequest):
    """Generate newsletter variants for multiple audiences in parallel.

    Requires the base pipeline to have completed at least through the
    research stage. Returns run IDs and review URLs for each variant.
    """
    import asyncio
    from hermes.core.database import get_pipeline_run_by_submission
    from hermes.models.submission import Submission as Sub
    from hermes.models.pipeline import PipelineRun as Run
    from hermes.pipeline.batch import run_batch, ALL_AUDIENCES

    row = await get_submission(submission_id)
    if not row:
        raise HTTPException(404, "Submission not found")

    run_row = await get_pipeline_run_by_submission(submission_id)
    if not run_row:
        raise HTTPException(400, "No pipeline run found — run the pipeline first")

    invalid = [a for a in body.audiences if a not in ALL_AUDIENCES]
    if invalid:
        raise HTTPException(422, f"Unknown audiences: {invalid}. Valid: {ALL_AUDIENCES}")

    sub = Sub.from_db_row(row)
    base_run = Run.from_db_row(run_row)

    if not base_run.research:
        raise HTTPException(
            400,
            f"Pipeline is at stage '{base_run.stage.value}' — must reach 'research' before batching."
        )

    results = await run_batch(base_run, sub, body.audiences)
    return {
        "submission_id": submission_id,
        "variants": results,
    }
