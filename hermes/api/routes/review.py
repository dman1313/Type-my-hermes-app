"""Human review interface routes.

GET  /review/{run_id}          → serve the interactive review HTML page
GET  /review/{run_id}/html     → download the rendered HTML newsletter
GET  /review/{run_id}/eml      → download the .eml file
GET  /review/{run_id}/text     → download plain text fallback
POST /review/{run_id}/approve  → mark submission as approved
POST /review/{run_id}/update-title → override the newsletter title
"""

import json
import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from hermes.core.database import (
    get_pipeline_run,
    get_submission,
    update_pipeline_run,
    update_submission_status,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/review", tags=["review"])

_STATIC_DIR = Path(__file__).parent.parent / "static"


@router.get("/{run_id}", response_class=HTMLResponse)
async def review_page(run_id: str, request: Request):
    """Serve the human review single-page interface."""
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")

    html_path = _STATIC_DIR / "review.html"
    content = html_path.read_text(encoding="utf-8")
    # Inject the run_id so the JS knows what to load
    content = content.replace("__RUN_ID__", run_id)
    return HTMLResponse(content=content)


@router.get("/{run_id}/html")
async def download_html(run_id: str):
    row = await get_pipeline_run(run_id)
    if not row or not row.get("rendered_html"):
        raise HTTPException(404, "Rendered HTML not available")

    return Response(
        content=row["rendered_html"],
        media_type="text/html",
        headers={"Content-Disposition": f'attachment; filename="newsletter_{run_id[:8]}.html"'},
    )


@router.get("/{run_id}/preview-html", response_class=HTMLResponse)
async def preview_html(run_id: str):
    """Serve the rendered HTML inline (for iframe preview)."""
    row = await get_pipeline_run(run_id)
    if not row or not row.get("rendered_html"):
        raise HTTPException(404, "Rendered HTML not available")
    return HTMLResponse(content=row["rendered_html"])


@router.get("/{run_id}/eml")
async def download_eml(run_id: str):
    row = await get_pipeline_run(run_id)
    if not row or not row.get("rendered_eml"):
        raise HTTPException(404, "EML not available")

    return Response(
        content=row["rendered_eml"],
        media_type="message/rfc822",
        headers={"Content-Disposition": f'attachment; filename="newsletter_{run_id[:8]}.eml"'},
    )


@router.get("/{run_id}/text")
async def download_text(run_id: str):
    row = await get_pipeline_run(run_id)
    if not row or not row.get("rendered_text"):
        raise HTTPException(404, "Plain text not available")

    return Response(
        content=row["rendered_text"],
        media_type="text/plain",
        headers={"Content-Disposition": f'attachment; filename="newsletter_{run_id[:8]}.txt"'},
    )


@router.get("/{run_id}/data")
async def review_data(run_id: str):
    """Return all review data as JSON for the frontend."""
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")

    sub_row = await get_submission(row["submission_id"])

    def _parse(key: str):
        raw = row.get(key)
        return json.loads(raw) if raw else None

    return {
        "run_id": run_id,
        "submission_id": row["submission_id"],
        "stage": row.get("stage"),
        "warnings": json.loads(row.get("warnings_json", "[]")),
        "error_message": row.get("error_message"),
        "started_at": row.get("started_at"),
        "completed_at": row.get("completed_at"),
        "has_html": bool(row.get("rendered_html")),
        "has_eml": bool(row.get("rendered_eml")),
        "transcript": _parse("transcript_json"),
        "image_analysis": _parse("image_analysis_json"),
        "analysis": _parse("analysis_json"),
        "research": _parse("research_json"),
        "editorial": _parse("editorial_json"),
        "composition": _parse("composition_json"),
        "submission": {
            "audience": sub_row.get("target_audience") if sub_row else None,
            "newsletter_type": sub_row.get("newsletter_type") if sub_row else None,
            "caption_text": sub_row.get("caption_text") if sub_row else None,
            "photo_count": len(json.loads(sub_row.get("photo_paths", "[]"))) if sub_row else 0,
        } if sub_row else None,
    }


class ApproveRequest(BaseModel):
    notes: Optional[str] = None


@router.post("/{run_id}/approve")
async def approve(run_id: str, body: ApproveRequest):
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")

    from datetime import datetime, timezone
    await update_submission_status(
        row["submission_id"],
        "approved",
        datetime.now(timezone.utc).isoformat(),
    )
    return {"status": "approved", "run_id": run_id}


class TitleUpdateRequest(BaseModel):
    title: str
    subtitle: Optional[str] = None


@router.post("/{run_id}/update-title")
async def update_title(run_id: str, body: TitleUpdateRequest):
    """Override title/subtitle and re-render the HTML."""
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")
    if not row.get("composition_json"):
        raise HTTPException(400, "Composition not available — pipeline may not be complete")

    from hermes.models.pipeline import NewsletterComposition
    from hermes.rendering.html_renderer import HTMLRenderer
    from hermes.rendering.eml_renderer import EMLRenderer

    composition = NewsletterComposition.model_validate_json(row["composition_json"])
    composition.metadata.title = body.title
    if body.subtitle:
        composition.metadata.subtitle = body.subtitle

    # Update hero block heading too
    for block in composition.blocks:
        if block.type == "hero":
            block.heading = body.title
            break

    renderer = HTMLRenderer()
    new_html = renderer.render(composition, row["submission_id"])
    sub_row = await get_submission(row["submission_id"])
    eml_renderer = EMLRenderer()
    new_eml = eml_renderer.render(composition, new_html, row["submission_id"])

    await update_pipeline_run(run_id, {
        "composition_json": composition.model_dump_json(),
        "rendered_html": new_html,
        "rendered_eml": new_eml,
    })

    return {"status": "updated", "title": body.title}
