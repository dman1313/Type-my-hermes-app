"""Pipeline integration tests.

These tests exercise the full agent chain with stub LLM responses
(set ANTHROPIC_API_KEY=stub in test env) so they can run without
real API keys.
"""

import asyncio
import json
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def sample_submission():
    from datetime import datetime, timezone
    from hermes.models.submission import Submission, AudienceType, NewsletterType

    return Submission(
        id="test-sub-001",
        telegram_chat_id=12345,
        telegram_username="teststaff",
        voice_note_path=None,
        photo_paths=[],
        caption_text="The Year 5 science fair was a huge success! Students presented amazing projects.",
        target_audience=AudienceType.parents,
        newsletter_type=NewsletterType.section,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


@pytest.fixture
def sample_transcript():
    from hermes.models.pipeline import TranscriptResult, TranscriptSegment

    return TranscriptResult(
        text=(
            "Hi, this is Sarah from Year 5. We had our annual science fair last Friday "
            "and it was absolutely fantastic. The children worked so hard on their projects. "
            "There was everything from volcano models to solar-powered cars. "
            "The parents who attended were really impressed."
        ),
        language="en",
        confidence=0.95,
        segments=[
            TranscriptSegment(index=0, text="Hi, this is Sarah from Year 5.", start_sec=0.0, end_sec=2.5),
            TranscriptSegment(index=1, text="We had our annual science fair last Friday.", start_sec=2.5, end_sec=5.2),
        ],
        word_count=58,
    )


# ── Model tests ───────────────────────────────────────────────────────────────

def test_submission_db_roundtrip(sample_submission):
    row = sample_submission.to_db_row()
    assert row["id"] == "test-sub-001"
    assert row["target_audience"] == "parents"
    assert json.loads(row["photo_paths"]) == []

    from hermes.models.submission import Submission
    recovered = Submission.from_db_row(row)
    assert recovered.id == sample_submission.id
    assert recovered.target_audience == sample_submission.target_audience


def test_pipeline_run_db_roundtrip(sample_submission, sample_transcript):
    from hermes.models.pipeline import PipelineRun, PipelineStage

    run = PipelineRun(submission_id=sample_submission.id)
    run.transcript = sample_transcript
    run.stage = PipelineStage.content_extraction

    row = run.to_db_row()
    assert row["stage"] == "content_extraction"
    assert row["transcript_json"] is not None

    recovered = PipelineRun.from_db_row(row)
    assert recovered.transcript.text == sample_transcript.text
    assert recovered.stage == PipelineStage.content_extraction


def test_transcript_word_count(sample_transcript):
    assert sample_transcript.word_count == 58


# ── Content extraction tests ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_content_extraction_agent(sample_submission, sample_transcript):
    from hermes.agents.content_extraction import ContentExtractionAgent

    mock_tool_result = {
        "summary": "Year 5 science fair was a great success with impressive student projects.",
        "key_events": ["science fair", "student presentations"],
        "names_mentioned": ["Sarah", "Year 5"],
        "dates_mentioned": ["last Friday"],
        "themes": ["STEM", "student achievement"],
        "detected_content_type": "section",
        "detected_audience": "parents",
        "requires_research": False,
        "research_queries": [],
        "confidence": 0.92,
    }

    mock_message = MagicMock()
    mock_block = MagicMock()
    mock_block.type = "tool_use"
    mock_block.input = mock_tool_result
    mock_message.content = [mock_block]

    agent = ContentExtractionAgent()
    with patch.object(agent, "_call", new_callable=AsyncMock, return_value=mock_message):
        result = await agent.run(sample_transcript, sample_submission)

    assert result.summary == mock_tool_result["summary"]
    assert "STEM" in result.themes
    assert result.requires_research is False
    assert result.confidence == 0.92


# ── Editorial agent tests ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_editorial_agent(sample_submission, sample_transcript):
    from hermes.agents.editorial import EditorialAgent
    from hermes.models.pipeline import ContentAnalysis, ResearchPack

    analysis = ContentAnalysis(
        summary="Year 5 science fair was a success.",
        themes=["STEM"],
        detected_content_type="section",
        detected_audience="parents",
        requires_research=False,
    )
    research = ResearchPack(was_needed=False)

    mock_editorial = {
        "audience": "parents",
        "tone": "warm and celebratory",
        "title_options": [
            "Science Fair Shines: Year 5 Wows the Crowd",
            "Little Scientists, Big Ideas",
            "Year 5 Science Fair: A Day to Remember",
        ],
        "subtitle_options": ["Students present remarkable projects at this year's fair"],
        "hero_intro": "Last Friday, Year 5 transformed our school hall into a hub of scientific discovery.",
        "sections": [
            {"heading": "A Showcase of Brilliant Minds", "body": "Students from Year 5 presented..."},
        ],
        "cta_suggestions": ["Check the school website for photos from the day"],
        "photo_captions": {},
        "pull_quotes": [],
        "chosen_title": "Science Fair Shines: Year 5 Wows the Crowd",
        "chosen_subtitle": "Students present remarkable projects at this year's fair",
    }

    mock_message = MagicMock()
    mock_block = MagicMock()
    mock_block.type = "tool_use"
    mock_block.input = mock_editorial
    mock_message.content = [mock_block]

    agent = EditorialAgent()
    with patch.object(agent, "_call", new_callable=AsyncMock, return_value=mock_message):
        result = await agent.run(sample_transcript, analysis, research, sample_submission)

    assert result.chosen_title == "Science Fair Shines: Year 5 Wows the Crowd"
    assert len(result.sections) == 1
    assert result.tone == "warm and celebratory"


# ── Composition agent tests ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_composition_agent(sample_submission):
    from hermes.agents.composition import CompositionAgent
    from hermes.models.pipeline import (
        ContentAnalysis, EditorialContent, EditorialSection,
        ContentBlockType,
    )

    analysis = ContentAnalysis(
        summary="Science fair.",
        themes=["STEM"],
        detected_content_type="section",
        detected_audience="parents",
        requires_research=False,
    )
    editorial = EditorialContent(
        audience="parents",
        tone="warm",
        title_options=["Test Title"],
        subtitle_options=["Test subtitle"],
        hero_intro="What a great event.",
        sections=[EditorialSection(heading="Highlights", body="Students did well.")],
        chosen_title="Test Title",
        chosen_subtitle="Test subtitle",
    )

    agent = CompositionAgent()
    result = await agent.run(editorial, analysis, sample_submission)

    assert result.metadata.title == "Test Title"
    assert any(b.type == ContentBlockType.hero for b in result.blocks)
    assert any(b.type == ContentBlockType.footer for b in result.blocks)


# ── HTML renderer tests ───────────────────────────────────────────────────────

def test_html_renderer(sample_submission):
    from hermes.agents.composition import CompositionAgent
    from hermes.models.pipeline import (
        ContentAnalysis, EditorialContent, EditorialSection,
        NewsletterComposition, NewsletterMetadata, ContentBlock, ContentBlockType,
    )
    from hermes.rendering.html_renderer import HTMLRenderer

    meta = NewsletterMetadata(
        title="Test Newsletter",
        subtitle="A test",
        audience="parents",
        tone="warm",
        school_name="Test School",
        school_tagline="Learning Together",
        accent_color="#1a5276",
        logo_url="",
        issue_date="2026-04-08",
    )
    composition = NewsletterComposition(
        metadata=meta,
        blocks=[
            ContentBlock(type=ContentBlockType.hero, order=0, heading="Test Newsletter", body="Welcome."),
            ContentBlock(type=ContentBlockType.text, order=1, heading="Section", body="Body text here."),
            ContentBlock(type=ContentBlockType.footer, order=2, body="© 2026 Test School"),
        ],
        plain_text_fallback="Test Newsletter\n\nWelcome.\n\nSection\n\nBody text here.",
    )

    renderer = HTMLRenderer()
    html = renderer.render(composition, sample_submission.id)

    assert "Test Newsletter" in html
    assert "Test School" in html
    assert "Learning Together" in html
    assert "<!DOCTYPE html>" in html
    assert "Body text here." in html


# ── Config tests ──────────────────────────────────────────────────────────────

def test_settings_defaults():
    from hermes.core.config import settings
    assert settings.anthropic_model == "claude-sonnet-4-6"
    assert settings.default_audience == "parents"


# ── Tag parsing tests ─────────────────────────────────────────────────────────

def test_telegram_tag_parsing():
    from hermes.telegram.tags import parse_tags as _parse_tags, strip_tags as _strip_tags
    from hermes.models.submission import AudienceType, NewsletterType

    audience, ntype = _parse_tags("Great event today! #parents #full")
    assert audience == AudienceType.parents
    assert ntype == NewsletterType.full

    audience2, ntype2 = _parse_tags("Staff briefing note #staff #update")
    assert audience2 == AudienceType.staff
    assert ntype2 == NewsletterType.parent_update

    clean = _strip_tags("Great event today! #parents #full")
    assert "#parents" not in clean
    assert "Great event today!" in clean


# ── Image analysis model tests ────────────────────────────────────────────────

def test_image_analysis_models():
    from hermes.models.pipeline import ImageAnalysisResult, PhotoDescription

    result = ImageAnalysisResult(
        photos=[
            PhotoDescription(
                index=0,
                path="/data/media/sub/photo_0.jpg",
                description="Students presenting science projects at tables.",
                scene_type="classroom activity",
                subjects=["students", "science projects"],
                mood="engaged",
                suitable_as_hero=True,
                suggested_caption="Year 5 scientists in action at the annual fair.",
                content_warnings=[],
            )
        ],
        hero_index=0,
        skipped=False,
    )
    assert result.hero_index == 0
    assert result.photos[0].suitable_as_hero is True
    assert "scientists" in result.photos[0].suggested_caption

    # Skipped result
    skipped = ImageAnalysisResult(skipped=True)
    assert skipped.skipped is True
    assert skipped.photos == []


@pytest.mark.asyncio
async def test_image_analysis_agent_no_photos():
    from hermes.agents.image_analysis import ImageAnalysisAgent

    agent = ImageAnalysisAgent()
    result = await agent.run([], "sub-001")
    assert result.skipped is True


@pytest.mark.asyncio
async def test_image_analysis_agent_missing_files():
    from hermes.agents.image_analysis import ImageAnalysisAgent

    agent = ImageAnalysisAgent()
    result = await agent.run(["/nonexistent/photo.jpg"], "sub-001")
    assert result.skipped is True
    assert len(result.photos) == 1
    assert "not found" in result.photos[0].description.lower()


@pytest.mark.asyncio
async def test_content_extraction_with_vision(sample_submission, sample_transcript):
    """Vision results should override the hero index and enrich photo_topic_mapping."""
    from hermes.agents.content_extraction import ContentExtractionAgent
    from hermes.models.pipeline import ImageAnalysisResult, PhotoDescription

    vision = ImageAnalysisResult(
        photos=[
            PhotoDescription(
                index=0,
                path="/data/media/sub/p0.jpg",
                description="Students gathered around volcano models.",
                scene_type="science display",
                suitable_as_hero=True,
                suggested_caption="Eruptions and excitement at the science fair.",
            ),
            PhotoDescription(
                index=1,
                path="/data/media/sub/p1.jpg",
                description="Teacher helping a student with their solar car.",
                scene_type="classroom activity",
                suitable_as_hero=False,
                suggested_caption="A teacher guides a student's solar-car project.",
            ),
        ],
        hero_index=0,
    )

    mock_tool_result = {
        "summary": "Science fair success.",
        "key_events": ["science fair"],
        "names_mentioned": [],
        "dates_mentioned": [],
        "themes": ["STEM"],
        "detected_content_type": "section",
        "detected_audience": "parents",
        "requires_research": False,
        "research_queries": [],
        "confidence": 0.9,
        # LLM suggests hero=1, vision should override to 0
        "hero_image_index": 1,
        "photo_topic_mapping": {},
    }

    mock_message = MagicMock()
    mock_block = MagicMock()
    mock_block.type = "tool_use"
    mock_block.input = mock_tool_result
    mock_message.content = [mock_block]

    # Give submission two photos
    sub = sample_submission.model_copy(
        update={"photo_paths": ["/data/media/sub/p0.jpg", "/data/media/sub/p1.jpg"]}
    )

    agent = ContentExtractionAgent()
    with patch.object(agent, "_call", new_callable=AsyncMock, return_value=mock_message):
        result = await agent.run(sample_transcript, sub, image_analysis=vision)

    # Vision hero (0) overrides LLM suggestion (1)
    assert result.hero_image_index == 0
    # Both photos mapped via vision scene_type fallback
    assert "0" in result.photo_topic_mapping
    assert "1" in result.photo_topic_mapping


# ── Pipeline run model includes image_analysis ────────────────────────────────

def test_pipeline_run_with_image_analysis(sample_submission, sample_transcript):
    from hermes.models.pipeline import (
        PipelineRun, PipelineStage, ImageAnalysisResult, PhotoDescription
    )

    run = PipelineRun(submission_id=sample_submission.id)
    run.transcript = sample_transcript
    run.image_analysis = ImageAnalysisResult(
        photos=[
            PhotoDescription(
                index=0, path="/tmp/p.jpg",
                description="Group photo", scene_type="group portrait",
                suitable_as_hero=True, suggested_caption="All together.",
            )
        ],
        hero_index=0,
    )
    run.stage = PipelineStage.content_extraction

    row = run.to_db_row()
    assert row["image_analysis_json"] is not None

    recovered = PipelineRun.from_db_row(row)
    assert recovered.image_analysis is not None
    assert recovered.image_analysis.hero_index == 0
    assert recovered.image_analysis.photos[0].scene_type == "group portrait"
