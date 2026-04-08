"""Pipeline orchestrator.

Runs all agent stages sequentially, persisting progress after each stage so
a failure can be inspected and the run potentially resumed.
"""

import logging
from datetime import datetime, timezone

from hermes.agents.composition import CompositionAgent
from hermes.agents.content_extraction import ContentExtractionAgent
from hermes.agents.editorial import EditorialAgent
from hermes.agents.research import ResearchAgent
from hermes.agents.transcription import TranscriptionAgent
from hermes.core.database import (
    insert_pipeline_run,
    update_pipeline_run,
    update_submission_status,
)
from hermes.models.pipeline import PipelineRun, PipelineStage
from hermes.models.submission import Submission, SubmissionStatus
from hermes.rendering.eml_renderer import EMLRenderer
from hermes.rendering.html_renderer import HTMLRenderer

logger = logging.getLogger(__name__)


async def run_pipeline(submission: Submission) -> PipelineRun:
    """Execute the full agent pipeline for a submission."""

    run = PipelineRun(submission_id=submission.id)
    await insert_pipeline_run(run.to_db_row())

    await _set_status(submission.id, SubmissionStatus.processing, run.id, PipelineStage.transcription)

    try:
        # ── Stage 2: Transcription ────────────────────────────────────────
        if submission.voice_note_path:
            logger.info("[%s] Stage: transcription", submission.id)
            run.transcript = await TranscriptionAgent().run(submission.voice_note_path)
            run.stage = PipelineStage.content_extraction
            await _save(run, {"stage": run.stage.value, "transcript_json": run.transcript.model_dump_json()})
        else:
            # Text-only or photo-only: synthesise a minimal transcript stub
            from hermes.models.pipeline import TranscriptResult, TranscriptSegment
            text = submission.caption_text or "No voice note provided."
            run.transcript = TranscriptResult(
                text=text,
                confidence=1.0,
                segments=[TranscriptSegment(index=0, text=text)],
                word_count=len(text.split()),
            )
            run.stage = PipelineStage.content_extraction
            await _save(run, {"stage": run.stage.value, "transcript_json": run.transcript.model_dump_json()})

        # ── Stage 3: Content extraction ───────────────────────────────────
        logger.info("[%s] Stage: content_extraction", submission.id)
        run.analysis = await ContentExtractionAgent().run(run.transcript, submission)
        run.stage = PipelineStage.research
        await _save(run, {"stage": run.stage.value, "analysis_json": run.analysis.model_dump_json()})

        # ── Stage 4: Research ─────────────────────────────────────────────
        logger.info("[%s] Stage: research", submission.id)
        run.research = await ResearchAgent().run(run.analysis)
        run.stage = PipelineStage.editorial
        await _save(run, {"stage": run.stage.value, "research_json": run.research.model_dump_json()})

        # ── Stage 5: Editorial ────────────────────────────────────────────
        logger.info("[%s] Stage: editorial", submission.id)
        run.editorial = await EditorialAgent().run(
            run.transcript, run.analysis, run.research, submission
        )
        run.stage = PipelineStage.composition
        await _save(run, {"stage": run.stage.value, "editorial_json": run.editorial.model_dump_json()})

        # ── Stage 6: Composition ──────────────────────────────────────────
        logger.info("[%s] Stage: composition", submission.id)
        run.composition = await CompositionAgent().run(run.editorial, run.analysis, submission)
        run.stage = PipelineStage.rendering
        await _save(run, {"stage": run.stage.value, "composition_json": run.composition.model_dump_json()})

        # ── Stage 7: Rendering ────────────────────────────────────────────
        logger.info("[%s] Stage: rendering", submission.id)
        renderer = HTMLRenderer()
        run.rendered_html = renderer.render(run.composition, submission.id)
        run.rendered_text = run.composition.plain_text_fallback

        eml_renderer = EMLRenderer()
        run.rendered_eml = eml_renderer.render(
            run.composition, run.rendered_html, submission.id
        )

        # Accumulate any composition warnings into the run
        run.warnings.extend(run.composition.warnings)

        run.stage = PipelineStage.review
        run.completed_at = datetime.now(timezone.utc)
        await _save(run, {
            "stage": run.stage.value,
            "rendered_html": run.rendered_html,
            "rendered_eml": run.rendered_eml,
            "rendered_text": run.rendered_text,
            "warnings_json": __import__("json").dumps(run.warnings),
            "completed_at": run.completed_at.isoformat(),
        })

        await update_submission_status(
            submission.id,
            SubmissionStatus.review.value,
            datetime.now(timezone.utc).isoformat(),
        )
        logger.info("[%s] Pipeline complete → review", submission.id)

    except Exception as exc:
        run.stage = PipelineStage.failed
        run.error_message = str(exc)
        logger.error("[%s] Pipeline failed at %s: %s", submission.id, run.stage, exc, exc_info=True)
        await _save(run, {
            "stage": PipelineStage.failed.value,
            "error_message": str(exc),
        })
        await update_submission_status(
            submission.id,
            SubmissionStatus.failed.value,
            datetime.now(timezone.utc).isoformat(),
        )
        raise

    return run


async def _set_status(
    submission_id: str,
    status: SubmissionStatus,
    run_id: str,
    stage: PipelineStage,
) -> None:
    await update_submission_status(
        submission_id,
        status.value,
        datetime.now(timezone.utc).isoformat(),
    )


async def _save(run: PipelineRun, fields: dict) -> None:
    await update_pipeline_run(run.id, fields)
