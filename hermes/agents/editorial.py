"""Stage 5 — Editorial agent.

Rewrites the source material for the target audience, producing polished
newsletter copy with title options, section headings, captions, and CTAs.
"""

import logging
from typing import Optional

from hermes.agents.base import BaseAgent
from hermes.core.config import settings
from hermes.models.pipeline import (
    ContentAnalysis,
    EditorialContent,
    EditorialSection,
    ImageAnalysisResult,
    ResearchPack,
    TranscriptResult,
)
from hermes.models.submission import Submission

logger = logging.getLogger(__name__)

_EDITORIAL_TOOL = {
    "name": "write_editorial",
    "description": "Produce audience-appropriate newsletter editorial content from school source material.",
    "input_schema": {
        "type": "object",
        "properties": {
            "audience": {"type": "string"},
            "tone": {
                "type": "string",
                "description": "One phrase describing the writing tone (e.g. 'warm and informative').",
            },
            "title_options": {
                "type": "array",
                "items": {"type": "string"},
                "description": "3 possible newsletter titles.",
            },
            "subtitle_options": {
                "type": "array",
                "items": {"type": "string"},
                "description": "2 possible subtitles or deck lines.",
            },
            "hero_intro": {
                "type": "string",
                "description": "A compelling 2-3 sentence opening paragraph.",
            },
            "sections": {
                "type": "array",
                "description": "Body sections of the newsletter.",
                "items": {
                    "type": "object",
                    "properties": {
                        "heading": {"type": "string"},
                        "body": {"type": "string"},
                        "photo_index": {
                            "type": "integer",
                            "description": "Zero-based index of a photo that supports this section, if applicable.",
                        },
                    },
                    "required": ["body"],
                },
            },
            "cta_suggestions": {
                "type": "array",
                "items": {"type": "string"},
                "description": "1-2 call-to-action suggestions (e.g. 'Save the date for our upcoming …').",
            },
            "photo_captions": {
                "type": "object",
                "description": "Map of photo index (as string key) to suggested caption.",
                "additionalProperties": {"type": "string"},
            },
            "pull_quotes": {
                "type": "array",
                "items": {"type": "string"},
                "description": "0-2 short pull-quote candidates.",
            },
            "chosen_title": {"type": "string"},
            "chosen_subtitle": {"type": "string"},
        },
        "required": [
            "audience",
            "tone",
            "title_options",
            "subtitle_options",
            "hero_intro",
            "sections",
            "chosen_title",
            "chosen_subtitle",
        ],
    },
}


_AUDIENCE_INSTRUCTIONS = {
    "parents": (
        "Write for the parent community. Use a warm, clear, community-oriented tone. "
        "Emphasise student experience, learning outcomes, and school connection. "
        "Avoid jargon. Keep paragraphs to 2-3 sentences. "
        "Focus on what families care about: their children's growth, safety, and happiness."
    ),
    "staff": (
        "Write for school staff. Use a professional, collegial tone. "
        "You can use educational terminology. Focus on pedagogy, collaboration, and school strategy."
    ),
    "community": (
        "Write for the broader school community. Balance warmth with factual reporting. "
        "Accessible to people who may not be deeply familiar with the school."
    ),
    "board": (
        "Write for the board of governors. Use a formal, data-informed tone. "
        "Lead with outcomes and strategic context."
    ),
    "donors": (
        "Write for donors and supporters. Use an appreciative, impact-focused tone. "
        "Highlight student outcomes and the difference that support makes."
    ),
    "prospective": (
        "Write for prospective families. Use an inviting, aspirational tone. "
        "Highlight unique aspects of the school community and what makes it special."
    ),
}

_SYSTEM = """You are a senior editor at a school communications agency.
Your job is to take raw voice-note transcripts and school event notes, then
rewrite them into polished, publication-ready newsletter content.

Core principles:
1. The school's voice, warmth, and authenticity come first. Never sound corporate.
2. Accuracy: only write what is supported by the source material.
3. Research context should supplement, never overshadow, the school story.
4. Use paragraph breaks generously. Short paragraphs read better in email.
5. Write headlines that are specific and human, not clickbait.
6. Captions should be short (max 15 words) and add context not already in the body.
"""


class EditorialAgent(BaseAgent):
    """Rewrites source material for the target audience."""

    max_tokens: int = 6000

    async def run(
        self,
        transcript: TranscriptResult,
        analysis: ContentAnalysis,
        research: ResearchPack,
        submission: Submission,
        image_analysis: Optional[ImageAnalysisResult] = None,
    ) -> EditorialContent:
        audience = analysis.detected_audience
        audience_instruction = _AUDIENCE_INSTRUCTIONS.get(
            audience, _AUDIENCE_INSTRUCTIONS["parents"]
        )

        photo_count = len(submission.photo_paths)
        if image_analysis and not image_analysis.skipped and image_analysis.photos:
            vision_lines = [
                f"There are {photo_count} photos available. Vision analysis:"
            ]
            for p in image_analysis.photos:
                vision_lines.append(
                    f"  Photo {p.index}: {p.description} "
                    f"[suggested caption: \"{p.suggested_caption}\"]"
                    + (" ← recommended hero" if p.index == image_analysis.hero_index else "")
                )
            photo_info = "\n".join(vision_lines)
        elif photo_count:
            photo_info = (
                f"There are {photo_count} photos available (indexed 0-{photo_count-1}). "
                f"Suggested hero image index: {analysis.hero_image_index}. "
                f"Photo topics: {analysis.photo_topic_mapping}"
            )
        else:
            photo_info = "No photos available."

        research_block = ""
        if research.was_needed and research.context_summary:
            research_block = f"""
RESEARCH CONTEXT (use sparingly to enrich the story, do not quote directly):
{research.context_summary}
"""

        user_prompt = f"""SOURCE MATERIAL (staff voice note transcript):
{transcript.text}

STORY SUMMARY: {analysis.summary}
KEY EVENTS: {', '.join(analysis.key_events)}
THEMES: {', '.join(analysis.themes)}
AUDIENCE: {audience}
SCHOOL: {settings.school_name}
{research_block}
{photo_info}

AUDIENCE INSTRUCTIONS:
{audience_instruction}

Please write the editorial content for this newsletter."""

        message = await self._call(
            system=_SYSTEM,
            user=user_prompt,
            tools=[_EDITORIAL_TOOL],
            tool_choice={"type": "tool", "name": "write_editorial"},
        )

        data = self._extract_tool_result(message)

        sections = [
            EditorialSection(
                heading=s.get("heading"),
                body=s.get("body", ""),
                photo_index=s.get("photo_index"),
            )
            for s in data.get("sections", [])
        ]

        logger.info(
            "Editorial complete: %d sections, title=%r",
            len(sections),
            data.get("chosen_title", ""),
        )

        # Start with LLM-generated captions, then backfill with vision captions
        photo_captions: dict[str, str] = {
            str(k): v for k, v in (data.get("photo_captions") or {}).items()
        }
        if image_analysis and not image_analysis.skipped:
            for photo in image_analysis.photos:
                key = str(photo.index)
                if key not in photo_captions and photo.suggested_caption:
                    photo_captions[key] = photo.suggested_caption

        return EditorialContent(
            audience=data.get("audience", audience),
            tone=data.get("tone", "warm and informative"),
            title_options=data.get("title_options", []),
            subtitle_options=data.get("subtitle_options", []),
            hero_intro=data.get("hero_intro", ""),
            sections=sections,
            cta_suggestions=data.get("cta_suggestions", []),
            photo_captions=photo_captions,
            pull_quotes=data.get("pull_quotes", []),
            chosen_title=data.get("chosen_title", ""),
            chosen_subtitle=data.get("chosen_subtitle", ""),
        )
