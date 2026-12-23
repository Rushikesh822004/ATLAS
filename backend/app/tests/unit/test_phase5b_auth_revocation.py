"""
Phase 5B Backend Authentication & Session Revocation Regression Tests
Covers secure /auth/logout, family revocation without refresh_token, idempotent
repeated logout, invalid credential rejection, all_sessions=True/False isolation,
refresh-token reuse rejection, cross-tenant non-interference, and audit logging.
"""
from __future__ import annotations

import asyncio
import tempfile
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models import AuditEvent, Base, User, UserRole


@pytest.mark.asyncio
async def test_phase5b_logout_and_session_revocation_isolated_db():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "pytest_phase5b_auth.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", poolclass=NullPool)
        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async def _override_db():
            async with session_maker() as session:
                yield session

        app.dependency_overrides[get_db] = _override_db
        try:
            async with session_maker() as s:
                user_a = User(
                    id=uuid4(),
                    tenant_id="tenant-p5b-a",
                    email="user-a@atlas.local",
                    full_name="Tenant A User",
                    hashed_password=hash_password("PassA1234!"),
                    role=UserRole.ENGINEER,
                    is_active=True,
                )
                user_b = User(
                    id=uuid4(),
                    tenant_id="tenant-p5b-b",
                    email="user-b@atlas.local",
                    full_name="Tenant B User",
                    hashed_password=hash_password("PassB1234!"),
                    role=UserRole.ENGINEER,
                    is_active=True,
                )
                s.add_all([user_a, user_b])
                await s.commit()

            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                async def _login(email: str, password: str) -> dict:
                    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
                    assert res.status_code == 200
                    return res.json()

                # 1. Normal logout revokes access token and refresh token family (even without refresh_token body)
                s1 = await _login("user-a@atlas.local", "PassA1234!")
                h1 = {"Authorization": f"Bearer {s1['access_token']}"}
                assert (await client.get("/api/v1/auth/me", headers=h1)).status_code == 200

                logout_no_body = await client.post("/api/v1/auth/logout", headers=h1)
                assert logout_no_body.status_code == 200

                assert (await client.get("/api/v1/auth/me", headers=h1)).status_code == 401
                assert (
                    await client.post("/api/v1/auth/refresh", json={"refresh_token": s1["refresh_token"]})
                ).status_code == 401

                # 2. Repeated logout with same token is idempotent (200 OK, never 500)
                repeat_logout = await client.post(
                    "/api/v1/auth/logout",
                    headers=h1,
                    json={"refresh_token": s1["refresh_token"]},
                )
                assert repeat_logout.status_code == 200

                # 3. Invalid, expired, malformed, and cross-user logout credentials are rejected
                assert (await client.post("/api/v1/auth/logout")).status_code in (401, 403)
                assert (
                    await client.post("/api/v1/auth/logout", headers={"Authorization": "Bearer not-a-jwt"})
                ).status_code == 401
                expired_tok = create_access_token(
                    subject=user_a.id,
                    expires_delta=timedelta(seconds=-10),
                    extra_claims={"role": "engineer", "email": user_a.email, "family_id": "exp-fam"},
                )
                assert (
                    await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {expired_tok}"})
                ).status_code == 401
                # Passing refresh token as Bearer access token fails
                s_b = await _login("user-b@atlas.local", "PassB1234!")
                assert (
                    await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {s_b['refresh_token']}"})
                ).status_code == 401

                # Cross-user refresh token in body is rejected
                s_a_tmp = await _login("user-a@atlas.local", "PassA1234!")
                assert (
                    await client.post(
                        "/api/v1/auth/logout",
                        headers={"Authorization": f"Bearer {s_a_tmp['access_token']}"},
                        json={"refresh_token": s_b["refresh_token"]},
                    )
                ).status_code == 403

                # Malformed refresh token in body is rejected
                assert (
                    await client.post(
                        "/api/v1/auth/logout",
                        headers={"Authorization": f"Bearer {s_a_tmp['access_token']}"},
                        json={"refresh_token": "malformed-refresh"},
                    )
                ).status_code == 401

                # 4. all_sessions=False revokes ONLY current session; second session stays active
                sess_one = await _login("user-a@atlas.local", "PassA1234!")
                sess_two = await _login("user-a@atlas.local", "PassA1234!")
                res_one = await client.post(
                    "/api/v1/auth/logout",
                    headers={"Authorization": f"Bearer {sess_one['access_token']}"},
                    json={"all_sessions": False},
                )
                assert res_one.status_code == 200
                assert (
                    await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_one['access_token']}"})
                ).status_code == 401
                assert (
                    await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_two['access_token']}"})
                ).status_code == 200

                # 5. all_sessions=True revokes ALL sessions for user A, leaving Tenant B unaffected
                sess_three = await _login("user-a@atlas.local", "PassA1234!")
                res_all = await client.post(
                    "/api/v1/auth/logout",
                    headers={"Authorization": f"Bearer {sess_three['access_token']}"},
                    json={"all_sessions": True},
                )
                assert res_all.status_code == 200

                assert (
                    await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_two['access_token']}"})
                ).status_code == 401
                assert (
                    await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_three['access_token']}"})
                ).status_code == 401
                assert (
                    await client.post("/api/v1/auth/refresh", json={"refresh_token": sess_two["refresh_token"]})
                ).status_code == 401
                assert (
                    await client.post("/api/v1/auth/refresh", json={"refresh_token": sess_three["refresh_token"]})
                ).status_code == 401

                # Tenant B remains completely unaffected
                assert (
                    await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {s_b['access_token']}"})
                ).status_code == 200
                b_ref = await client.post("/api/v1/auth/refresh", json={"refresh_token": s_b["refresh_token"]})
                assert b_ref.status_code == 200
                # Old rotated refresh token for Tenant B cannot be reused
                assert (
                    await client.post("/api/v1/auth/refresh", json={"refresh_token": s_b["refresh_token"]})
                ).status_code == 401

                # New login after all_sessions=True works cleanly
                await asyncio.sleep(0.005)
                sess_fresh = await _login("user-a@atlas.local", "PassA1234!")
                assert (
                    await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_fresh['access_token']}"})
                ).status_code == 200

            # 6. Verify audit events recorded without raw JWT/refresh tokens
            async with session_maker() as s:
                events = (
                    await s.execute(
                        select(AuditEvent).where(
                            AuditEvent.action.in_(["user_logout", "user_logout_all_sessions"])
                        )
                    )
                ).scalars().all()
                assert len(events) >= 2
                for ev in events:
                    state_str = str(ev.after_state or {})
                    assert "eyJ" not in state_str
        finally:
            app.dependency_overrides.clear()
            await engine.dispose()
