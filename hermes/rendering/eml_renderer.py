"""Optional EML export.

Wraps the HTML newsletter in a standards-compliant MIME email so it can be
opened in any desktop email client (Outlook, Apple Mail, Thunderbird).
"""

import base64
import logging
import mimetypes
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

from hermes.core.config import settings
from hermes.models.pipeline import NewsletterComposition

logger = logging.getLogger(__name__)


class EMLRenderer:
    """Builds a .eml file string from HTML + plain-text content."""

    def render(
        self,
        composition: NewsletterComposition,
        html: str,
        submission_id: str,
        to_address: str = "recipient@example.com",
        from_address: Optional[str] = None,
    ) -> str:
        if from_address is None:
            from_address = f"newsletter@{settings.school_name.lower().replace(' ', '')}.edu"

        meta = composition.metadata

        # Root multipart/related for inline images
        root = MIMEMultipart("related")
        root["Subject"] = meta.title
        root["From"] = f"{meta.school_name} <{from_address}>"
        root["To"] = to_address
        root["X-Mailer"] = "Hermes Newsletter Platform"

        # Alternative part (text + html)
        alt = MIMEMultipart("alternative")
        root.attach(alt)

        # Plain text fallback
        plain = MIMEText(composition.plain_text_fallback, "plain", "utf-8")
        alt.attach(plain)

        # HTML part
        html_part = MIMEText(html, "html", "utf-8")
        alt.attach(html_part)

        # Attach inline images from content blocks
        for block in composition.blocks:
            if block.image_path:
                img_path = Path(block.image_path)
                if img_path.exists():
                    self._attach_image(root, img_path)

        eml_str = root.as_string()
        logger.info("EML rendered: %d bytes", len(eml_str))
        return eml_str

    def _attach_image(self, msg: MIMEMultipart, path: Path) -> None:
        mime_type, _ = mimetypes.guess_type(str(path))
        if mime_type is None:
            mime_type = "application/octet-stream"
        main_type, sub_type = mime_type.split("/", 1)

        with open(path, "rb") as f:
            data = f.read()

        part = MIMEBase(main_type, sub_type)
        part.set_payload(data)
        encoders.encode_base64(part)
        part.add_header("Content-ID", f"<{path.name}>")
        part.add_header(
            "Content-Disposition", "inline", filename=path.name
        )
        msg.attach(part)
