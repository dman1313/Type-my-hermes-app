"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from hermes.core.config import settings
from hermes.core.database import init_db

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    await init_db()
    logger.info("Hermes started — env=%s base_url=%s", settings.app_env, settings.app_base_url)

    # Register newsletter Telegram webhook
    if settings.telegram_bot_token:
        try:
            from hermes.telegram.bot import build_application
            tg_app = build_application()
            app.state.tg_app = tg_app
            await tg_app.initialize()
            await tg_app.bot.set_webhook(
                url=settings.telegram_webhook_url,
                allowed_updates=["message"],
            )
            logger.info("Telegram webhook registered at %s", settings.telegram_webhook_url)
        except Exception as exc:
            logger.warning("Telegram setup failed: %s", exc)
    else:
        logger.info("No TELEGRAM_BOT_TOKEN — Telegram intake disabled")

    # Register admissions Telegram webhook
    if settings.admissions_bot_token:
        try:
            from hermes.admissions.bot import build_admissions_application
            adm_app = build_admissions_application()
            app.state.adm_app = adm_app
            await adm_app.initialize()
            await adm_app.bot.set_webhook(
                url=settings.admissions_webhook_url,
                allowed_updates=["message", "callback_query"],
            )
            logger.info("Admissions webhook registered at %s", settings.admissions_webhook_url)
        except Exception as exc:
            logger.warning("Admissions bot setup failed: %s", exc)
    else:
        logger.info("No ADMISSIONS_BOT_TOKEN — admissions bot disabled")

    yield

    # Shutdown
    for attr in ("tg_app", "adm_app"):
        if hasattr(app.state, attr):
            try:
                await getattr(app.state, attr).shutdown()
            except Exception:
                pass


def create_app() -> FastAPI:
    app = FastAPI(
        title="Hermes Newsletter Platform",
        description="Agent-first newsletter production from Telegram voice notes.",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ───────────────────────────────────────────────────────────────
    from hermes.api.routes.submissions import router as sub_router
    from hermes.api.routes.pipeline import router as pipe_router
    from hermes.api.routes.review import router as review_router
    from hermes.api.routes.admissions import router as admissions_router

    app.include_router(sub_router)
    app.include_router(pipe_router)
    app.include_router(review_router)
    app.include_router(admissions_router)

    # ── Telegram webhook endpoints ────────────────────────────────────────────
    @app.post(settings.telegram_webhook_path, include_in_schema=False)
    async def telegram_webhook(request: Request):
        if not hasattr(request.app.state, "tg_app"):
            return JSONResponse({"ok": False, "error": "Telegram not configured"}, status_code=503)
        import json
        from telegram import Update
        tg_app = request.app.state.tg_app
        body = await request.body()
        update = Update.de_json(json.loads(body), tg_app.bot)
        await tg_app.process_update(update)
        return JSONResponse({"ok": True})

    @app.post(settings.admissions_webhook_path, include_in_schema=False)
    async def admissions_webhook(request: Request):
        if not hasattr(request.app.state, "adm_app"):
            return JSONResponse({"ok": False, "error": "Admissions bot not configured"}, status_code=503)
        import json
        from telegram import Update
        adm_app = request.app.state.adm_app
        body = await request.body()
        update = Update.de_json(json.loads(body), adm_app.bot)
        await adm_app.process_update(update)
        return JSONResponse({"ok": True})

    # ── Media file serving ────────────────────────────────────────────────────
    media_dir = settings.media_dir
    media_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media", StaticFiles(directory=str(media_dir)), name="media")

    # ── Static assets (review UI) ─────────────────────────────────────────────
    static_dir = Path(__file__).parent / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # ── Web intake form ───────────────────────────────────────────────────────
    @app.get("/", include_in_schema=False, response_class=HTMLResponse)
    async def intake_form():
        page = static_dir / "intake.html"
        if page.exists():
            return HTMLResponse(content=page.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>Hermes</h1><p><a href='/docs'>API docs</a></p>")

    # ── Health check ──────────────────────────────────────────────────────────
    @app.get("/health", include_in_schema=False)
    async def health():
        return {"status": "ok", "version": "0.1.0"}

    return app


app = create_app()
