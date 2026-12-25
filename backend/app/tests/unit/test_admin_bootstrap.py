"""
One-Time Production Admin Bootstrap CLI Security & Regression Tests
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.cli.bootstrap_admin import AdminBootstrapError, bootstrap_first_admin, main
from app.core.database import Base, get_db
from app.core.security import hash_password, verify_password
from app.main import app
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
            # Invalid email rejected
            with pytest.raises(AdminBootstrapError, match="Invalid email"):
                await bootstrap_first_admin(
                    session_factory=session_maker,
                    input_fn=lambda _: "not-an-email",
                    getpass_fn=lambda _: "ValidPass123!",
                )

            # Password confirmation mismatch rejected
            inputs = iter(["admin@example.com", "Admin"])
            pws = iter(["ValidPass123!", "DifferentPass123!"])
            with pytest.raises(AdminBootstrapError, match="do not match"):
                await bootstrap_first_admin(
                    session_factory=session_maker,
                    input_fn=lambda _: next(inputs),
                    getpass_fn=lambda _: next(pws),
                )

            # Weak password rejected
            inputs2 = iter(["admin@example.com", "Admin"])
            pws2 = iter(["weakpass", "weakpass"])
            with pytest.raises(AdminBootstrapError, match="complexity rules"):
                await bootstrap_first_admin(
                    session_factory=session_maker,
                    input_fn=lambda _: next(inputs2),
                    getpass_fn=lambda _: next(pws2),
                )

            # Database still has 0 users after rejected attempts
            async with session_maker() as s:
                users = (await s.execute(select(User))).scalars().all()
                assert users == []
        finally:
            await eng.dispose()


def test_bootstrap_cli_main_returns_nonzero_on_error(monkeypatch, capsys):
    async def _fail(**kwargs):
        raise AdminBootstrapError("Bootstrap refused: simulated")

    monkeypatch.setattr("app.cli.bootstrap_admin.bootstrap_first_admin", _fail)
    rc = main(["--tenant-id", "default"])
    assert rc == 1
    assert "Bootstrap refused: simulated" in capsys.readouterr().err
