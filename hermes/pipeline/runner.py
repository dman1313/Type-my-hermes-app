"""Pipeline orchestrator.

Runs all agent stages sequentially, persisting progress after each stage so
a failure can be inspected and the run potentially resumed.

Stage order
-----------
1. Transcription       (OpenAI Whisper / stub)
2. Image analysis      (Claude Vision — skipped when no photos)
3. Content extraction  (Claude — informed by both transcript and vision results)
4. Research            (Tavily + Claude — optional)
5. Editorial           (Claude — audience rewrite with vision-derived captions)
6. Composition         (deterministic block assembly)
7. Rendering           (Jinja2 HTML + MIME EML)
"""

import json
import logging
from datetime import datetime, timezone

from hermes.agents.composition import CompositionAgent
from hermes.agents.content_extraction import ContentExtractionAgent
from hermes.agents.editorial import EditorialAgent
from hermes.agents.image_analysis import ImageAnalysisAgent
from hermes.agents.research import ResearchAgent
from hermes.agents.transcription import TranscriptionAgent
from hermes.core.database import (
    insert_pipeline_run,
    update_pipeline_run,
    update_submission_status,
)
from hermes.models.pipeline import PipelineRun, PipelineStage, TranscriptResult, TranscriptSegment
from hermes.models.submission import Submission, SubmissionStatus
from hermes.rendering.eml_renderer import EMLRenderer
from hermes.rendering.html_renderer import HTMLRenderer

logger = logging.getLogger(__name__)


async def run_pipeline(submission: Submission) -> PipelineRun:
    """Execute the full agent pipeline for a submission."""

    run = PipelineRun(submission_id=submission.id)
    await insert_pipeline_run(run.to_db_row())
    await _set_processing(submission.id)

    try:
        # ── Stage 1: Transcription ────────────────────────────────────────
        logger.info("[%s] Stage: transcription", submission.id)
        if submission.voice_note_path:
            run.transcript = await TranscriptionAgent().run(submission.voice_note_path)
        else:
            text = submission.caption_text or "No voice note provided."
            run.transcript = TranscriptResult(
                text=text,
                confidence=1.0,
                segments=[TranscriptSegment(index=0, text=text)],
                word_count=len(text.split()),
            )
        await _save(run, {
            "stage": PipelineStage.image_analysis.value,
            "transcript_json": run.transcript.model_dump_json(),
        })

        # ── Stage 2: Image analysis (Claude Vision) ───────────────────────
        logger.info("[%s] Stage: image_analysis", submission.id)
        run.image_analysis = await ImageAnalysisAgent().run(
            submission.photo_paths, submission.id
        )
        await _save(run, {
            "stage": PipelineStage.content_extraction.value,
            "image_analysis_json": run.image_analysis.model_dump_json(),
        })

        # ── Stage 3: Content extraction ───────────────────────────────────
        logger.info("[%s] Stage: content_extraction", submission.id)
        run.analysis = await ContentExtractionAgent().run(
            run.transcript, submission, image_analysis=run.image_analysis
        )
        await _save(run, {
            "stage": PipelineStage.research.value,
            "analysis_json": run.analysis.model_dump_json(),
        })

        # ── Stage 4: Research ─────────────────────────────────────────────
        logger.info("[%s] Stage: research", submission.id)
        run.research = await ResearchAgent().run(run.analysis)
        await _save(run, {
            "stage": PipelineStage.editorial.value,
            "research_json": run.research.model_dump_json(),
        })

        # ── Stage 5: Editorial ────────────────────────────────────────────
        logger.info("[%s] Stage: editorial", submission.id)
        run.editorial = await EditorialAgent().run(
            run.transcript, run.analysis, run.research, submission,
            image_analysis=run.image_analysis,
        )
        await _save(run, {
            "stage": PipelineStage.composition.value,
            "editorial_json": run.editorial.model_dump_json(),
        })

        # ── Stage 6: Composition ──────────────────────────────────────────
        logger.info("[%s] Stage: composition", submission.id)
        run.composition = await CompositionAgent().run(
            run.editorial, run.analysis, submission,
            image_analysis=run.image_analysis,
        )
        await _save(run, {
            "stage": PipelineStage.rendering.value,
            "composition_json": run.composition.model_dump_json(),
        })

        # ── Stage 7: Rendering ────────────────────────────────────────────
        logger.info("[%s] Stage: rendering", submission.id)
        run.rendered_html = HTMLRenderer().render(run.composition, submission.id)
        run.rendered_text = run.composition.plain_text_fallback
        run.rendered_eml = EMLRenderer().render(
            run.composition, run.rendered_html, submission.id
        )
        run.warnings.extend(run.composition.warnings)

        # Surface vision content warnings into the run
        if run.image_analysis and not run.image_analysis.skipped:
            for photo in run.image_analysis.photos:
                for w in photo.content_warnings:
                    run.warnings.append(f"Photo {photo.index}: {w}")

        run.stage = PipelineStage.review
        run.completed_at = datetime.now(timezone.utc)
        await _save(run, {
            "stage": run.stage.value,
            "rendered_html": run.rendered_html,
            "rendered_eml": run.rendered_eml,
            "rendered_text": run.rendered_text,
            "warnings_json": json.dumps(run.warnings),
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
        logger.error("[%s] Pipeline failed: %s", submission.id, exc, exc_info=True)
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


async def _set_processing(submission_id: str) -> None:
    await update_submission_status(
        submission_id,
        SubmissionStatus.processing.value,
        datetime.now(timezone.utc).isoformat(),
    )


async def _save(run: PipelineRun, fields: dict) -> None:
    # Keep run.stage in sync with whatever we're persisting
    if "stage" in fields:
        run.stage = PipelineStage(fields["stage"])
    await update_pipeline_run(run.id, fields)
