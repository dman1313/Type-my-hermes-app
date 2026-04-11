"""Multi-audience batch runner.

Given an existing pipeline run that has completed transcription, image analysis,
content extraction, and research, fans out the editorial + composition +
rendering stages in parallel across multiple target audiences.

Returns a dict mapping audience name → (run_id, html, eml).
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from hermes.agents.composition import CompositionAgent
from hermes.agents.editorial import EditorialAgent
from hermes.core.database import insert_pipeline_run, update_pipeline_run
from hermes.models.pipeline import (
    ContentAnalysis,
    ImageAnalysisResult,
    PipelineRun,
    PipelineStage,
    ResearchPack,
    TranscriptResult,
)
from hermes.models.submission import AudienceType, Submission
from hermes.rendering.eml_renderer import EMLRenderer
from hermes.rendering.html_renderer import HTMLRenderer

logger = logging.getLogger(__name__)

ALL_AUDIENCES = [a.value for a in AudienceType]


async def run_batch(
    base_run: PipelineRun,
    submission: Submission,
    audiences: list[str],
) -> dict[str, dict]:
    """Fan out editorial→composition→rendering for each requested audience.

    Returns:
        {audience: {"run_id": str, "html": str, "eml": str, "title": str}}
    """
    if not base_run.transcript or not base_run.analysis or not base_run.research:
        raise ValueError(
            "Base pipeline run must have completed at least through the research stage "
            "before batch generation can proceed."
        )

    tasks = [
        _run_audience(base_run, submission, aud)
        for aud in audiences
        if aud in ALL_AUDIENCES
    ]
    results_list = await asyncio.gather(*tasks, return_exceptions=True)

    output: dict[str, dict] = {}
    for aud, result in zip(audiences, results_list):
        if isinstance(result, Exception):
            logger.error("Batch failed for audience %s: %s", aud, result)
            output[aud] = {"error": str(result)}
        else:
            output[aud] = result

    return output


async def _run_audience(
    base_run: PipelineRun,
    submission: Submission,
    audience: str,
) -> dict:
    """Run editorial + composition + rendering for one audience."""
    logger.info("Batch: starting audience=%s for submission=%s", audience, submission.id)

    # Construct a temporary submission with the overridden audience
    from copy import copy
    from dataclasses import replace as dc_replace

    audience_sub = Submission(
        **{
            **submission.model_dump(),
            "target_audience": AudienceType(audience),
            "id": submission.id,  # keep the same id for storage
        }
    )

    # Override detected_audience in a shallow copy of the analysis
    analysis_copy = base_run.analysis.model_copy(
        update={"detected_audience": audience}
    )

    editorial = await EditorialAgent().run(
        base_run.transcript,
        analysis_copy,
        base_run.research,
        audience_sub,
        image_analysis=base_run.image_analysis,
    )

    composition = await CompositionAgent().run(
        editorial,
        analysis_copy,
        audience_sub,
        image_analysis=base_run.image_analysis,
    )

    html = HTMLRenderer().render(composition, submission.id)
    eml = EMLRenderer().render(composition, html, submission.id)

    # Persist as a separate pipeline run record tagged with audience
    run_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()
    row = {
        "id": run_id,
        "submission_id": submission.id,
        "stage": PipelineStage.review.value,
        "transcript_json": base_run.transcript.model_dump_json(),
        "image_analysis_json": base_run.image_analysis.model_dump_json() if base_run.image_analysis else None,
        "analysis_json": analysis_copy.model_dump_json(),
        "research_json": base_run.research.model_dump_json(),
        "editorial_json": editorial.model_dump_json(),
        "composition_json": composition.model_dump_json(),
        "rendered_html": html,
        "rendered_eml": eml,
        "rendered_text": composition.plain_text_fallback,
        "warnings_json": json.dumps(composition.warnings),
        "error_message": None,
        "started_at": now,
        "completed_at": now,
    }
    await insert_pipeline_run(row)

    logger.info("Batch: completed audience=%s run_id=%s", audience, run_id)
    return {
        "run_id": run_id,
        "audience": audience,
        "title": editorial.chosen_title,
        "html": html,
        "eml": eml,
        "review_url": f"/review/{run_id}",
    }
