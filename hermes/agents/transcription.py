"""Stage 2 — Transcription agent.

Converts a voice note (any format Whisper accepts) to structured text.
Falls back to a stub if the OpenAI key is absent (useful for local dev).
"""

import logging
from pathlib import Path

from hermes.core.config import settings
from hermes.models.pipeline import TranscriptResult, TranscriptSegment

logger = logging.getLogger(__name__)


class TranscriptionAgent:
    """Transcribes audio using OpenAI Whisper API."""

    async def run(self, audio_path: str | Path) -> TranscriptResult:
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        if not settings.openai_api_key:
            logger.warning("OPENAI_API_KEY not set — returning stub transcript")
            return self._stub(audio_path)

        return await self._whisper(audio_path)

    async def _whisper(self, audio_path: Path) -> TranscriptResult:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=settings.openai_api_key)
        logger.info("Transcribing %s via Whisper API …", audio_path.name)

        with open(audio_path, "rb") as audio_file:
            response = await client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
                response_format="verbose_json",
                timestamp_granularities=["segment"],
            )

        result = TranscriptResult.from_whisper(response)
        logger.info(
            "Transcription complete: %d words, lang=%s, confidence=%.2f",
            result.word_count,
            result.language,
            result.confidence,
        )
        return result

    def _stub(self, audio_path: Path) -> TranscriptResult:
        """Fallback when no API key is configured."""
        stub_text = (
            f"[STUB TRANSCRIPT — replace with real audio processing] "
            f"This is a placeholder for the voice note at {audio_path.name}. "
            "The student event was a huge success. Parents were thrilled. "
            "The science fair showcased amazing projects."
        )
        return TranscriptResult(
            text=stub_text,
            language="en",
            confidence=0.0,
            segments=[
                TranscriptSegment(index=0, text=stub_text, is_unclear=False)
            ],
            unclear_flags=["[STUB — no real transcription performed]"],
            word_count=len(stub_text.split()),
        )
