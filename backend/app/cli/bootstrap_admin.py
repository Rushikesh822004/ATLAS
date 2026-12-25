"""
ATLAS — Secure One-Time Production Admin Bootstrap CLI
Creates the very first Admin user interactively via terminal prompts without
echoing the password or exposing secrets, and refuses execution if any user
already exists in the target database.

Usage (from D:\\ATLAS\\backend):
    python -m app.cli.bootstrap_admin
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import AsyncSessionLocal, engine
from app.core.logging import get_logger
from app.core.security import hash_password
from app.models import AuditEvent, User, UserRole
from app.schemas import validate_email_address, validate_password_complexity

logger = get_logger(__name__)


class AdminBootstrapError(RuntimeError):
    """Raised when one-time admin bootstrap preconditions or validations fail."""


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


async def bootstrap_first_admin(
    *,
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
    tenant_id: str = "default",
    input_fn: Callable[[str], str] = input,
    getpass_fn: Callable[[str], str] = getpass.getpass,
) -> User:
    """
    Interactively prompt for and create the first Admin user.
    Refuses if any user already exists, validates email & password complexity,
    hashes the password with bcrypt, and never logs or prints password material.
    """
    clean_tenant = (tenant_id or "").strip()
    if not clean_tenant or len(clean_tenant) > 64 or clean_tenant == "__orphaned__":
        raise AdminBootstrapError("Invalid tenant_id provided for admin bootstrap.")

    async with session_factory() as session:
        await _ensure_no_users_exist(session)

    raw_email = input_fn("Admin email: ")
    try:
        clean_email = validate_email_address(raw_email)
    except ValueError as exc:
        raise AdminBootstrapError(f"Invalid email address: {exc}") from exc

    raw_name = input_fn("Full name [ATLAS Administrator]: ").strip()
    clean_name = raw_name or "ATLAS Administrator"
    if len(clean_name) < 2 or len(clean_name) > 255:
        raise AdminBootstrapError("Full name must be between 2 and 255 characters.")

    password = getpass_fn("Admin password (hidden): ")
    confirm_password = getpass_fn("Confirm password (hidden): ")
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

    async with session_factory() as session:
        await _ensure_no_users_exist(session)
        admin = User(
            tenant_id=clean_tenant,
            email=clean_email,
            full_name=clean_name,
            hashed_password=hashed_pw,
            role=UserRole.ADMIN,
            is_active=True,
        )
        session.add(admin)
        try:
            await session.flush()
            session.add(
                AuditEvent(
                    tenant_id=clean_tenant,
                    user_id=admin.id,
                    action="admin_bootstrap_created",
                    resource_type="user",
                    resource_id=str(admin.id),
                    after_state={
                        "email": admin.email,
                        "role": UserRole.ADMIN.value,
                        "tenant_id": clean_tenant,
                    },
                )
            )
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise AdminBootstrapError(
                "Bootstrap aborted due to existing user record or concurrent bootstrap."
            ) from exc
        await session.refresh(admin)

    logger.info(
        "admin_bootstrap_completed",
        user_id=str(admin.id),
        tenant_id=clean_tenant,
        role=UserRole.ADMIN.value,
    )
    return admin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="ATLAS one-time production Admin bootstrap (fails if any user already exists)."
    )
    parser.add_argument(
        "--tenant-id",
        default="default",
        help="Tenant identifier for the initial Admin user (default: 'default').",
    )
    args = parser.parse_args(argv)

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
