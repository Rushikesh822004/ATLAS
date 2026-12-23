"""
ATLAS Backend — Authenticated Field Encryption Utility
Provides Fernet (AES-128-CBC + HMAC-SHA256) authenticated encryption for sensitive
fields such as AWS STS External IDs using ATLAS_DATA_ENCRYPTION_KEY.
"""
from __future__ import annotations

from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def validate_fernet_key(key: str) -> Fernet:
    """Validate and construct a Fernet instance without logging key material."""
    if not key or not key.strip():
        raise ValueError("ATLAS_DATA_ENCRYPTION_KEY is empty.")
    try:
        return Fernet(key.strip().encode("utf-8"))
    except Exception as exc:
        raise ValueError(
            "ATLAS_DATA_ENCRYPTION_KEY must be a valid 32-byte URL-safe base64 Fernet key."
        ) from exc


def encrypt_secret(plaintext: str | None, key: str | None = None) -> str | None:
    """Encrypt a non-empty secret string using authenticated Fernet encryption."""
    if plaintext is None:
        return None
    stripped = plaintext.strip()
    if not stripped:
        return None
    resolved_key = key if key is not None else get_settings().data_encryption_key
    fernet = validate_fernet_key(resolved_key)
    return fernet.encrypt(stripped.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str | None, key: str | None = None) -> str | None:
    """Decrypt a Fernet-encrypted secret string. Raises ValueError on tampering or wrong key."""
    if ciphertext is None:
        return None
    stripped = ciphertext.strip()
    if not stripped:
        return None
    resolved_key = key if key is not None else get_settings().data_encryption_key
    fernet = validate_fernet_key(resolved_key)
    try:
        return fernet.decrypt(stripped.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt encrypted secret with configured key.") from exc


def resolve_aws_external_id(conn: Any, key: str | None = None) -> str | None:
    """
    Resolve an AWSConnection's External ID for STS AssumeRole.
    Prefers encrypted storage; never falls back to plaintext in production.
    """
    encrypted = getattr(conn, "external_id_encrypted", None)
    if encrypted:
        return decrypt_secret(encrypted, key=key)

    legacy_plain = getattr(conn, "external_id", None)
    if legacy_plain and str(legacy_plain).strip():
        settings = get_settings()
        if settings.ENVIRONMENT.strip().lower() == "production":
            raise ValueError(
                "Plaintext AWS external_id is not permitted in production; run migration 006."
            )
        return str(legacy_plain).strip()

    return None
