"""Pipeline stage output schemas — the contracts between agents."""

import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


# ── Stage enum ────────────────────────────────────────────────────────────────

class PipelineStage(str, Enum):
    intake = "intake"
    transcription = "transcription"
    image_analysis = "image_analysis"
    content_extraction = "content_extraction"
    research = "research"
    editorial = "editorial"
    composition = "composition"
    rendering = "rendering"
    review = "review"
    complete = "complete"
    failed = "failed"


# ── Image analysis ────────────────────────────────────────────────────────────

class PhotoDescription(BaseModel):
    """Claude Vision analysis of a single photo."""
    index: int
    path: str
    description: str                      # 1-2 sentence plain-English description
    scene_type: str                       # e.g. "classroom activity", "group portrait"
    subjects: list[str] = Field(default_factory=list)   # people/objects of note
    mood: str = ""                        # e.g. "celebratory", "focused", "candid"
    suitable_as_hero: bool = False
    suggested_caption: str = ""           # ready-to-use short caption (≤15 words)
    content_warnings: list[str] = Field(default_factory=list)


class ImageAnalysisResult(BaseModel):
    """Output of the image analysis agent — all photos for a submission."""
    photos: list[PhotoDescription] = Field(default_factory=list)
    hero_index: Optional[int] = None      # best hero image index
    skipped: bool = False                 # True when no photos or no API key


# ── Stage outputs ─────────────────────────────────────────────────────────────

class TranscriptSegment(BaseModel):
    index: int
    text: str
    start_sec: Optional[float] = None
    end_sec: Optional[float] = None
    is_unclear: bool = False


class TranscriptResult(BaseModel):
    """Output of the transcription agent."""
    text: str
    language: Optional[str] = None
    confidence: float = 1.0          # 0–1, estimated
    segments: list[TranscriptSegment] = Field(default_factory=list)
    unclear_flags: list[str] = Field(default_factory=list)
    word_count: int = 0

    @classmethod
    def from_whisper(cls, response: Any) -> "TranscriptResult":
        """Construct from an OpenAI Whisper verbose_json response."""
        segments = []
        unclear = []
        for i, s in enumerate(getattr(response, "segments", [])):
            no_speech = getattr(s, "no_speech_prob", 0.0)
            unclear_flag = no_speech > 0.5
            seg = TranscriptSegment(
                index=i,
                text=s.text.strip(),
                start_sec=getattr(s, "start", None),
                end_sec=getattr(s, "end", None),
                is_unclear=unclear_flag,
            )
            segments.append(seg)
            if unclear_flag:
                unclear.append(f"Segment {i}: '{s.text.strip()}'")

        text = response.text.strip()
        return cls(
            text=text,
            language=getattr(response, "language", None),
            confidence=1.0 - (sum(getattr(s, "no_speech_prob", 0) for s in getattr(response, "segments", [])) / max(len(getattr(response, "segments", [])), 1)),
            segments=segments,
            unclear_flags=unclear,
            word_count=len(text.split()),
        )


class ContentAnalysis(BaseModel):
    """Output of the content extraction agent."""
    summary: str
    key_events: list[str] = Field(default_factory=list)
    names_mentioned: list[str] = Field(default_factory=list)
    dates_mentioned: list[str] = Field(default_factory=list)
    themes: list[str] = Field(default_factory=list)
    detected_content_type: str = "section"          # full / section / parent_update / feature
    detected_audience: str = "parents"
    hero_image_index: Optional[int] = None          # index into photo_paths list
    photo_topic_mapping: dict[str, str] = Field(default_factory=dict)  # path → topic
    requires_research: bool = False
    research_queries: list[str] = Field(default_factory=list)
    confidence: float = 1.0


class ResearchFinding(BaseModel):
    query: str
    title: str
    url: str
    snippet: str
    relevance_score: float = 1.0


class ResearchPack(BaseModel):
    """Output of the research agent."""
    was_needed: bool = False
    queries_run: list[str] = Field(default_factory=list)
    findings: list[ResearchFinding] = Field(default_factory=list)
    context_summary: str = ""
    sources: list[str] = Field(default_factory=list)


class EditorialSection(BaseModel):
    heading: Optional[str] = None
    body: str
    photo_index: Optional[int] = None   # which photo belongs here


class EditorialContent(BaseModel):
    """Output of the editorial agent."""
    audience: str
    tone: str
    title_options: list[str] = Field(default_factory=list)
    subtitle_options: list[str] = Field(default_factory=list)
    hero_intro: str = ""
    sections: list[EditorialSection] = Field(default_factory=list)
    cta_suggestions: list[str] = Field(default_factory=list)
    photo_captions: dict[str, str] = Field(default_factory=dict)  # path → caption
    pull_quotes: list[str] = Field(default_factory=list)
    chosen_title: str = ""
    chosen_subtitle: str = ""


class ContentBlockType(str, Enum):
    hero = "hero"
    text = "text"
    image = "image"
    image_text = "image_text"
    quote = "quote"
    cta = "cta"
    divider = "divider"
    footer = "footer"


class ContentBlock(BaseModel):
    type: ContentBlockType
    order: int
    heading: Optional[str] = None
    body: Optional[str] = None
    image_path: Optional[str] = None
    image_alt: Optional[str] = None
    image_caption: Optional[str] = None
    cta_text: Optional[str] = None
    cta_url: Optional[str] = None
    pull_quote: Optional[str] = None
    design_hint: Optional[str] = None   # e.g. "full-width", "two-col"


class NewsletterMetadata(BaseModel):
    title: str
    subtitle: str
    audience: str
    tone: str
    school_name: str
    school_tagline: str
    accent_color: str
    logo_url: str
    issue_date: str
    story_priority: str = "standard"    # breaking / high / standard / feature


class NewsletterComposition(BaseModel):
    """Structured JSON ready for the rendering engine."""
    metadata: NewsletterMetadata
    blocks: list[ContentBlock] = Field(default_factory=list)
    plain_text_fallback: str = ""
    accessibility_summary: str = ""
    warnings: list[str] = Field(default_factory=list)


# ── Pipeline run state ────────────────────────────────────────────────────────

class PipelineRun(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    submission_id: str
    stage: PipelineStage = PipelineStage.intake
    transcript: Optional[TranscriptResult] = None
    image_analysis: Optional[ImageAnalysisResult] = None
    analysis: Optional[ContentAnalysis] = None
    research: Optional[ResearchPack] = None
    editorial: Optional[EditorialContent] = None
    composition: Optional[NewsletterComposition] = None
    rendered_html: Optional[str] = None
    rendered_eml: Optional[str] = None
    rendered_text: Optional[str] = None
    warnings: list[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None

    def to_db_row(self) -> dict:
        return {
            "id": self.id,
            "submission_id": self.submission_id,
            "stage": self.stage.value,
            "transcript_json": self.transcript.model_dump_json() if self.transcript else None,
            "image_analysis_json": self.image_analysis.model_dump_json() if self.image_analysis else None,
            "analysis_json": self.analysis.model_dump_json() if self.analysis else None,
            "research_json": self.research.model_dump_json() if self.research else None,
            "editorial_json": self.editorial.model_dump_json() if self.editorial else None,
            "composition_json": self.composition.model_dump_json() if self.composition else None,
            "rendered_html": self.rendered_html,
            "rendered_eml": self.rendered_eml,
            "rendered_text": self.rendered_text,
            "warnings_json": json.dumps(self.warnings),
            "error_message": self.error_message,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }

    @classmethod
    def from_db_row(cls, row: dict) -> "PipelineRun":
        def _parse(model_cls, raw):
            if not raw:
                return None
            return model_cls.model_validate_json(raw)

        return cls(
            id=row["id"],
            submission_id=row["submission_id"],
            stage=PipelineStage(row.get("stage", "intake")),
            transcript=_parse(TranscriptResult, row.get("transcript_json")),
            image_analysis=_parse(ImageAnalysisResult, row.get("image_analysis_json")),
            analysis=_parse(ContentAnalysis, row.get("analysis_json")),
            research=_parse(ResearchPack, row.get("research_json")),
            editorial=_parse(EditorialContent, row.get("editorial_json")),
            composition=_parse(NewsletterComposition, row.get("composition_json")),
            rendered_html=row.get("rendered_html"),
            rendered_eml=row.get("rendered_eml"),
            rendered_text=row.get("rendered_text"),
            warnings=json.loads(row.get("warnings_json", "[]")),
            error_message=row.get("error_message"),
            started_at=datetime.fromisoformat(row["started_at"]),
            completed_at=datetime.fromisoformat(row["completed_at"]) if row.get("completed_at") else None,
        )
