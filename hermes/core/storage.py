"""Media file storage utilities."""

import hashlib
import logging
import shutil
from pathlib import Path
from typing import Optional

import aiofiles

from hermes.core.config import settings

logger = logging.getLogger(__name__)


def _submission_dir(submission_id: str) -> Path:
    d = settings.media_dir / submission_id
    d.mkdir(parents=True, exist_ok=True)
    return d


async def save_bytes(
    submission_id: str,
    filename: str,
    data: bytes,
) -> Path:
    """Persist raw bytes and return the saved path."""
    dest = _submission_dir(submission_id) / filename
    async with aiofiles.open(dest, "wb") as f:
        await f.write(data)
    logger.debug("Saved %s (%d bytes)", dest, len(data))
    return dest


async def save_file(
    submission_id: str,
    src: Path,
    dest_name: Optional[str] = None,
) -> Path:
    """Copy an existing file into the submission directory."""
    dest = _submission_dir(submission_id) / (dest_name or src.name)
    shutil.copy2(src, dest)
    return dest


def submission_media_paths(submission_id: str) -> list[Path]:
    """Return all media files for a submission."""
    d = _submission_dir(submission_id)
    return sorted(d.iterdir()) if d.exists() else []


def media_url(submission_id: str, filename: str) -> str:
    """Build a URL for a stored media file."""
    return f"{settings.app_base_url}/media/{submission_id}/{filename}"


def file_hash(path: Path) -> str:
    """SHA-256 fingerprint of a file (for deduplication)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
