"""Stage 6 — Newsletter composition agent.

Converts editorial content into a fully-structured NewsletterComposition JSON
that the rendering engine can consume directly.
"""

import logging
from datetime import date
from typing import Optional

from hermes.agents.base import BaseAgent
from hermes.core.config import settings
from hermes.models.pipeline import (
    ContentBlock,
    ContentBlockType,
    ContentAnalysis,
    EditorialContent,
    ImageAnalysisResult,
    NewsletterComposition,
    NewsletterMetadata,
)
from hermes.models.submission import Submission

logger = logging.getLogger(__name__)


class CompositionAgent(BaseAgent):
    """Converts editorial content into structured newsletter blocks."""

    async def run(
        self,
        editorial: EditorialContent,
        analysis: ContentAnalysis,
        submission: Submission,
        image_analysis: Optional[ImageAnalysisResult] = None,
    ) -> NewsletterComposition:
        blocks: list[ContentBlock] = []
        warnings: list[str] = []
        order = 0

        photo_paths = submission.photo_paths

        # Vision hero index takes priority → analysis fallback → 0
        if image_analysis and image_analysis.hero_index is not None:
            default_hero_idx = image_analysis.hero_index
        elif analysis.hero_image_index is not None:
            default_hero_idx = analysis.hero_image_index
        else:
            default_hero_idx = 0

        # ── Hero block ──────────────────────────────────────────────────────
        hero_path = None
        hero_alt = ""
        hero_caption = ""
        if photo_paths:
            hero_idx = default_hero_idx
            if hero_idx < len(photo_paths):
                hero_path = photo_paths[hero_idx]
                # Prefer vision description as alt text
                if image_analysis and not image_analysis.skipped:
                    vp = next((p for p in image_analysis.photos if p.index == hero_idx), None)
                    hero_alt = (vp.description if vp else None) or editorial.photo_captions.get(str(hero_idx), "School photo")
                    hero_caption = editorial.photo_captions.get(str(hero_idx), "") or (vp.suggested_caption if vp else "")
                else:
                    hero_alt = editorial.photo_captions.get(str(hero_idx), "School photo")
                    hero_caption = editorial.photo_captions.get(str(hero_idx), "")

        blocks.append(ContentBlock(
            type=ContentBlockType.hero,
            order=order,
            heading=editorial.chosen_title,
            body=editorial.hero_intro,
            image_path=hero_path,
            image_alt=hero_alt or f"Photo from {settings.school_name}",
            image_caption=hero_caption,
            design_hint="full-width",
        ))
        order += 1

        # ── Subtitle ────────────────────────────────────────────────────────
        if editorial.chosen_subtitle:
            blocks.append(ContentBlock(
                type=ContentBlockType.text,
                order=order,
                body=editorial.chosen_subtitle,
                design_hint="subtitle",
            ))
            order += 1

        # ── Pull quote (if any) ─────────────────────────────────────────────
        if editorial.pull_quotes:
            blocks.append(ContentBlock(
                type=ContentBlockType.quote,
                order=order,
                pull_quote=editorial.pull_quotes[0],
            ))
            order += 1

        # ── Body sections ───────────────────────────────────────────────────
        used_hero_idx = default_hero_idx

        for section in editorial.sections:
            # If a non-hero photo is assigned to this section
            sec_photo_idx = section.photo_index
            if (
                sec_photo_idx is not None
                and sec_photo_idx != used_hero_idx
                and sec_photo_idx < len(photo_paths)
            ):
                block_type = ContentBlockType.image_text
                img_path = photo_paths[sec_photo_idx]
                # Prefer vision alt text for body photos too
                if image_analysis and not image_analysis.skipped:
                    vp = next((p for p in image_analysis.photos if p.index == sec_photo_idx), None)
                    img_alt = (vp.description if vp else None) or editorial.photo_captions.get(str(sec_photo_idx), "School photo")
                    img_caption = editorial.photo_captions.get(str(sec_photo_idx), "") or (vp.suggested_caption if vp else "")
                else:
                    img_alt = editorial.photo_captions.get(str(sec_photo_idx), "School photo")
                    img_caption = editorial.photo_captions.get(str(sec_photo_idx), "")
            else:
                block_type = ContentBlockType.text
                img_path = None
                img_alt = None
                img_caption = None

            blocks.append(ContentBlock(
                type=block_type,
                order=order,
                heading=section.heading,
                body=section.body,
                image_path=img_path,
                image_alt=img_alt,
                image_caption=img_caption,
            ))
            order += 1

        # ── Second pull quote ───────────────────────────────────────────────
        if len(editorial.pull_quotes) > 1:
            blocks.append(ContentBlock(
                type=ContentBlockType.quote,
                order=order,
                pull_quote=editorial.pull_quotes[1],
            ))
            order += 1

        # ── CTA block ───────────────────────────────────────────────────────
        if editorial.cta_suggestions:
            blocks.append(ContentBlock(
                type=ContentBlockType.cta,
                order=order,
                body=editorial.cta_suggestions[0],
                cta_text="Find out more",
                design_hint="accent",
            ))
            order += 1

        # ── Divider ─────────────────────────────────────────────────────────
        blocks.append(ContentBlock(
            type=ContentBlockType.divider,
            order=order,
        ))
        order += 1

        # ── Footer ──────────────────────────────────────────────────────────
        blocks.append(ContentBlock(
            type=ContentBlockType.footer,
            order=order,
            body=(
                f"© {date.today().year} {settings.school_name}. "
                "This newsletter was produced with care for our school community."
            ),
        ))

        # ── Warnings ────────────────────────────────────────────────────────
        if not editorial.title_options:
            warnings.append("No title alternatives generated.")
        if not photo_paths:
            warnings.append("No photos provided — newsletter will be text-only.")
        if analysis.confidence < 0.6:
            warnings.append(
                f"Content extraction confidence was low ({analysis.confidence:.0%}). "
                "Please review the editorial content carefully."
            )

        # ── Plain text fallback ─────────────────────────────────────────────
        plain_parts = [editorial.chosen_title, "", editorial.hero_intro, ""]
        for section in editorial.sections:
            if section.heading:
                plain_parts.append(f"— {section.heading} —")
            plain_parts.append(section.body)
            plain_parts.append("")
        plain_text = "\n".join(plain_parts)

        metadata = NewsletterMetadata(
            title=editorial.chosen_title,
            subtitle=editorial.chosen_subtitle,
            audience=editorial.audience,
            tone=editorial.tone,
            school_name=settings.school_name,
            school_tagline=settings.school_tagline,
            accent_color=settings.school_accent_color,
            logo_url=settings.school_logo_url,
            issue_date=date.today().isoformat(),
        )

        logger.info(
            "Composition complete: %d blocks, %d warnings",
            len(blocks),
            len(warnings),
        )

        return NewsletterComposition(
            metadata=metadata,
            blocks=blocks,
            plain_text_fallback=plain_text,
            accessibility_summary=(
                f"Newsletter for {editorial.audience} about {analysis.summary[:80]}"
            ),
            warnings=warnings,
        )
