"""
ATLAS Backend — Core Configuration
Manages all environment-based settings with validation.
"""
from __future__ import annotations

from functools import lru_cache
from typing import List, Optional

from pydantic import field_validator, AnyHttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────────────
    APP_NAME: str = "ATLAS"
    APP_VERSION: str = "1.0.0"
    APP_DESCRIPTION: str = "Autonomous Cloud Consequence Intelligence & Resilience Engineering System"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # ── Security ─────────────────────────────────────────────────────────────
    SECRET_KEY: str = "atlas-dev-secret-key-CHANGE-IN-PRODUCTION-at-least-32-chars"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ALGORITHM: str = "HS256"

    # ── Database ─────────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://atlas_user:atlas_secret_change_in_production@localhost:5432/atlas"
    DATABASE_SYNC_URL: str = "postgresql+psycopg2://atlas_user:atlas_secret_change_in_production@localhost:5432/atlas"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    # ── Redis ─────────────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://:atlas_redis_secret@localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://:atlas_redis_secret@localhost:6379/1"

    # ── CORS ─────────────────────────────────────────────────────────────────
    CORS_ORIGINS: str = "http://localhost:3000"

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]

    # ── AWS ───────────────────────────────────────────────────────────────────
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_DEFAULT_REGION: str = "us-east-1"
    AWS_S3_PASSPORT_BUCKET: Optional[str] = None

    @property
    def aws_configured(self) -> bool:
        return bool(self.AWS_ACCESS_KEY_ID and self.AWS_SECRET_ACCESS_KEY)

    # ── LLM ───────────────────────────────────────────────────────────────────
    LLM_PROVIDER: str = "none"
    LLM_API_KEY: Optional[str] = None

    @property
    def llm_enabled(self) -> bool:
        return self.LLM_PROVIDER != "none" and bool(self.LLM_API_KEY)

    # ── Rate Limiting ─────────────────────────────────────────────────────────
    RATE_LIMIT_PER_MINUTE: int = 60
    RATE_LIMIT_BURST: int = 10

    # ── File Upload ───────────────────────────────────────────────────────────
    MAX_UPLOAD_SIZE_MB: int = 10
    UPLOAD_DIR: str = "uploads"

    # ── Passport ──────────────────────────────────────────────────────────────
    PASSPORT_SIGNING_KEY: Optional[str] = None

    @property
    def passport_key(self) -> str:
        """Use dedicated key or fall back to SECRET_KEY (development only)."""
        return self.PASSPORT_SIGNING_KEY or self.SECRET_KEY


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton — call this everywhere."""
    return Settings()

