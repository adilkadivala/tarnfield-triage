"""Runtime settings. Everything is overridable by environment variables (see .env.example)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Claude
    anthropic_api_key: str = ""
    model: str = "claude-opus-5-6"
    # Opus 5.6 list price, USD per million tokens. Used for the spend ledger.
    price_input_per_mtok: float = 4.0
    price_output_per_mtok: float = 20.0
    use_fallbacks: bool = True
    llm_enabled: bool = True

    # Spend caps for the public demo
    daily_budget_usd: float = 5.0
    runs_per_user_per_day: int = 3
    max_upload_mb: int = 10
    max_upload_files: int = 6
    max_pdf_pages: int = 25

    # Storage
    database_path: str = str(DATA_DIR / "tarnfield.sqlite")
    uploads_dir: str = str(DATA_DIR / "uploads")

    # Auth
    session_secret: str = "dev-only-change-me"
    demo_password: str = "tarnfield-demo"
    secure_cookies: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
