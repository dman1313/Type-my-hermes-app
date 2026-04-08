# Hermes — Agent-First Newsletter Production Platform

> Send a Telegram voice note and photos. Receive a polished, review-ready newsletter.

---

## Architecture overview

```
Telegram (voice note + photos)
        │
        ▼
┌─────────────────────────────────────────────────────────┐
│                     INTAKE LAYER                        │
│  Telegram Bot (python-telegram-bot)                     │
│  ─ groups media, stores files, creates Submission       │
└─────────────────────────────────────────────────────────┘
        │  Submission object
        ▼
┌─────────────────────────────────────────────────────────┐
│                    AGENT PIPELINE                       │
│                                                         │
│  1. TranscriptionAgent  → OpenAI Whisper                │
│  2. ContentExtractionAgent → Claude (tool use)          │
│  3. ResearchAgent       → Tavily + Claude synthesis     │
│  4. EditorialAgent      → Claude (audience rewrite)     │
│  5. CompositionAgent    → Claude (structured blocks)    │
└─────────────────────────────────────────────────────────┘
        │  NewsletterComposition JSON
        ▼
┌─────────────────────────────────────────────────────────┐
│                  RENDERING LAYER                        │
│  HTMLRenderer (Jinja2) → responsive email HTML          │
│  EMLRenderer           → .eml for desktop clients       │
└─────────────────────────────────────────────────────────┘
        │  HTML + EML
        ▼
┌─────────────────────────────────────────────────────────┐
│                HUMAN REVIEW INTERFACE                   │
│  FastAPI + single-page HTML review UI                   │
│  ─ preview, edit title, approve, download               │
└─────────────────────────────────────────────────────────┘
```

---

## Recommended stack

| Layer | Technology |
|---|---|
| API server | FastAPI + Uvicorn |
| Agents | Anthropic Claude (`claude-sonnet-4-6`) via tool use |
| Transcription | OpenAI Whisper API |
| Research | Tavily search API |
| Telegram | python-telegram-bot v20 (async webhook) |
| Email templates | Jinja2 |
| Database | SQLite via aiosqlite (upgrade to Postgres for prod) |
| File storage | Local disk (upgrade to S3/GCS for prod) |
| Frontend | Vanilla HTML/JS (no build step) |
| Container | Docker + Docker Compose |

---

## Folder structure

```
hermes/
├── agents/
│   ├── base.py                  # shared Claude client, helpers
│   ├── transcription.py         # Stage 2: Whisper transcription
│   ├── content_extraction.py    # Stage 3: story understanding
│   ├── research.py              # Stage 4: Tavily + synthesis
│   ├── editorial.py             # Stage 5: audience rewrite
│   └── composition.py          # Stage 6: structured blocks
├── api/
│   ├── main.py                  # FastAPI app, lifespan, webhook
│   ├── routes/
│   │   ├── submissions.py       # CRUD + manual trigger
│   │   ├── pipeline.py          # stage inspection endpoints
│   │   └── review.py           # review UI, approve, download
│   └── static/
│       └── review.html          # human review SPA
├── core/
│   ├── config.py                # pydantic-settings
│   ├── database.py              # SQLite schema + async CRUD
│   └── storage.py               # media file helpers
├── models/
│   ├── submission.py            # intake schema
│   └── pipeline.py              # stage output schemas
├── pipeline/
│   └── runner.py                # pipeline orchestrator
├── rendering/
│   ├── html_renderer.py         # Jinja2 → HTML email
│   ├── eml_renderer.py          # MIME .eml export
│   └── templates/
│       └── newsletter.html.j2   # responsive email template
└── telegram/
    └── bot.py                   # bot handlers, media grouping
```

---

## Setup instructions

### 1. Clone and install

```bash
git clone <repo>
cd Type-my-hermes-app
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and fill in:

| Variable | Description |
|---|---|
| `ANTHROPIC_API_KEY` | Get from console.anthropic.com |
| `OPENAI_API_KEY` | Get from platform.openai.com (for Whisper) |
| `TAVILY_API_KEY` | Get from tavily.com (free tier available) |
| `TELEGRAM_BOT_TOKEN` | Create a bot via [@BotFather](https://t.me/BotFather) |
| `APP_BASE_URL` | Your public URL (use ngrok for local dev) |
| `SCHOOL_NAME` | Your school's name |

### 3. Run locally

```bash
python run.py --reload
```

API available at `http://localhost:8000`  
API docs at `http://localhost:8000/docs`

### 4. Telegram webhook (local dev)

Use [ngrok](https://ngrok.com) to expose localhost:

```bash
ngrok http 8000
```

Set `APP_BASE_URL=https://xxxx.ngrok.io` in `.env` and restart.  
The server auto-registers the webhook on startup.

### 5. Run with Docker

```bash
docker-compose up --build
```

### 6. Run tests

```bash
pytest -v
```

---

## Usage

### Via Telegram

1. Start a chat with your bot (`/start`)
2. Send a voice note describing the story
3. Send one or more photos (can be in same message)
4. Optionally add a caption with audience/type tags:
   - Audience: `#parents` `#staff` `#community` `#board` `#donors`
   - Type: `#full` `#section` `#update` `#feature`
5. The bot will reply with a review link when ready

### Via HTTP API (for testing)

```bash
# Create a text-only submission and run pipeline
curl -X POST http://localhost:8000/submissions/ \
  -F "caption=The Year 5 science fair was a huge success!" \
  -F "audience=parents" \
  -F "newsletter_type=section"

# Trigger pipeline manually
curl -X POST http://localhost:8000/submissions/{id}/run

# Open review page
open http://localhost:8000/review/{run_id}
```

---

## Input / output schemas

### Submission input

```json
{
  "id": "uuid",
  "telegram_chat_id": 12345,
  "voice_note_path": "/data/media/sub-id/voice.ogg",
  "photo_paths": ["/data/media/sub-id/photo_1.jpg"],
  "caption_text": "The science fair was amazing!",
  "target_audience": "parents",
  "newsletter_type": "section"
}
```

### NewsletterComposition output (to renderer)

```json
{
  "metadata": {
    "title": "Science Fair Shines",
    "subtitle": "Year 5 wows the crowd",
    "audience": "parents",
    "tone": "warm and celebratory",
    "school_name": "Our School",
    "accent_color": "#1a5276",
    "issue_date": "2026-04-08"
  },
  "blocks": [
    { "type": "hero", "order": 0, "heading": "Science Fair Shines", "body": "...", "image_path": "..." },
    { "type": "text", "order": 1, "heading": "Highlights", "body": "..." },
    { "type": "quote", "order": 2, "pull_quote": "The children worked so hard." },
    { "type": "cta", "order": 3, "cta_text": "See more photos", "body": "..." },
    { "type": "footer", "order": 4, "body": "© 2026 Our School" }
  ],
  "plain_text_fallback": "...",
  "warnings": []
}
```

---

## Human review interface

The review page (`/review/{run_id}`) provides:

- **Left panel**: pipeline stage progress, warnings, metadata, transcript, story analysis, research context, alternative title options, title/subtitle editor
- **Right panel**: live iframe preview of the rendered HTML email
- **Top bar**: stage badge, download HTML, download EML, Approve button

Actions available:
- Edit the title and subtitle → re-renders instantly
- Click an alternative title to populate the editor
- Download HTML for external email tools
- Download EML to open in Outlook / Apple Mail
- Approve to mark as ready for sending

---

## Diagnostics and quality checks

The pipeline automatically produces warnings for:

- Low transcript confidence (< 60%)
- No photos provided (text-only output)
- Missing title alternatives
- Low content extraction confidence

All warnings surface in the review interface.

---

## Audience rewrite system

The editorial agent supports 6 audience profiles:

| Audience | Tone |
|---|---|
| `parents` | Warm, clear, community-oriented |
| `staff` | Professional, collegial |
| `community` | Balanced, accessible |
| `board` | Formal, data-informed |
| `donors` | Impact-focused, appreciative |
| `prospective` | Inviting, aspirational |

---

## Roadmap for multi-agent scaling

### Near-term (v0.2)
- [ ] Parallel research + editorial agents (asyncio.gather)
- [ ] Multiple audience versions from a single submission
- [ ] Image captioning via Claude Vision
- [ ] Web intake form (no Telegram required)

### Medium-term (v0.3)
- [ ] PostgreSQL + S3 for production storage
- [ ] Email delivery integration (SendGrid / Mailchimp)
- [ ] Newsletter template library
- [ ] Submission history dashboard

### Long-term (v1.0)
- [ ] Multi-agent orchestration with handoffs
- [ ] Learning from approval patterns
- [ ] Brand voice fine-tuning per school
- [ ] Scheduled newsletter assembly (weekly digest)
- [ ] Analytics: open rates fed back to editorial agent
