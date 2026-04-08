"""Stage 7 — HTML rendering engine.

Converts a NewsletterComposition into a responsive, email-client-safe HTML
email using Jinja2 templates.
"""

import logging
from pathlib import Path
from typing import Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

from hermes.core.config import settings
from hermes.models.pipeline import NewsletterComposition

logger = logging.getLogger(__name__)

_TEMPLATE_DIR = Path(__file__).parent / "templates"


def _build_env(submission_id: str) -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATE_DIR)),
        autoescape=select_autoescape(["html", "j2"]),
    )

    def media_url_filter(path: Optional[str], sid: str) -> str:
        if not path:
            return ""
        p = Path(path)
        return f"{settings.app_base_url}/media/{sid}/{p.name}"

    env.filters["media_url"] = media_url_filter
    return env


class HTMLRenderer:
    """Renders a NewsletterComposition to HTML email string."""

    def render(
        self,
        composition: NewsletterComposition,
        submission_id: str,
    ) -> str:
        env = _build_env(submission_id)
        tmpl = env.get_template("newsletter.html.j2")

        html = tmpl.render(
            meta=composition.metadata,
            blocks=composition.blocks,
            submission_id=submission_id,
        )
        logger.info(
            "HTML rendered: %d chars, %d blocks",
            len(html),
            len(composition.blocks),
        )
        return html
