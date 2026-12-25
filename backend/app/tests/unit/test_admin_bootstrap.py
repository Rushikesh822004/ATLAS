"""
One-Time Production Admin Bootstrap CLI & Env-Gated Startup Security Tests
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.cli.bootstrap_admin import (
    BOOTSTRAP_ADVISORY_LOCK_KEY,
    AdminBootstrapError,
    bootstrap_first_admin,
    bootstrap_first_admin_from_env,
    main,
)
from app.core.config import Settings
from app.core.database import Base, get_db
from app.core.security import hash_password, verify_password
from app.main import app, create_app, lifespan
from app.models import AuditEvent, User, UserRole


@pytest.mark.asyncio
async def test_bootstrap_creates_first_admin_and_refuses_second_run(capsys):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "bootstrap.db"
        eng = create_async_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}", echo=False)
        session_maker = async_sessionmaker(eng, expire_on_commit=False)

        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        inputs = iter(["Owner@Example.COM ", "ATLAS Owner"])
        secret_pw = "StrongProdPass99!"
        passwords = iter([secret_pw, secret_pw])

        admin = await bootstrap_first_admin(
            session_factory=session_maker,
            tenant_id="default",
            input_fn=lambda _: next(inputs),
            getpass_fn=lambda _: next(passwords),
        )

        assert admin.email == "owner@example.com"
        assert admin.full_name == "ATLAS Owner"
        assert admin.role == UserRole.ADMIN
        assert admin.is_active is True
        assert admin.tenant_id == "default"
        assert admin.hashed_password != secret_pw
        assert verify_password(secret_pw, admin.hashed_password)

        captured = capsys.readouterr()
        assert secret_pw not in captured.out
        assert secret_pw not in captured.err

        async with session_maker() as s:
            ev = (await s.execute(select(AuditEvent))).scalar_one()
            assert ev.action == "admin_bootstrap_created"
            assert ev.tenant_id == "default"
            assert secret_pw not in str(ev.after_state)

        # Second run MUST refuse because a user already exists
        with pytest.raises(AdminBootstrapError, match="already exist"):
            await bootstrap_first_admin(
                session_factory=session_maker,
                input_fn=lambda _: "second@example.com",
                getpass_fn=lambda _: "AnotherPass99!",
            )

        # Bootstrapped Admin logs in cleanly and accesses Admin-only RBAC route
        async def override_db():
            async with session_maker() as s:
                yield s

        app.dependency_overrides[get_db] = override_db
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                login_res = await client.post(
                    "/api/v1/auth/login",
                    json={"email": "owner@example.com", "password": secret_pw},
                )
                assert login_res.status_code == 200
                tok = login_res.json()["access_token"]
                users_res = await client.get(
                    "/api/v1/users/",
                    headers={"Authorization": f"Bearer {tok}"},
                )
                assert users_res.status_code == 200
                assert len(users_res.json()) == 1

                # Confirm no public bootstrap or signup endpoints exist
                for path in (
                    "/api/v1/auth/bootstrap",
                    "/api/v1/bootstrap",
                    "/api/v1/auth/register",
                    "/api/v1/register",
                ):
                    res = await client.post(path, json={})
                    assert res.status_code == 404
        finally:
            app.dependency_overrides.clear()
            await eng.dispose()


@pytest.mark.asyncio
async def test_bootstrap_refuses_when_non_admin_user_already_exists():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "bootstrap_existing_eng.db"
        eng = create_async_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}", echo=False)
        session_maker = async_sessionmaker(eng, expire_on_commit=False)

        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with session_maker() as s:
            s.add(
                User(
                    id=uuid4(),
                    tenant_id="default",
                    email="eng@example.com",
                    full_name="Existing Engineer",
                    hashed_password=hash_password("EngPass123!"),
                    role=UserRole.ENGINEER,
                    is_active=True,
                )
            )
            await s.commit()

        try:
            with pytest.raises(AdminBootstrapError, match="1 user\\(s\\) already exist"):
                await bootstrap_first_admin(
                    session_factory=session_maker,
                    input_fn=lambda _: "newadmin@example.com",
                    getpass_fn=lambda _: "ValidPass123!",
                )
        finally:
            await eng.dispose()


@pytest.mark.asyncio
async def test_bootstrap_validates_email_password_complexity_and_confirmation():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "bootstrap_validation.db"
        eng = create_async_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}", echo=False)
        session_maker = async_sessionmaker(eng, expire_on_commit=False)

        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        try:
            with pytest.raises(AdminBootstrapError, match="Invalid email"):
                await bootstrap_first_admin(
                    session_factory=session_maker,
                    input_fn=lambda _: "not-an-email",
                    getpass_fn=lambda _: "ValidPass123!",
                )

            inputs = iter(["admin@example.com", "Admin"])
            pws = iter(["ValidPass123!", "DifferentPass123!"])
            with pytest.raises(AdminBootstrapError, match="do not match"):
                await bootstrap_first_admin(
                    session_factory=session_maker,
                    input_fn=lambda _: next(inputs),
                    getpass_fn=lambda _: next(pws),
                )

            inputs2 = iter(["admin@example.com", "Admin"])
            pws2 = iter(["weakpass", "weakpass"])
            with pytest.raises(AdminBootstrapError, match="complexity rules"):
                await bootstrap_first_admin(
                    session_factory=session_maker,
                    input_fn=lambda _: next(inputs2),
                    getpass_fn=lambda _: next(pws2),
                )

            async with session_maker() as s:
                users = (await s.execute(select(User))).scalars().all()
                assert users == []
        finally:
            await eng.dispose()


def test_env_bootstrap_settings_reject_partial_plaintext_and_non_cost12_hashes():
    valid_hash = hash_password("ValidProdPass99!")

    # Partial configurations fail closed
    with pytest.raises(ValueError, match="must be set together"):
        Settings(ENVIRONMENT="development", ATLAS_BOOTSTRAP_ADMIN_EMAIL="admin@example.com")
    with pytest.raises(ValueError, match="must be set together"):
        Settings(ENVIRONMENT="development", ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH=valid_hash)

    # Plaintext password rejected without exposing password value
    with pytest.raises(ValueError, match="cost-12") as exc_plaintext:
        Settings(
            ENVIRONMENT="development",
            ATLAS_BOOTSTRAP_ADMIN_EMAIL="admin@example.com",
            ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH="PlaintextSecret99!",
        )
    assert "PlaintextSecret99!" not in str(exc_plaintext.value)

    # Wrong bcrypt cost factor (cost 10 / 04) or non-bcrypt algorithms rejected
    wrong_cost_hash = "$2b$10$" + valid_hash[7:]
    argon_hash = "$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$hashvalue"
    for bad_hash in (wrong_cost_hash, argon_hash):
        with pytest.raises(ValueError, match="cost-12") as exc_bad:
            Settings(
                ENVIRONMENT="development",
                ATLAS_BOOTSTRAP_ADMIN_EMAIL="admin@example.com",
                ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH=bad_hash,
            )
        assert bad_hash not in str(exc_bad.value)


@pytest.mark.asyncio
async def test_env_bootstrap_lifespan_atomic_lock_and_zero_queries_when_absent(monkeypatch):
    valid_hash = hash_password("RenderProdPass99!")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        # 1. Normal startup with absent env vars executes ZERO bootstrap calls/queries
        db_absent = Path(tmpdir) / "absent.db"
        eng_absent = create_async_engine(f"sqlite+aiosqlite:///{db_absent.as_posix()}", echo=False)
        sm_absent = async_sessionmaker(eng_absent, expire_on_commit=False)

        called = False

        async def _spy_bootstrap(*args, **kwargs):
            nonlocal called
            called = True

        monkeypatch.setattr("app.main.bootstrap_first_admin_from_env", _spy_bootstrap)
        monkeypatch.delenv("ATLAS_TESTING", raising=False)

        app_absent = create_app(
            Settings(
                ENVIRONMENT="development",
                DATABASE_URL=f"sqlite+aiosqlite:///{db_absent.as_posix()}",
            )
        )
        app_absent.state.engine = eng_absent
        app_absent.state.session_factory = sm_absent
        async with lifespan(app_absent):
            assert called is False

        # 2. Env-gated startup creates first Admin once, and refuses on subsequent startup
        from app.cli.bootstrap_admin import bootstrap_first_admin_from_env as real_env_boot

        monkeypatch.setattr("app.main.bootstrap_first_admin_from_env", real_env_boot)

        db_boot = Path(tmpdir) / "boot.db"
        eng_boot = create_async_engine(f"sqlite+aiosqlite:///{db_boot.as_posix()}", echo=False)
        sm_boot = async_sessionmaker(eng_boot, expire_on_commit=False)

        cfg_boot = Settings(
            ENVIRONMENT="development",
            DATABASE_URL=f"sqlite+aiosqlite:///{db_boot.as_posix()}",
            ATLAS_BOOTSTRAP_ADMIN_EMAIL="RenderAdmin@Example.com",
            ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH=valid_hash,
            ATLAS_BOOTSTRAP_ADMIN_NAME="Render Admin",
            ATLAS_BOOTSTRAP_ADMIN_TENANT_ID="default",
        )
        app_boot = create_app(cfg_boot)
        app_boot.state.engine = eng_boot
        app_boot.state.session_factory = sm_boot

        async with lifespan(app_boot):
            pass

        async with sm_boot() as s:
            users = (await s.execute(select(User))).scalars().all()
            assert len(users) == 1
            assert users[0].email == "renderadmin@example.com"
            assert users[0].role == UserRole.ADMIN
            assert verify_password("RenderProdPass99!", users[0].hashed_password)
            evs = (await s.execute(select(AuditEvent))).scalars().all()
            assert [e.action for e in evs] == ["admin_bootstrap_created"]

        # Re-booting while env vars are still set MUST refuse creating another Admin
        eng_boot_2 = create_async_engine(f"sqlite+aiosqlite:///{db_boot.as_posix()}", echo=False)
        sm_boot_2 = async_sessionmaker(eng_boot_2, expire_on_commit=False)
        app_boot_2 = create_app(cfg_boot)
        app_boot_2.state.engine = eng_boot_2
        app_boot_2.state.session_factory = sm_boot_2
        async with lifespan(app_boot_2):
            pass

        async with sm_boot_2() as s:
            users_after = (await s.execute(select(User))).scalars().all()
            assert len(users_after) == 1
        await eng_boot_2.dispose()


@pytest.mark.asyncio
async def test_advisory_lock_shared_and_concurrent_integrity_rollback():
    valid_hash = hash_password("ConcurrentPass99!")
    executed_sql: list[tuple[str, dict | None]] = []

    class FakeSession:
        def __init__(self, *, fail_integrity: bool = False):
            self.fail_integrity = fail_integrity
            self.rolled_back = False
            self.added: list[object] = []

        def get_bind(self):
            return MagicMock(dialect=MagicMock(name="postgresql"))

        def begin(self):
            outer = self

            class _Ctx:
                async def __aenter__(self):
                    return outer

                async def __aexit__(self, exc_type, exc, tb):
                    return False

            return _Ctx()

        async def execute(self, stmt, params=None):
            executed_sql.append((str(stmt), params))
            return MagicMock()

        async def scalar(self, stmt):
            return 0

        def add(self, obj):
            self.added.append(obj)

        async def flush(self):
            if self.fail_integrity:
                raise IntegrityError("INSERT", {}, Exception("duplicate key"))

        async def rollback(self):
            self.rolled_back = True

        async def refresh(self, obj):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

    fake = FakeSession(fail_integrity=True)
    # Fix MagicMock dialect.name explicitly
    fake.get_bind = lambda: MagicMock(dialect=type("D", (), {"name": "postgresql"})())

    with pytest.raises(AdminBootstrapError, match="concurrent bootstrap"):
        await bootstrap_first_admin_from_env(
            Settings(
                ENVIRONMENT="development",
                ATLAS_BOOTSTRAP_ADMIN_EMAIL="race@example.com",
                ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH=valid_hash,
            ),
            session_factory=lambda: fake,
        )

    assert fake.rolled_back is True
    assert any(
        "pg_advisory_xact_lock" in sql and params == {"lock_id": BOOTSTRAP_ADVISORY_LOCK_KEY}
        for sql, params in executed_sql
    )


def test_bootstrap_cli_main_hash_only_and_nonzero_error(monkeypatch, capsys):
    pw = "HashOnlyProd99!"
    pws = iter([pw, pw])
    monkeypatch.setattr("app.cli.bootstrap_admin.getpass.getpass", lambda _: next(pws))
    rc_hash = main(["--hash-only"])
    assert rc_hash == 0
    out_hash = capsys.readouterr().out.strip()
    assert out_hash.startswith("$2b$12$")
    assert verify_password(pw, out_hash)
    assert pw not in out_hash

    async def _fail(**kwargs):
        raise AdminBootstrapError("Bootstrap refused: simulated")

    monkeypatch.setattr("app.cli.bootstrap_admin.bootstrap_first_admin", _fail)
    rc = main(["--tenant-id", "default"])
    assert rc == 1
    assert "Bootstrap refused: simulated" in capsys.readouterr().err
