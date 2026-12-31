"""
Phase 5A Production Configuration Security Regression Tests
Covers Settings validation in production/development, disabled Swagger/ReDoc/OpenAPI
in production, and hardened docker-compose.prod.yml checks.
"""
from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from app.core.config import (
    DEFAULT_DEV_IDEMPOTENCY_SECRET,
    DEFAULT_DEV_SECRET_KEY,
    Settings,
)
from app.main import create_app

_VALID_PROD_KWARGS = {
    "ENVIRONMENT": "production",
    "DEBUG": False,
    "SECRET_KEY": "prod-jwt-secret-key-with-sufficient-entropy-32c",
    "ATLAS_IDEMPOTENCY_SECRET": "prod-idempotency-secret-with-entropy-32chars",
    "ATLAS_PASSPORT_SECRET_KEY": "prod-passport-hmac-secret-with-entropy-32c",
    "ATLAS_DATA_ENCRYPTION_KEY": "cHJvZC1kYXRhLWVuYy1rZXktMzJieXRlcy0wMDAwMDE=",
}


def test_production_rejects_default_secret_key():
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(**{**_VALID_PROD_KWARGS, "SECRET_KEY": DEFAULT_DEV_SECRET_KEY})


def test_production_rejects_default_idempotency_secret():
    with pytest.raises(ValueError, match="ATLAS_IDEMPOTENCY_SECRET"):
        Settings(**{**_VALID_PROD_KWARGS, "ATLAS_IDEMPOTENCY_SECRET": DEFAULT_DEV_IDEMPOTENCY_SECRET})


def test_production_rejects_short_secrets():
    with pytest.raises(ValueError, match="at least 32 characters"):
        Settings(**{**_VALID_PROD_KWARGS, "SECRET_KEY": "short-jwt-secret"})

    with pytest.raises(ValueError, match="at least 32 characters"):
        Settings(**{**_VALID_PROD_KWARGS, "ATLAS_IDEMPOTENCY_SECRET": "short-idem-secret"})

    with pytest.raises(ValueError, match="at least 32 characters"):
        Settings(**{**_VALID_PROD_KWARGS, "ATLAS_PASSPORT_SECRET_KEY": "short-passport-secret"})


def test_production_rejects_reused_secrets():
    shared = "reused-secret-key-across-purposes-32-chars"
    with pytest.raises(ValueError, match="distinct"):
        Settings(**{**_VALID_PROD_KWARGS, "SECRET_KEY": shared, "ATLAS_PASSPORT_SECRET_KEY": shared})

    with pytest.raises(ValueError, match="distinct"):
        Settings(**{**_VALID_PROD_KWARGS, "SECRET_KEY": shared, "ATLAS_IDEMPOTENCY_SECRET": shared})

    with pytest.raises(ValueError, match="distinct"):
        Settings(
            **{
                **_VALID_PROD_KWARGS,
                "ATLAS_IDEMPOTENCY_SECRET": shared,
                "ATLAS_PASSPORT_SECRET_KEY": shared,
            }
        )


def test_production_rejects_debug_true():
    with pytest.raises(ValueError, match="DEBUG must be False"):
        Settings(**{**_VALID_PROD_KWARGS, "DEBUG": True})


def test_production_accepts_valid_independent_secrets():
    cfg = Settings(**_VALID_PROD_KWARGS)
    assert cfg.ENVIRONMENT == "production"
    assert cfg.DEBUG is False
    assert cfg.passport_key == _VALID_PROD_KWARGS["ATLAS_PASSPORT_SECRET_KEY"]


def test_development_startup_continues_working():
    cfg = Settings(ENVIRONMENT="development", DEBUG=True, SECRET_KEY=DEFAULT_DEV_SECRET_KEY)
    assert cfg.ENVIRONMENT == "development"
    assert cfg.DEBUG is True
    assert cfg.SECRET_KEY == DEFAULT_DEV_SECRET_KEY
    assert cfg.passport_key != cfg.SECRET_KEY


@pytest.mark.asyncio
async def test_api_docs_disabled_in_production_and_enabled_in_development():
    prod_app = create_app(Settings(**_VALID_PROD_KWARGS))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=prod_app), base_url="http://test") as client:
        assert (await client.get("/api/docs")).status_code == 404
        assert (await client.get("/api/redoc")).status_code == 404
        assert (await client.get("/api/openapi.json")).status_code == 404

    dev_app = create_app(Settings(ENVIRONMENT="development"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=dev_app), base_url="http://test") as client:
        assert (await client.get("/api/docs")).status_code == 200
        assert (await client.get("/api/redoc")).status_code == 200
        assert (await client.get("/api/openapi.json")).status_code == 200


def test_docker_compose_prod_hardening_structure():
    compose_path = Path(__file__).resolve().parents[4] / "docker-compose.prod.yml"
    assert compose_path.exists()
    content = compose_path.read_text(encoding="utf-8")

    # Mandatory env vars without fallback passwords
    for required_var in (
        "POSTGRES_PASSWORD:?",
        "REDIS_PASSWORD:?",
        "SECRET_KEY:?",
        "ATLAS_PASSPORT_SECRET_KEY:?",
        "ATLAS_IDEMPOTENCY_SECRET:?",
    ):
        assert required_var in content

    assert "5432:5432" not in content
    assert "6379:6379" not in content
    assert "./backend:/app" not in content
    assert "./frontend:/app" not in content
    assert "internal: true" in content


def test_postgres_async_sync_url_normalization_and_neon_ssl(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_SYNC_URL", raising=False)
    neon_url = "postgresql://user:pass@ep-cool-host.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    cfg = Settings(ENVIRONMENT="development", DATABASE_URL=neon_url)
    assert cfg.async_database_url == "postgresql+asyncpg://user:pass@ep-cool-host.ap-southeast-1.aws.neon.tech/neondb"
    assert cfg.async_database_ssl is True
    assert cfg.sync_database_url == "postgresql+psycopg2://user:pass@ep-cool-host.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"

    # Legacy postgres:// scheme also normalizes cleanly
    legacy_cfg = Settings(ENVIRONMENT="development", DATABASE_URL="postgres://u:p@db.internal:5432/atlas")
    assert legacy_cfg.async_database_url == "postgresql+asyncpg://u:p@db.internal:5432/atlas"
    assert legacy_cfg.async_database_ssl is False
    assert legacy_cfg.sync_database_url == "postgresql+psycopg2://u:p@db.internal:5432/atlas"
