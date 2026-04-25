"""Application configuration via pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────────────
    app_env: Literal["development", "production", "test"] = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_base_url: str = "http://localhost:8000"
    secret_key: str = "change-me"

    # ── Storage ───────────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./data/db/hermes.db"
    media_dir: Path = Path("./data/media")

    # ── Telegram ──────────────────────────────────────────────────────────────
    telegram_bot_token: str = ""
    telegram_webhook_path: str = "/telegram/webhook"

    # ── Admissions bot ────────────────────────────────────────────────────────
    admissions_bot_token: str = ""
    admissions_webhook_path: str = "/admissions/webhook"
    admissions_staff_chat_id: str = ""  # optional: Telegram chat to notify on new lead

    # ── AI ────────────────────────────────────────────────────────────────────
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"

    # ── Research ──────────────────────────────────────────────────────────────
    tavily_api_key: str = ""

    # ── Newsletter branding ───────────────────────────────────────────────────
    school_name: str = "Our School"
    school_tagline: str = "Learning Together"
    school_accent_color: str = "#1a5276"
    school_logo_url: str = ""
    default_audience: str = "parents"
    default_newsletter_type: str = "section"

    @property
    def telegram_webhook_url(self) -> str:
        return f"{self.app_base_url}{self.telegram_webhook_path}"

    @property
    def admissions_webhook_url(self) -> str:
        return f"{self.app_base_url}{self.admissions_webhook_path}"

    @property
    def db_path(self) -> Path:
        """Filesystem path for SQLite file."""
        raw = self.database_url.replace("sqlite+aiosqlite:///", "")
        return Path(raw)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
