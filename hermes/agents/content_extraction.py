"""Stage 3 — Content extraction agent.

Analyses the transcript (and optional caption) to produce a structured
understanding of the story: key events, people, themes, photo mapping,
audience detection, and research needs.
"""

import logging
from typing import Optional

from hermes.agents.base import BaseAgent
from hermes.models.pipeline import ContentAnalysis, ImageAnalysisResult, TranscriptResult
from hermes.models.submission import Submission

logger = logging.getLogger(__name__)

_EXTRACT_TOOL = {
    "name": "extract_content",
    "description": "Extract structured content from a school newsletter voice note transcript.",
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {
                "type": "string",
                "description": "A 2-3 sentence summary of what this message is about.",
            },
            "key_events": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of specific events, activities, or happenings mentioned.",
            },
            "names_mentioned": {
                "type": "array",
                "items": {"type": "string"},
                "description": "People, classes, grades, or groups mentioned by name.",
            },
            "dates_mentioned": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Any dates, days, or time references mentioned.",
            },
            "themes": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Overarching themes (e.g. STEM, community, wellbeing, sport).",
            },
            "detected_content_type": {
                "type": "string",
                "enum": ["full", "section", "parent_update", "feature"],
                "description": "The most appropriate newsletter format for this content.",
            },
            "detected_audience": {
                "type": "string",
                "enum": ["parents", "staff", "community", "board", "donors", "prospective"],
                "description": "The most likely intended audience.",
            },
            "hero_image_index": {
                "type": "integer",
                "description": "Zero-based index of the photo best suited as the hero (lead) image. Omit if no photos.",
            },
            "photo_topic_mapping": {
                "type": "object",
                "description": "Map of photo index (as string) to a short description of what topic that photo supports.",
                "additionalProperties": {"type": "string"},
            },
            "requires_research": {
                "type": "boolean",
                "description": "True if the topic would benefit from external research context.",
            },
            "research_queries": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Specific search queries to run if research is needed. Max 3.",
            },
            "confidence": {
                "type": "number",
                "description": "0.0–1.0 confidence in the extraction quality.",
            },
        },
        "required": [
            "summary",
            "key_events",
            "themes",
            "detected_content_type",
            "detected_audience",
            "requires_research",
            "confidence",
        ],
    },
}

_SYSTEM = """You are an editorial analyst for a school communications platform.
You receive the transcript of a voice note recorded by a school staff member,
along with optional caption text and information about how many photos were
uploaded. Your job is to extract a structured understanding of the story.

Rules:
- Be concise and accurate. Do not invent details not present in the transcript.
- If the staff member mentions audience (parents, staff, etc.) honour that.
- Only set requires_research=true when the story references a broader context
  (e.g. a global STEM initiative, a public event, an educational methodology)
  that would benefit from 1-3 supporting facts. Never research routine school
  events.
- Photo mapping: use the available photo count to assign photos to topics.
  If there is only one photo, map index 0 to the main topic.
"""


class ContentExtractionAgent(BaseAgent):
    """Extracts structured story elements from a transcript."""

    async def run(
        self,
        transcript: TranscriptResult,
        submission: Submission,
        image_analysis: Optional[ImageAnalysisResult] = None,
    ) -> ContentAnalysis:
        photo_count = len(submission.photo_paths)

        # Build a richer photo note when vision results are available
        if image_analysis and not image_analysis.skipped and image_analysis.photos:
            photo_lines = ["Photos uploaded and analysed:"]
            for p in image_analysis.photos:
                photo_lines.append(
                    f"  Photo {p.index}: {p.description} (scene: {p.scene_type}"
                    + (f", mood: {p.mood}" if p.mood else "")
                    + ")"
                )
            if image_analysis.hero_index is not None:
                photo_lines.append(f"Recommended hero image: Photo {image_analysis.hero_index}")
            photo_note = "\n".join(photo_lines)
        elif photo_count:
            photo_note = f"{photo_count} photo(s) were uploaded (not yet analysed)."
        else:
            photo_note = "No photos were uploaded."

        explicit_audience = (
            f"The sender specified the audience as: {submission.target_audience.value}."
            if submission.target_audience
            else ""
        )
        caption_note = (
            f"The sender also wrote: \"{submission.caption_text}\""
            if submission.caption_text
            else ""
        )

        user_prompt = f"""TRANSCRIPT:
{transcript.text}

{photo_note}
{explicit_audience}
{caption_note}

Please extract the structured content from this voice note."""

        message = await self._call(
            system=_SYSTEM,
            user=user_prompt,
            tools=[_EXTRACT_TOOL],
            tool_choice={"type": "tool", "name": "extract_content"},
        )

        data = self._extract_tool_result(message)
        logger.info(
            "Content extraction complete: type=%s audience=%s research=%s",
            data.get("detected_content_type"),
            data.get("detected_audience"),
            data.get("requires_research"),
        )

        # Respect explicit audience override from submission
        detected_audience = data.get("detected_audience", "parents")
        if submission.target_audience:
            detected_audience = submission.target_audience.value

        detected_type = data.get("detected_content_type", "section")
        if submission.newsletter_type and submission.newsletter_type.value != "section":
            detected_type = submission.newsletter_type.value

        # Vision hero override takes precedence over LLM guess
        hero_index = data.get("hero_image_index")
        if image_analysis and image_analysis.hero_index is not None:
            hero_index = image_analysis.hero_index

        # Merge vision-derived topic mapping into LLM mapping
        photo_topic_map: dict[str, str] = {
            str(k): v for k, v in (data.get("photo_topic_mapping") or {}).items()
        }
        if image_analysis and not image_analysis.skipped:
            for photo in image_analysis.photos:
                key = str(photo.index)
                if key not in photo_topic_map and photo.description:
                    photo_topic_map[key] = photo.scene_type or photo.description[:60]

        return ContentAnalysis(
            summary=data.get("summary", ""),
            key_events=data.get("key_events", []),
            names_mentioned=data.get("names_mentioned", []),
            dates_mentioned=data.get("dates_mentioned", []),
            themes=data.get("themes", []),
            detected_content_type=detected_type,
            detected_audience=detected_audience,
            hero_image_index=hero_index,
            photo_topic_mapping=photo_topic_map,
            requires_research=data.get("requires_research", False),
            research_queries=data.get("research_queries", [])[:3],
            confidence=float(data.get("confidence", 1.0)),
        )
