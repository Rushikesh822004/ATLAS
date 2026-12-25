"""
ATLAS — Secure One-Time Production Admin Bootstrap CLI & Env-Gated Startup Helper
Creates the very first Admin user atomically using a fixed PostgreSQL transaction
advisory lock and refuses execution if any user already exists.

Usage (from D:\\ATLAS\\backend):
    python -m app.cli.bootstrap_admin
    python -m app.cli.bootstrap_admin --hash-only
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from collections.abc import Callable

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings, is_valid_bcrypt_cost12_hash
from app.core.database import AsyncSessionLocal, engine
from app.core.logging import get_logger
from app.core.security import hash_password
from app.models import User, UserRole
from app.schemas import validate_email_address, validate_password_complexity
from app.services.audit import record_audit_event

logger = get_logger(__name__)

# Fixed advisory lock key shared across local CLI and Render startup bootstrap
BOOTSTRAP_ADVISORY_LOCK_KEY = 728391045


class AdminBootstrapError(RuntimeError):
    """Raised when one-time admin bootstrap preconditions or validations fail."""


async def _acquire_bootstrap_lock(session: AsyncSession) -> None:
    """Serialize concurrent bootstrap attempts across workers/containers on PostgreSQL."""
    bind = session.get_bind()
    if bind is not None and getattr(bind.dialect, "name", "") == "postgresql":
        await session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": BOOTSTRAP_ADVISORY_LOCK_KEY},
        )


async def _ensure_no_users_exist(session: AsyncSession) -> None:
    try:
        user_count = await session.scalar(select(func.count(User.id))) or 0
    except (OperationalError, ProgrammingError) as exc:
        raise AdminBootstrapError(
            "Database schema is not initialized. Run 'alembic -c alembic.ini upgrade head' first."
        ) from exc

    if user_count > 0:
        raise AdminBootstrapError(
            f"Bootstrap refused: {user_count} user(s) already exist in the database."
        )


def _validate_bootstrap_metadata(
    *,
    email: str,
    full_name: str,
    tenant_id: str,
    password_hash: str,
) -> tuple[str, str, str, str]:
    clean_tenant = (tenant_id or "").strip()
    if not clean_tenant or len(clean_tenant) > 64 or clean_tenant == "__orphaned__":
        raise AdminBootstrapError("Invalid tenant_id provided for admin bootstrap.")

    try:
        clean_email = validate_email_address(email)
    except ValueError as exc:
        raise AdminBootstrapError(f"Invalid email address: {exc}") from exc

    clean_name = (full_name or "").strip()
    if len(clean_name) < 2 or len(clean_name) > 255:
        raise AdminBootstrapError("Full name must be between 2 and 255 characters.")

    clean_hash = (password_hash or "").strip()
    if not is_valid_bcrypt_cost12_hash(clean_hash):
        raise AdminBootstrapError(
            "Invalid password hash: only bcrypt cost-12 hashes ($2b$12$...) are permitted."
        )

    return clean_email, clean_name, clean_tenant, clean_hash


async def _create_initial_admin_atomic(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    email: str,
    full_name: str,
    tenant_id: str,
    password_hash: str,
) -> User:
    """
    Shared atomic bootstrap implementation used by both local CLI and Render startup.
    Acquires PostgreSQL advisory lock, verifies user_count == 0, creates Admin + AuditEvent,
    and rolls back cleanly on any IntegrityError or database error.
    """
    clean_email, clean_name, clean_tenant, clean_hash = _validate_bootstrap_metadata(
        email=email,
        full_name=full_name,
        tenant_id=tenant_id,
        password_hash=password_hash,
    )

    async with session_factory() as session:
        try:
            async with session.begin():
                await _acquire_bootstrap_lock(session)
                await _ensure_no_users_exist(session)

                admin = User(
                    tenant_id=clean_tenant,
                    email=clean_email,
                    full_name=clean_name,
                    hashed_password=clean_hash,
                    role=UserRole.ADMIN,
                    is_active=True,
                )
                session.add(admin)
                await session.flush()

                await record_audit_event(
                    db=session,
                    user=admin,
                    action="admin_bootstrap_created",
                    resource_type="user",
                    resource_id=str(admin.id),
                    after_state={
                        "email": admin.email,
                        "role": UserRole.ADMIN.value,
                        "tenant_id": clean_tenant,
                    },
                    tenant_id=clean_tenant,
                )
        except IntegrityError as exc:
            await session.rollback()
            raise AdminBootstrapError(
                "Bootstrap aborted due to existing user record or concurrent bootstrap."
            ) from exc
        except AdminBootstrapError:
            await session.rollback()
            raise
        except Exception as exc:
            await session.rollback()
            logger.error("admin_bootstrap_db_error", error=type(exc).__name__)
            raise AdminBootstrapError(
                f"Bootstrap failed due to database error ({type(exc).__name__})."
            ) from exc

        await session.refresh(admin)

    logger.info(
        "admin_bootstrap_completed",
        user_id=str(admin.id),
        tenant_id=clean_tenant,
        role=UserRole.ADMIN.value,
    )
    return admin


async def bootstrap_first_admin(
    *,
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
    tenant_id: str = "default",
    input_fn: Callable[[str], str] | None = None,
    getpass_fn: Callable[[str], str] | None = None,
) -> User:
    """
    Interactively prompt for and create the first Admin user using the shared
    atomic bootstrap helper and PostgreSQL advisory lock.
    """
    prompt_input = input_fn or input
    prompt_secret = getpass_fn or getpass.getpass

    clean_tenant = (tenant_id or "").strip()
    if not clean_tenant or len(clean_tenant) > 64 or clean_tenant == "__orphaned__":
        raise AdminBootstrapError("Invalid tenant_id provided for admin bootstrap.")

    async with session_factory() as session:
        await _ensure_no_users_exist(session)

    raw_email = prompt_input("Admin email: ")
    try:
        clean_email = validate_email_address(raw_email)
    except ValueError as exc:
        raise AdminBootstrapError(f"Invalid email address: {exc}") from exc

    raw_name = prompt_input("Full name [ATLAS Administrator]: ").strip()
    clean_name = raw_name or "ATLAS Administrator"
    if len(clean_name) < 2 or len(clean_name) > 255:
        raise AdminBootstrapError("Full name must be between 2 and 255 characters.")

    password = prompt_secret("Admin password (hidden): ")
    confirm_password = prompt_secret("Confirm password (hidden): ")
    if password != confirm_password:
        raise AdminBootstrapError("Passwords do not match.")

    try:
        validate_password_complexity(password)
    except ValueError as exc:
        raise AdminBootstrapError(f"Password does not meet complexity rules: {exc}") from exc

    if len(password) > 100:
        raise AdminBootstrapError("Password must be at most 100 characters long.")

    hashed_pw = hash_password(password)
    del password, confirm_password

    return await _create_initial_admin_atomic(
        session_factory=session_factory,
        email=clean_email,
        full_name=clean_name,
        tenant_id=clean_tenant,
        password_hash=hashed_pw,
    )


async def bootstrap_first_admin_from_env(
    settings: Settings | None = None,
    *,
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
    allow_existing_users_noop: bool = False,
) -> User | None:
    """
    Environment-gated one-time Admin bootstrap using ATLAS_BOOTSTRAP_ADMIN_EMAIL and
    ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH (bcrypt cost-12 hash only).
    Performs zero database queries when both env vars are absent.
    """
    cfg = settings or get_settings()
    email = (cfg.ATLAS_BOOTSTRAP_ADMIN_EMAIL or "").strip()
    pw_hash = cfg.bootstrap_admin_password_hash_value

    if not email and not pw_hash:
        return None
    if bool(email) != bool(pw_hash):
        raise AdminBootstrapError(
            "Both ATLAS_BOOTSTRAP_ADMIN_EMAIL and ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH must be set together."
        )

    try:
        return await _create_initial_admin_atomic(
            session_factory=session_factory,
            email=email,
            full_name=cfg.ATLAS_BOOTSTRAP_ADMIN_NAME,
            tenant_id=cfg.ATLAS_BOOTSTRAP_ADMIN_TENANT_ID,
            password_hash=pw_hash,
        )
    except AdminBootstrapError as exc:
        if allow_existing_users_noop and "already exist" in str(exc):
            logger.warning("admin_bootstrap_refused_users_already_exist")
            return None
        raise


def generate_bcrypt_hash_interactive(
    *,
    getpass_fn: Callable[[str], str] | None = None,
) -> str:
    """Prompt locally for a hidden password, enforce complexity, and return bcrypt cost-12 hash."""
    prompt_secret = getpass_fn or getpass.getpass
    password = prompt_secret("Admin password (hidden): ")
    confirm_password = prompt_secret("Confirm password (hidden): ")
    if password != confirm_password:
        raise AdminBootstrapError("Passwords do not match.")
    try:
        validate_password_complexity(password)
    except ValueError as exc:
        raise AdminBootstrapError(f"Password does not meet complexity rules: {exc}") from exc
    if len(password) > 100:
        raise AdminBootstrapError("Password must be at most 100 characters long.")

    hashed_pw = hash_password(password)
    del password, confirm_password
    if not is_valid_bcrypt_cost12_hash(hashed_pw):
        raise AdminBootstrapError("Generated password hash did not match expected bcrypt cost-12 format.")
    return hashed_pw


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="ATLAS one-time production Admin bootstrap (fails if any user already exists)."
    )
    parser.add_argument(
        "--tenant-id",
        default="default",
        help="Tenant identifier for the initial Admin user (default: 'default').",
    )
    parser.add_argument(
        "--hash-only",
        action="store_true",
        help="Prompt for a hidden password locally and output a bcrypt cost-12 hash for ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH.",
    )
    args = parser.parse_args(argv)

    if args.hash_only:
        try:
            print(generate_bcrypt_hash_interactive())
            return 0
        except AdminBootstrapError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    async def _run() -> int:
        try:
            admin = await bootstrap_first_admin(tenant_id=args.tenant_id)
            print(
                f"Initial Admin user created: {admin.email} "
                f"(tenant={admin.tenant_id}, role={admin.role.value})"
            )
            return 0
        except AdminBootstrapError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        finally:
            await engine.dispose()

    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
