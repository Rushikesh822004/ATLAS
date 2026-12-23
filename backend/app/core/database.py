"""
ATLAS Backend — Database Engine & Session Management
SQLAlchemy 2.0 async engine with connection pooling.
"""
from __future__ import annotations

import os
import sqlite3
import time
from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

settings = get_settings()

# Fail immediately if E2E mode points to the persistent demo database (Requirement 2)
if os.environ.get("ATLAS_E2E_MODE") == "1":
    clean_db_path = settings.DATABASE_URL.split(":///")[-1].split("?")[0].replace("\\", "/").lower()
    if "atlas_persistent.db" in clean_db_path:
        raise RuntimeError(
            "FATAL E2E ISOLATION VIOLATION: E2E tests are strictly prohibited from connecting "
            f"to data/atlas_persistent.db! Configured DATABASE_URL was: '{settings.DATABASE_URL}'"
        )

# Engine keyword arguments: support both PostgreSQL pool options and SQLite
async_db_url = settings.async_database_url
engine_kwargs: dict = {"echo": settings.DEBUG}
if "sqlite" not in async_db_url:
    engine_kwargs.update({
        "pool_size": settings.DATABASE_POOL_SIZE,
        "max_overflow": settings.DATABASE_MAX_OVERFLOW,
        "pool_pre_ping": True,
    })
    if settings.async_database_ssl:
        engine_kwargs["connect_args"] = {"ssl": "require"}

# Async engine for application use
engine = create_async_engine(
    async_db_url,
    **engine_kwargs,
)

# Attach SQLite connection listener to enforce foreign keys and busy timeout on every connection
if "sqlite" in settings.DATABASE_URL:
    @event.listens_for(engine.sync_engine, "connect")
    def configure_sqlite_connection(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=10000;")
        cursor.close()

# Session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,      # Safe for async usage
)


class Base(DeclarativeBase):
    """Base class for all ATLAS SQLAlchemy models."""
    pass


def init_sqlite_wal(db_url: str) -> None:
    """
    Initializes SQLite database file and WAL mode safely before ORM connections.
    Verifies that the database resides on a local filesystem and enables WAL mode.
    """
    if "sqlite" not in db_url:
        return

    clean_path = db_url.split(":///")[-1].split("?")[0]
    db_path = Path(clean_path).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # Local Filesystem Verification (Reject Windows UNC network shares)
    if str(db_path).startswith("\\\\") or str(db_path).startswith("//"):
        raise RuntimeError(
            f"CRITICAL: SQLite database resides on a network share ({db_path}). "
            f"WAL mode requires local NTFS/POSIX locking. Please configure a local path."
        )

    conn = sqlite3.connect(str(db_path), timeout=30.0)
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        result = cursor.fetchone()
        actual_mode = result[0].upper() if result else "UNKNOWN"
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=10000;")
        cursor.close()
        if actual_mode != "WAL":
            raise RuntimeError(f"Failed to enable SQLite WAL mode. Current mode: {actual_mode}")
    finally:
        conn.close()


def backup_sqlite_online(source_path: Path, backup_dest: Path) -> None:
    """
    Performs an online consistent backup of SQLite in WAL mode using the Online Backup API.
    Flushes WAL frames and verifies destination database integrity.
    """
    source_path = source_path.resolve()
    backup_dest = backup_dest.resolve()
    backup_dest.parent.mkdir(parents=True, exist_ok=True)

    src_conn = sqlite3.connect(str(source_path), timeout=30.0)
    dst_conn = sqlite3.connect(str(backup_dest), timeout=30.0)
    try:
        # Checkpoint WAL with bounded retries
        for _ in range(5):
            cur = src_conn.cursor()
            cur.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            res = cur.fetchone()
            cur.close()
            if res and res[0] == 0:  # busy == 0
                break
            time.sleep(0.2)
        src_conn.backup(dst_conn, pages=100)
    finally:
        dst_conn.close()
        src_conn.close()

    # Integrity verification on the backup file
    verify_conn = sqlite3.connect(str(backup_dest))
    try:
        cursor = verify_conn.cursor()
        cursor.execute("PRAGMA integrity_check;")
        status = cursor.fetchone()[0]
        cursor.close()
        if status != "ok":
            raise RuntimeError(f"Backup integrity verification failed: {status}")
    finally:
        verify_conn.close()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency: provide a database session per request.
    Automatically handles commit/rollback/close.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


