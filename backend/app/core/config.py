"""
ATLAS Backend — Core Configuration
Manages all environment-based settings with validation.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_DB_PATH = (ROOT_DIR / "data" / "atlas_persistent.db").as_posix()

DEFAULT_DEV_SECRET_KEY = "atlas-dev-secret-key-CHANGE-IN-PRODUCTION-at-least-32-chars"
DEFAULT_DEV_IDEMPOTENCY_SECRET = "atlas-dev-idempotency-secret-change-in-prod-32-chars"
DEFAULT_DEV_PASSPORT_KEY = "atlas-dev-passport-signing-key-CHANGE-IN-PRODUCTION-v1"
DEFAULT_DEV_DATA_ENCRYPTION_KEY = "YXRsYXMtZGV2LWZlcm5ldC1rZXktMzItYnl0ZXMtMDE="
BOOTSTRAP_BCRYPT_COST12_REGEX = re.compile(r"^\$2[aby]\$12\$[./A-Za-z0-9]{53}$")


def is_valid_bcrypt_cost12_hash(value: str | None) -> bool:
    """Verify value is a valid 60-character bcrypt Modular Crypt Format hash with cost factor 12."""
    if not value:
        return False
    return bool(BOOTSTRAP_BCRYPT_COST12_REGEX.match(value.strip()))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
    )

    # ── Application ──────────────────────────────────────────────────────────
    APP_NAME: str = "ATLAS"
    APP_VERSION: str = "1.0.0"
    APP_DESCRIPTION: str = "Autonomous Cloud Consequence Intelligence & Resilience Engineering System"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    HOST: str = "127.0.0.1"
    PORT: int = 8080

    # ── Security ─────────────────────────────────────────────────────────────
    SECRET_KEY: str = DEFAULT_DEV_SECRET_KEY
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ALGORITHM: str = "HS256"

    # ── Passport Cryptographic Secrets (Independent from JWT) ────────────────
    ATLAS_PASSPORT_SECRET_KEY: str | None = None
    ATLAS_PASSPORT_KEY_VERSION: str = "v1"
    ATLAS_PASSPORT_KEY_RING: str = "{}"

    # ── Idempotency Cryptographic Secrets (Independent from JWT/Passport) ────
    ATLAS_IDEMPOTENCY_SECRET: str = DEFAULT_DEV_IDEMPOTENCY_SECRET
    ATLAS_IDEMPOTENCY_KEY_VERSION: str = "v1"
    ATLAS_IDEMPOTENCY_KEY_RING: str = "{}"

    # ── Data Encryption Key (Independent Fernet Key for AWS External IDs) ────
    ATLAS_DATA_ENCRYPTION_KEY: str | None = None

    # ── Chaos Target Allowlist ───────────────────────────────────────────────
    ATLAS_CHAOS_ALLOWED_TARGETS: str = "mock-sandbox-*,atlas-isolated-test-*,staging-*"

    @property
    def chaos_allowed_targets_list(self) -> list[str]:
        return [t.strip() for t in self.ATLAS_CHAOS_ALLOWED_TARGETS.split(",") if t.strip()]

    # ── Database ─────────────────────────────────────────────────────────────
    DATABASE_URL: str = f"sqlite+aiosqlite:///{DEFAULT_DB_PATH}"
    DATABASE_SYNC_URL: str = f"sqlite:///{DEFAULT_DB_PATH}"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    @property
    def async_database_url(self) -> str:
        """
        Return a SQLAlchemy async-compatible database URL.
        Normalizes postgres://, postgresql://, and postgresql+psycopg2:// to
        postgresql+asyncpg:// and strips query params unsupported by asyncpg.
        """
        raw = (self.DATABASE_URL or "").strip()
        if "sqlite" in raw:
            return raw
        parts = urlsplit(raw)
        scheme = parts.scheme.lower()
        if scheme in ("postgres", "postgresql", "postgresql+psycopg2", "postgresql+asyncpg"):
            scheme = "postgresql+asyncpg"
        filtered_qs = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() not in ("sslmode", "channel_binding", "ssl")
        ]
        return urlunsplit((scheme, parts.netloc, parts.path, urlencode(filtered_qs), parts.fragment))

    @property
    def async_database_ssl(self) -> bool:
        """Determine whether asyncpg should enable TLS (e.g. Neon ?sslmode=require)."""
        raw = (self.DATABASE_URL or "").strip()
        if "sqlite" in raw:
            return False
        parts = urlsplit(raw)
        qs = {k.lower(): v.lower() for k, v in parse_qsl(parts.query, keep_blank_values=True)}
        if qs.get("sslmode") in ("require", "verify-ca", "verify-full", "prefer"):
            return True
        if qs.get("ssl") in ("true", "1", "require"):
            return True
        host = (parts.hostname or "").lower()
        return host.endswith(".neon.tech")

    @property
    def sync_database_url(self) -> str:
        """
        Return a synchronous SQLAlchemy URL for Alembic migrations.
        If DATABASE_SYNC_URL is still the SQLite default while DATABASE_URL points
        to PostgreSQL, derive postgresql+psycopg2:// from DATABASE_URL automatically.
        """
        raw_sync = (self.DATABASE_SYNC_URL or "").strip()
        raw_async = (self.DATABASE_URL or "").strip()
        default_sync = f"sqlite:///{DEFAULT_DB_PATH}"

        target = raw_sync
        if (not raw_sync or raw_sync == default_sync) and "sqlite" not in raw_async:
            target = raw_async

        if "sqlite" in target:
            return target

        parts = urlsplit(target)
        scheme = parts.scheme.lower()
        if scheme in ("postgres", "postgresql", "postgresql+asyncpg", "postgresql+psycopg2"):
            scheme = "postgresql+psycopg2"
        return urlunsplit((scheme, parts.netloc, parts.path, parts.query, parts.fragment))

    # ── Redis ─────────────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://:atlas_redis_secret@localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://:atlas_redis_secret@localhost:6379/1"

    # ── CORS ─────────────────────────────────────────────────────────────────
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://localhost:3005,http://localhost:8080,http://localhost:8085,http://127.0.0.1:5173,http://127.0.0.1:3000,http://127.0.0.1:3005,http://127.0.0.1:8080,http://127.0.0.1:8085"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]

    # ── AWS ───────────────────────────────────────────────────────────────────
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_DEFAULT_REGION: str = "us-east-1"
    AWS_S3_PASSPORT_BUCKET: str | None = None
    ATLAS_ALLOW_AMBIENT_IAM: bool = False

    @property
    def aws_configured(self) -> bool:
        return bool(self.AWS_ACCESS_KEY_ID and self.AWS_SECRET_ACCESS_KEY)

    # ── LLM ───────────────────────────────────────────────────────────────────
    LLM_PROVIDER: str = "none"
    LLM_API_KEY: str | None = None

    @property
    def llm_enabled(self) -> bool:
        return self.LLM_PROVIDER != "none" and bool(self.LLM_API_KEY)

    # ── Rate Limiting & Observability ─────────────────────────────────────────
    RATE_LIMIT_PER_MINUTE: int = 60
    RATE_LIMIT_BURST: int = 10
    ATLAS_METRICS_TOKEN: str | None = None

    # ── Temporary One-Time Env-Gated Admin Bootstrap (Option 2) ──────────────
    ATLAS_BOOTSTRAP_ADMIN_EMAIL: str | None = None
    ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH: SecretStr | None = None
    ATLAS_BOOTSTRAP_ADMIN_NAME: str = "ATLAS Administrator"
    ATLAS_BOOTSTRAP_ADMIN_TENANT_ID: str = "default"

    # ── File Upload ───────────────────────────────────────────────────────────
    MAX_UPLOAD_SIZE_MB: int = 10
    UPLOAD_DIR: str = "uploads"

    # ── Passport ──────────────────────────────────────────────────────────────
    PASSPORT_SIGNING_KEY: str | None = None

    @property
    def passport_key(self) -> str:
        """
        Resolve dedicated Passport signing key separately from JWT SECRET_KEY.
        Priority: ATLAS_PASSPORT_SECRET_KEY > PASSPORT_SIGNING_KEY > dev-only fallback.
        Never permits reusing JWT SECRET_KEY or missing dedicated key in production.
        """
        candidate = (
            (self.ATLAS_PASSPORT_SECRET_KEY or "").strip()
            or (self.PASSPORT_SIGNING_KEY or "").strip()
        )
        is_prod = self.ENVIRONMENT.strip().lower() == "production"
        if candidate:
            if is_prod and candidate == self.SECRET_KEY:
                raise ValueError(
                    "ATLAS_PASSPORT_SECRET_KEY must be distinct from JWT SECRET_KEY in production."
                )
            return candidate
        if is_prod:
            raise ValueError(
                "ATLAS_PASSPORT_SECRET_KEY must be explicitly configured in production."
            )
        return DEFAULT_DEV_PASSPORT_KEY

    @property
    def data_encryption_key(self) -> str:
        """
        Resolve dedicated Fernet encryption key for sensitive DB fields (e.g. AWS External ID).
        Never reuses JWT, Idempotency, or Passport secrets.
        """
        from cryptography.fernet import Fernet

        is_prod = self.ENVIRONMENT.strip().lower() == "production"
        candidate = (self.ATLAS_DATA_ENCRYPTION_KEY or "").strip()
        if candidate:
            try:
                Fernet(candidate.encode("utf-8"))
            except Exception as exc:
                raise ValueError(
                    "ATLAS_DATA_ENCRYPTION_KEY must be a valid 32-byte URL-safe base64 Fernet key."
                ) from exc
            if is_prod and candidate in {
                self.SECRET_KEY.strip(),
                self.ATLAS_IDEMPOTENCY_SECRET.strip(),
                self.passport_key.strip(),
            }:
                raise ValueError(
                    "ATLAS_DATA_ENCRYPTION_KEY must be distinct from all other secrets in production."
                )
            return candidate
        if is_prod:
            raise ValueError(
                "ATLAS_DATA_ENCRYPTION_KEY must be explicitly configured in production."
            )
        return DEFAULT_DEV_DATA_ENCRYPTION_KEY

    @field_validator("ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH", mode="after")
    @classmethod
    def validate_bootstrap_password_hash(cls, v: SecretStr | None) -> SecretStr | None:
        if v is None:
            return None
        raw = v.get_secret_value().strip()
        if not raw:
            return None
        if not is_valid_bcrypt_cost12_hash(raw):
            raise ValueError(
                "ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH must be a valid bcrypt cost-12 hash (plaintext or other algorithms/costs are rejected)."
            )
        return SecretStr(raw)

    @property
    def bootstrap_admin_password_hash_value(self) -> str:
        """Safely unwrap ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH without logging or repr exposure."""
        if self.ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH is None:
            return ""
        if hasattr(self.ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH, "get_secret_value"):
            return self.ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH.get_secret_value().strip()
        return str(self.ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH).strip()

    @property
    def bootstrap_admin_configured(self) -> bool:
        """True only when both temporary env-gated bootstrap fields are present."""
        return bool(
            (self.ATLAS_BOOTSTRAP_ADMIN_EMAIL or "").strip()
            and self.bootstrap_admin_password_hash_value
        )

    @model_validator(mode="after")
    def validate_production_security(self) -> Settings:
        """Fail closed on invalid bootstrap env vars, invalid encryption keys, or insecure production config."""
        # Always validate ATLAS_DATA_ENCRYPTION_KEY format at startup if explicitly provided
        if (self.ATLAS_DATA_ENCRYPTION_KEY or "").strip():
            _ = self.data_encryption_key

        boot_email = (self.ATLAS_BOOTSTRAP_ADMIN_EMAIL or "").strip()
        boot_hash = self.bootstrap_admin_password_hash_value
        if bool(boot_email) != bool(boot_hash):
            raise ValueError(
                "Both ATLAS_BOOTSTRAP_ADMIN_EMAIL and ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH must be set together."
            )
        if boot_email and boot_hash:
            if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", boot_email):
                raise ValueError("ATLAS_BOOTSTRAP_ADMIN_EMAIL is not a valid email address.")
            if not is_valid_bcrypt_cost12_hash(boot_hash):
                raise ValueError(
                    "ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH must be a valid bcrypt cost-12 hash (plaintext or other algorithms/costs are rejected)."
                )
            boot_tenant = (self.ATLAS_BOOTSTRAP_ADMIN_TENANT_ID or "").strip()
            if not boot_tenant or len(boot_tenant) > 64 or boot_tenant == "__orphaned__":
                raise ValueError("ATLAS_BOOTSTRAP_ADMIN_TENANT_ID is invalid.")
            boot_name = (self.ATLAS_BOOTSTRAP_ADMIN_NAME or "").strip()
            if len(boot_name) < 2 or len(boot_name) > 255:
                raise ValueError("ATLAS_BOOTSTRAP_ADMIN_NAME must be between 2 and 255 characters.")

        if self.ENVIRONMENT.strip().lower() != "production":
            return self

        if self.DEBUG:
            raise ValueError("DEBUG must be False when ENVIRONMENT=production.")

        jwt_key = (self.SECRET_KEY or "").strip()
        if not jwt_key or jwt_key == DEFAULT_DEV_SECRET_KEY or "change-in-prod" in jwt_key.lower():
            raise ValueError("SECRET_KEY must not use a development default in production.")
        if len(jwt_key) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters in production.")

        idem_key = (self.ATLAS_IDEMPOTENCY_SECRET or "").strip()
        if not idem_key or idem_key == DEFAULT_DEV_IDEMPOTENCY_SECRET or "change-in-prod" in idem_key.lower():
            raise ValueError("ATLAS_IDEMPOTENCY_SECRET must not use a development default in production.")
        if len(idem_key) < 32:
            raise ValueError("ATLAS_IDEMPOTENCY_SECRET must be at least 32 characters in production.")

        pass_key = self.passport_key.strip()
        if pass_key == DEFAULT_DEV_PASSPORT_KEY or "change-in-prod" in pass_key.lower():
            raise ValueError("ATLAS_PASSPORT_SECRET_KEY must not use a development default in production.")
        if len(pass_key) < 32:
            raise ValueError("ATLAS_PASSPORT_SECRET_KEY must be at least 32 characters in production.")

        enc_key = self.data_encryption_key.strip()
        if enc_key == DEFAULT_DEV_DATA_ENCRYPTION_KEY:
            raise ValueError("ATLAS_DATA_ENCRYPTION_KEY must not use a development default in production.")

        if len({jwt_key, idem_key, pass_key, enc_key}) != 4:
            raise ValueError(
                "SECRET_KEY, ATLAS_IDEMPOTENCY_SECRET, ATLAS_PASSPORT_SECRET_KEY, and ATLAS_DATA_ENCRYPTION_KEY must be distinct in production."
            )

        if any(origin == "*" for origin in self.cors_origins_list):
            raise ValueError("Wildcard CORS origin '*' is not permitted in production.")

        return self


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton — call this everywhere."""
    return Settings()

