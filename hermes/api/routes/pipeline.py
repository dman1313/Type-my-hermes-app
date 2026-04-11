"""REST endpoints for pipeline run inspection."""

import json
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from hermes.core.database import get_pipeline_run, get_pipeline_run_by_submission

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


class PipelineRunOut(BaseModel):
    id: str
    submission_id: str
    stage: str
    has_transcript: bool
    has_image_analysis: bool
    has_analysis: bool
    has_research: bool
    has_editorial: bool
    has_composition: bool
    has_rendered_html: bool
    has_rendered_eml: bool
    warnings: list[str]
    error_message: Optional[str]
    started_at: str
    completed_at: Optional[str]


def _to_out(row: dict) -> PipelineRunOut:
    return PipelineRunOut(
        id=row["id"],
        submission_id=row["submission_id"],
        stage=row.get("stage", "intake"),
        has_transcript=bool(row.get("transcript_json")),
        has_image_analysis=bool(row.get("image_analysis_json")),
        has_analysis=bool(row.get("analysis_json")),
        has_research=bool(row.get("research_json")),
        has_editorial=bool(row.get("editorial_json")),
        has_composition=bool(row.get("composition_json")),
        has_rendered_html=bool(row.get("rendered_html")),
        has_rendered_eml=bool(row.get("rendered_eml")),
        warnings=json.loads(row.get("warnings_json", "[]")),
        error_message=row.get("error_message"),
        started_at=row["started_at"],
        completed_at=row.get("completed_at"),
    )


@router.get("/{run_id}", response_model=PipelineRunOut)
async def get_run(run_id: str):
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")
    return _to_out(row)


@router.get("/by-submission/{submission_id}", response_model=PipelineRunOut)
async def get_run_by_submission(submission_id: str):
    row = await get_pipeline_run_by_submission(submission_id)
    if not row:
        raise HTTPException(404, "No pipeline run found for this submission")
    return _to_out(row)


@router.get("/{run_id}/image-analysis")
async def get_image_analysis(run_id: str):
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")
    if not row.get("image_analysis_json"):
        raise HTTPException(404, "Image analysis not yet available")
    return json.loads(row["image_analysis_json"])


@router.get("/{run_id}/transcript")
async def get_transcript(run_id: str):
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")
    if not row.get("transcript_json"):
        raise HTTPException(404, "Transcript not yet available")
    return json.loads(row["transcript_json"])


@router.get("/{run_id}/analysis")
async def get_analysis(run_id: str):
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")
    if not row.get("analysis_json"):
        raise HTTPException(404, "Analysis not yet available")
    return json.loads(row["analysis_json"])


@router.get("/{run_id}/research")
async def get_research(run_id: str):
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")
    if not row.get("research_json"):
        raise HTTPException(404, "Research not yet available")
    return json.loads(row["research_json"])


@router.get("/{run_id}/editorial")
async def get_editorial(run_id: str):
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")
    if not row.get("editorial_json"):
        raise HTTPException(404, "Editorial not yet available")
    return json.loads(row["editorial_json"])


@router.get("/{run_id}/composition")
async def get_composition(run_id: str):
    row = await get_pipeline_run(run_id)
    if not row:
        raise HTTPException(404, "Pipeline run not found")
    if not row.get("composition_json"):
        raise HTTPException(404, "Composition not yet available")
    return json.loads(row["composition_json"])
