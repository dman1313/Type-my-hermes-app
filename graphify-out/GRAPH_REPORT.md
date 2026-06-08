# Graph Report - .  (2026-06-08)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 296 nodes · 715 edges · 23 communities (21 shown, 2 thin omitted)
- Extraction: 84% EXTRACTED · 16% INFERRED · 0% AMBIGUOUS · INFERRED: 113 edges (avg confidence: 0.5)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `6c35b6bd`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- [[_COMMUNITY_Community 0|Community 0]]
- [[_COMMUNITY_Community 1|Community 1]]
- [[_COMMUNITY_Community 2|Community 2]]
- [[_COMMUNITY_Community 3|Community 3]]
- [[_COMMUNITY_Community 4|Community 4]]
- [[_COMMUNITY_Community 5|Community 5]]
- [[_COMMUNITY_Community 6|Community 6]]
- [[_COMMUNITY_Community 7|Community 7]]
- [[_COMMUNITY_Community 8|Community 8]]
- [[_COMMUNITY_Community 9|Community 9]]
- [[_COMMUNITY_Community 10|Community 10]]
- [[_COMMUNITY_Community 11|Community 11]]
- [[_COMMUNITY_Community 12|Community 12]]
- [[_COMMUNITY_Community 13|Community 13]]

## God Nodes (most connected - your core abstractions)
1. `Submission` - 44 edges
2. `BaseAgent` - 37 edges
3. `AudienceType` - 22 edges
4. `run_pipeline()` - 22 edges
5. `get_pipeline_run()` - 20 edges
6. `NewsletterType` - 18 edges
7. `HTMLRenderer` - 18 edges
8. `EMLRenderer` - 17 edges
9. `SubmissionStatus` - 16 edges
10. `CompositionAgent` - 15 edges

## Surprising Connections (you probably didn't know these)
- `test_content_extraction_agent()` --calls--> `ContentExtractionAgent`  [EXTRACTED]
  tests/test_pipeline.py → hermes/agents/content_extraction.py
- `test_editorial_agent()` --calls--> `EditorialAgent`  [EXTRACTED]
  tests/test_pipeline.py → hermes/agents/editorial.py
- `sample_transcript()` --calls--> `TranscriptSegment`  [EXTRACTED]
  tests/test_pipeline.py → hermes/models/pipeline.py
- `test_composition_agent()` --calls--> `CompositionAgent`  [EXTRACTED]
  tests/test_pipeline.py → hermes/agents/composition.py
- `test_content_extraction_with_vision()` --calls--> `ContentExtractionAgent`  [EXTRACTED]
  tests/test_pipeline.py → hermes/agents/content_extraction.py

## Import Cycles
- 1-file cycle: `hermes/api/main.py -> hermes/api/main.py`

## Communities (23 total, 2 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.07
Nodes (40): get_pipeline_run(), Environment, NewsletterComposition, Path, NewsletterComposition, MIMEMultipart, EMLRenderer, Optional EML export.  Wraps the HTML newsletter in a standards-compliant MIME em (+32 more)

### Community 1 - "Community 1"
Cohesion: 0.09
Nodes (34): Stage 6 — Newsletter composition agent.  Converts editorial content into a fully, Stage 5 — Editorial agent.  Rewrites the source material for the target audience, Stage 4 — Research agent.  Optionally enriches the story with 1–3 relevant exter, BaseModel, ContentAnalysis, ContentBlock, EditorialContent, EditorialSection (+26 more)

### Community 2 - "Community 2"
Cohesion: 0.11
Nodes (34): BaseAgent, get_anthropic_client(), Base agent class and shared Claude client., Shared infrastructure for all Claude-powered agents., CompositionAgent, Converts editorial content into structured newsletter blocks., EditorialAgent, Rewrites source material for the target audience. (+26 more)

### Community 3 - "Community 3"
Cohesion: 0.14
Nodes (34): Application, AudienceType, Persist raw bytes and return the saved path., save_bytes(), DEFAULT_TYPE, Enum, Submission, ContentBlockType (+26 more)

### Community 4 - "Community 4"
Cohesion: 0.13
Nodes (21): ContentExtractionAgent, Stage 3 — Content extraction agent.  Analyses the transcript (and optional capti, Extracts structured story elements from a transcript., Stage 2 — Transcription agent.  Converts a voice note (any format Whisper accept, Transcribes audio using OpenAI Whisper API., Fallback when no API key is configured., TranscriptionAgent, update_submission_status() (+13 more)

### Community 5 - "Community 5"
Cohesion: 0.17
Nodes (23): Connection, get_db(), get_pipeline_run_by_submission(), get_submission(), insert_pipeline_run(), insert_submission(), _json(), list_submissions() (+15 more)

### Community 6 - "Community 6"
Cohesion: 0.24
Nodes (9): _encode_image(), ImageAnalysisAgent, Stage 2b — Image analysis agent (Claude Vision).  Runs in parallel with transcri, Return (base64_data, media_type) for a local image file., Analyses photos using Claude Vision and returns structured descriptions., ImageAnalysisResult, Path, test_image_analysis_agent_missing_files() (+1 more)

### Community 7 - "Community 7"
Cohesion: 0.24
Nodes (11): file_hash(), media_url(), Media file storage utilities., Copy an existing file into the submission directory., Return all media files for a submission., Build a URL for a stored media file., SHA-256 fingerprint of a file (for deduplication)., save_file() (+3 more)

### Community 8 - "Community 8"
Cohesion: 0.28
Nodes (5): Pull the first tool_use block's input dict., Pull the first text block., Parse JSON from first text block., Any, Message

### Community 9 - "Community 9"
Cohesion: 0.25
Nodes (6): BaseSettings, get_settings(), Application configuration via pydantic-settings., Filesystem path for SQLite file., Settings, Path

### Community 10 - "Community 10"
Cohesion: 0.43
Nodes (5): Performs lightweight web research to enrich the story context., ResearchAgent, ContentAnalysis, ResearchPack, ResearchFinding

### Community 11 - "Community 11"
Cohesion: 0.39
Nodes (7): create_app(), lifespan(), FastAPI application entry point., init_db(), Create tables and ensure the db directory exists., FastAPI, build_application()

## Knowledge Gaps
- **7 isolated node(s):** `AsyncAnthropic`, `Path`, `Connection`, `Any`, `NewsletterComposition` (+2 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **2 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Submission` connect `Community 2` to `Community 1`, `Community 3`, `Community 4`, `Community 5`?**
  _High betweenness centrality (0.171) - this node is a cross-community bridge._
- **Why does `BaseAgent` connect `Community 2` to `Community 1`, `Community 4`, `Community 6`, `Community 8`, `Community 10`?**
  _High betweenness centrality (0.138) - this node is a cross-community bridge._
- **Why does `run_pipeline()` connect `Community 4` to `Community 0`, `Community 1`, `Community 2`, `Community 3`, `Community 5`, `Community 6`, `Community 10`?**
  _High betweenness centrality (0.101) - this node is a cross-community bridge._
- **Are the 29 inferred relationships involving `Submission` (e.g. with `CompositionAgent` and `ContentExtractionAgent`) actually correct?**
  _`Submission` has 29 INFERRED edges - model-reasoned connections that need verification._
- **Are the 25 inferred relationships involving `BaseAgent` (e.g. with `CompositionAgent` and `ContentExtractionAgent`) actually correct?**
  _`BaseAgent` has 25 INFERRED edges - model-reasoned connections that need verification._
- **Are the 11 inferred relationships involving `AudienceType` (e.g. with `Application` and `AudienceType`) actually correct?**
  _`AudienceType` has 11 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Hermes — Agent-first newsletter production platform.`, `AsyncAnthropic`, `Base agent class and shared Claude client.` to the rest of the system?**
  _78 weakly-connected nodes found - possible documentation gaps or missing edges._