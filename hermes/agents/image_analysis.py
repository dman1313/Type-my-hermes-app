"""Stage 2b — Image analysis agent (Claude Vision).

Runs in parallel with transcription (conceptually) but is placed immediately
after transcription in the sequential pipeline so its results can inform both
content extraction and editorial caption generation.

For each photo in the submission, Claude Vision:
- describes what is shown (scene, people, objects)
- suggests a ready-to-use email caption (≤15 words)
- flags suitability as a hero image
- notes any content concerns (blurry, identifiable minors, etc.)

All photos are sent in a single multi-image message to minimise API calls
and give Claude context across the full set.
"""

import base64
import logging
import mimetypes
from pathlib import Path
from typing import Optional

from hermes.agents.base import BaseAgent
from hermes.core.config import settings
from hermes.models.pipeline import ImageAnalysisResult, PhotoDescription

logger = logging.getLogger(__name__)

_ANALYSE_TOOL = {
    "name": "analyse_photos",
    "description": "Analyse a set of school event photos and return structured descriptions.",
    "input_schema": {
        "type": "object",
        "properties": {
            "photos": {
                "type": "array",
                "description": "One entry per photo in the order they were provided.",
                "items": {
                    "type": "object",
                    "properties": {
                        "index": {
                            "type": "integer",
                            "description": "Zero-based index of the photo.",
                        },
                        "description": {
                            "type": "string",
                            "description": "1-2 sentence plain-English description of what is shown.",
                        },
                        "scene_type": {
                            "type": "string",
                            "description": (
                                "Short scene label, e.g. 'classroom activity', "
                                "'group portrait', 'display board', 'outdoor event'."
                            ),
                        },
                        "subjects": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "People, objects, or features of note in the photo.",
                        },
                        "mood": {
                            "type": "string",
                            "description": "Overall mood or energy, e.g. 'celebratory', 'focused', 'candid'.",
                        },
                        "suitable_as_hero": {
                            "type": "boolean",
                            "description": (
                                "True if the photo is high-impact enough to lead a newsletter "
                                "(sharp, well-lit, engaging subject)."
                            ),
                        },
                        "suggested_caption": {
                            "type": "string",
                            "description": (
                                "A ready-to-use newsletter caption, max 15 words. "
                                "Do not start with 'Students' or 'Pupils' every time — vary the opening."
                            ),
                        },
                        "content_warnings": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": (
                                "Any concerns: blurry, very dark, identifiable individual in sensitive context, "
                                "unsuitable for publication. Empty list if none."
                            ),
                        },
                    },
                    "required": [
                        "index", "description", "scene_type", "suitable_as_hero",
                        "suggested_caption", "content_warnings",
                    ],
                },
            },
            "recommended_hero_index": {
                "type": "integer",
                "description": "Index of the single best hero image across the whole set.",
            },
        },
        "required": ["photos"],
    },
}

_SYSTEM = """You are a photo editor for a school newsletter production platform.
You will receive one or more school event photos. For each photo, produce a
structured analysis to help the newsletter editorial team select and caption images.

Guidelines:
- Be accurate and specific about what you see.
- Captions should feel warm, natural, and publication-ready.
- Do NOT name specific children unless names are clearly visible on name badges.
- Flag blurry, very dark, or otherwise unsuitable images honestly.
- A good hero image: well-lit, engaging, clear subject, horizontal orientation preferred.
- Keep suggested captions to 15 words or fewer.
"""


def _encode_image(path: Path) -> tuple[str, str]:
    """Return (base64_data, media_type) for a local image file."""
    mime, _ = mimetypes.guess_type(str(path))
    if mime not in ("image/jpeg", "image/png", "image/gif", "image/webp"):
        mime = "image/jpeg"
    with open(path, "rb") as f:
        data = base64.standard_b64encode(f.read()).decode("utf-8")
    return data, mime


class ImageAnalysisAgent(BaseAgent):
    """Analyses photos using Claude Vision and returns structured descriptions."""

    async def run(
        self,
        photo_paths: list[str],
        submission_id: str,
    ) -> ImageAnalysisResult:
        if not photo_paths:
            logger.info("No photos to analyse — skipping image analysis")
            return ImageAnalysisResult(skipped=True)

        valid_paths = [Path(p) for p in photo_paths if Path(p).exists()]
        if not valid_paths:
            logger.warning("No valid photo files found for submission %s", submission_id)
            return ImageAnalysisResult(
                skipped=True,
                photos=[
                    PhotoDescription(
                        index=i,
                        path=p,
                        description="[Photo file not found]",
                        scene_type="unknown",
                        suggested_caption="Photo from the event",
                        suitable_as_hero=i == 0,
                    )
                    for i, p in enumerate(photo_paths)
                ],
            )

        if not settings.anthropic_api_key:
            logger.warning("ANTHROPIC_API_KEY not set — skipping image analysis")
            return ImageAnalysisResult(skipped=True)

        logger.info(
            "Analysing %d photo(s) for submission %s via Claude Vision",
            len(valid_paths),
            submission_id,
        )
        return await self._analyse(photo_paths, valid_paths)

    async def _analyse(
        self, original_paths: list[str], valid_paths: list[Path]
    ) -> ImageAnalysisResult:
        # Build multi-image message content
        content: list[dict] = []

        for i, path in enumerate(valid_paths):
            try:
                b64, mime = _encode_image(path)
                content.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": mime,
                        "data": b64,
                    },
                })
                content.append({
                    "type": "text",
                    "text": f"Photo {i} (filename: {path.name})",
                })
            except Exception as exc:
                logger.warning("Could not encode photo %s: %s", path, exc)
                content.append({
                    "type": "text",
                    "text": f"Photo {i}: [could not be loaded — {exc}]",
                })

        content.append({
            "type": "text",
            "text": (
                f"Please analyse all {len(valid_paths)} photo(s) above and "
                "return structured descriptions using the analyse_photos tool."
            ),
        })

        message = await self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            system=_SYSTEM,
            messages=[{"role": "user", "content": content}],
            tools=[_ANALYSE_TOOL],
            tool_choice={"type": "tool", "name": "analyse_photos"},
        )

        data = self._extract_tool_result(message)

        photos: list[PhotoDescription] = []
        for item in data.get("photos", []):
            idx = item.get("index", 0)
            path_str = original_paths[idx] if idx < len(original_paths) else ""
            photos.append(PhotoDescription(
                index=idx,
                path=path_str,
                description=item.get("description", ""),
                scene_type=item.get("scene_type", ""),
                subjects=item.get("subjects", []),
                mood=item.get("mood", ""),
                suitable_as_hero=item.get("suitable_as_hero", idx == 0),
                suggested_caption=item.get("suggested_caption", ""),
                content_warnings=item.get("content_warnings", []),
            ))

        # Fill in any missing indices (safety net)
        analysed_indices = {p.index for p in photos}
        for i, path_str in enumerate(original_paths):
            if i not in analysed_indices:
                photos.append(PhotoDescription(
                    index=i,
                    path=path_str,
                    description="[Analysis not returned for this photo]",
                    scene_type="unknown",
                    suggested_caption="Photo from the event",
                    suitable_as_hero=False,
                ))

        photos.sort(key=lambda p: p.index)

        hero_index = data.get("recommended_hero_index")
        if hero_index is None:
            # Pick the first photo flagged as hero-suitable
            for p in photos:
                if p.suitable_as_hero:
                    hero_index = p.index
                    break
            if hero_index is None and photos:
                hero_index = photos[0].index

        logger.info(
            "Image analysis complete: %d photos, hero=%s",
            len(photos),
            hero_index,
        )
        return ImageAnalysisResult(photos=photos, hero_index=hero_index, skipped=False)
