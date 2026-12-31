"""
Phase 5E — API Security Hardening Regression Tests
Covers Redis-backed rate limiting + bounded fallback, /metrics auth, CORS restrictions,
security headers (HSTS, Referrer-Policy, Permissions-Policy), bounded chunked uploads,
health error sanitization, AWS discovery/CloudWatch error sanitization, password complexity
and reuse prevention, ILIKE escaping, and fail-closed tenant_id resolution.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.routes.auth import resolve_user_tenant_id
from app.core.config import Settings
from app.core.database import Base, get_db
from app.core.rate_limit import RateLimiter
from app.core.security import hash_password
from app.main import create_app
from app.models import ChangeRequest, ChangeStatus, User, UserRole
from app.schemas import PasswordChangeRequest, UserCreate
from app.services.aws.discovery_service import AWSDiscoveryService
from app.services.monitoring.cloudwatch_provider import CloudWatchMetricsProvider


def _prod_settings(**overrides) -> Settings:
    base = {
        "ENVIRONMENT": "production",
        "DEBUG": False,
        "REDIS_URL": "",
        "SECRET_KEY": "prod-jwt-secret-key-with-sufficient-entropy-32c",
        "ATLAS_IDEMPOTENCY_SECRET": "prod-idempotency-secret-with-entropy-32chars",
        "ATLAS_PASSPORT_SECRET_KEY": "prod-passport-hmac-secret-with-entropy-32c",
        "ATLAS_DATA_ENCRYPTION_KEY": Fernet.generate_key().decode("utf-8"),
        "CORS_ORIGINS": "https://atlas.example.com",
    }
    base.update(overrides)
    return Settings(**base)


@pytest.mark.asyncio
async def test_rate_limiter_redis_ttl_and_bounded_memory_fallback(monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.time.time", lambda: 1_700_000_010.0)
    # 1. Redis path sets bounded TTL and enforces limit
    counts: dict[str, int] = {}
    expirations: dict[str, tuple[int, bool]] = {}

    class FakePipe:
        def __init__(self):
            self._ops: list[tuple[str, tuple]] = []

        def incr(self, key: str):
            self._ops.append(("incr", (key,)))

        def expire(self, key: str, ttl: int, nx: bool = False):
            self._ops.append(("expire", (key, ttl, nx)))

        async def execute(self):
            results = []
            for op, args in self._ops:
                if op == "incr":
                    k = args[0]
                    counts[k] = counts.get(k, 0) + 1
                    results.append(counts[k])
                elif op == "expire":
                    k, ttl, nx = args
                    if not nx or k not in expirations:
                        expirations[k] = (ttl, nx)
                    results.append(True)
            return results

    fake_redis = MagicMock()
    fake_redis.pipeline.side_effect = FakePipe

    rl = RateLimiter(redis_client=fake_redis)
    r1 = await rl.check(bucket="login", client_id="1.2.3.4", limit=2, window_seconds=60)
    r2 = await rl.check(bucket="login", client_id="1.2.3.4", limit=2, window_seconds=60)
    r3 = await rl.check(bucket="login", client_id="1.2.3.4", limit=2, window_seconds=60)
    assert r1.allowed is True and r2.allowed is True
    assert r3.allowed is False and r3.retry_after_seconds >= 1
    assert any(ttl == 61 and nx is True for ttl, nx in expirations.values())

    # 2. Redis failure falls back cleanly to bounded in-memory limiter without crashing
    failing_redis = MagicMock()
    failing_pipe = MagicMock()

    async def _boom():
        raise ConnectionError("redis unreachable")

    failing_pipe.execute = _boom
    failing_redis.pipeline.return_value = failing_pipe

    rl_fallback = RateLimiter(redis_client=failing_redis, max_memory_keys=100)
    for i in range(150):
        res = await rl_fallback.check(bucket="upload", client_id=f"10.0.0.{i}", limit=5, window_seconds=60)
        assert res.allowed is True
    assert len(rl_fallback._memory_store) <= 100


@pytest.mark.asyncio
async def test_phase5e_headers_cors_metrics_and_rate_limit_endpoints():
    # Production rejects wildcard CORS origin
    with pytest.raises(ValueError, match="Wildcard CORS origin"):
        _prod_settings(CORS_ORIGINS="*")

    prod_cfg = _prod_settings(RATE_LIMIT_PER_MINUTE=2, ATLAS_METRICS_TOKEN="metrics-scrape-secret-123")
    prod_app = create_app(prod_cfg)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "p5e.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}", echo=False)
        session_maker = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async def override_db():
            async with session_maker() as s:
                yield s

        prod_app.dependency_overrides[get_db] = override_db

        async with session_maker() as s:
            admin = User(
                id=uuid4(),
                email="admin@p5e.local",
                hashed_password=hash_password("AdminPass123!"),
                full_name="Admin 5E",
                role=UserRole.ADMIN,
                tenant_id="tenant-5e",
                is_active=True,
            )
            eng = User(
                id=uuid4(),
                email="eng@p5e.local",
                hashed_password=hash_password("EngPass123!"),
                full_name="Eng 5E",
                role=UserRole.ENGINEER,
                tenant_id="tenant-5e",
                is_active=True,
            )
            s.add_all([admin, eng])
            await s.commit()

        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=prod_app),
                base_url="https://atlas.example.com",
            ) as client:
                # 1. Security headers (including HSTS on production HTTPS)
                live_res = await client.get("/api/v1/health/live")
                assert live_res.status_code == 200
                assert live_res.headers["X-Content-Type-Options"] == "nosniff"
                assert live_res.headers["X-Frame-Options"] == "DENY"
                assert live_res.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
                assert "camera=()" in live_res.headers["Permissions-Policy"]
                assert "max-age=31536000" in live_res.headers["Strict-Transport-Security"]

                # 2. /metrics requires Admin JWT or ATLAS_METRICS_TOKEN in production
                assert (await client.get("/metrics")).status_code == 401
                assert (await client.get("/metrics", headers={"X-Metrics-Token": "metrics-scrape-secret-123"})).status_code == 200

                # 3. Login & refresh rate limiting returns 429 + Retry-After
                r1 = await client.post("/api/v1/auth/login", json={"email": "admin@p5e.local", "password": "AdminPass123!"})
                assert r1.status_code == 200
                admin_token = r1.json()["access_token"]
                r2 = await client.post("/api/v1/auth/login", json={"email": "eng@p5e.local", "password": "EngPass123!"})
                assert r2.status_code == 200
                eng_token = r2.json()["access_token"]
                r3 = await client.post("/api/v1/auth/login", json={"email": "admin@p5e.local", "password": "AdminPass123!"})
                assert r3.status_code == 429
                assert "Retry-After" in r3.headers

                # Admin JWT allowed on /metrics; Engineer JWT gets 403
                assert (await client.get("/metrics", headers={"Authorization": f"Bearer {admin_token}"})).status_code == 200
                assert (await client.get("/metrics", headers={"Authorization": f"Bearer {eng_token}"})).status_code == 403

                # 4. Upload size & content-type validation
                oversized = await client.post(
                    "/api/v1/changes/upload?title=Big",
                    headers={"Authorization": f"Bearer {admin_token}", "Content-Length": str(20 * 1024 * 1024)},
                    files={"file": ("plan.json", b"{}", "application/json")},
                )
                assert oversized.status_code == 413

                bad_ct = await client.post(
                    "/api/v1/changes/upload?title=BadCT",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    files={"file": ("plan.json", b"{}", "application/x-msdownload")},
                )
                assert bad_ct.status_code == 415

                # 5. Password reuse rejected on change-password
                reuse_res = await client.post(
                    "/api/v1/auth/change-password",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={"current_password": "AdminPass123!", "new_password": "AdminPass123!"},
                )
                assert reuse_res.status_code == 400
                assert "different" in reuse_res.json()["detail"].lower()
        finally:
            prod_app.dependency_overrides.clear()
            await engine.dispose()


@pytest.mark.asyncio
async def test_phase5e_health_aws_sanitization_passwords_ilike_and_tenant_helper():
    # 1. Password complexity validation (LoginRequest intentionally excluded)
    with pytest.raises(ValueError, match="uppercase"):
        PasswordChangeRequest(current_password="Old12345!", new_password="lowercase123")
    with pytest.raises(ValueError, match="digit"):
        UserCreate(email="u@t.local", full_name="Test User", password="NoDigitsHere")

    # 2. Missing tenant_id fails closed
    with pytest.raises(HTTPException) as exc_info:
        resolve_user_tenant_id(SimpleNamespace(tenant_id=None))
    assert exc_info.value.status_code == 403
    assert resolve_user_tenant_id(SimpleNamespace(tenant_id="tenant-ok")) == "tenant-ok"

    # 3. AWS discovery & CloudWatch error sanitization
    bad_client = MagicMock()
    bad_client.describe_vpcs.side_effect = RuntimeError(
        "AccessDenied for arn:aws:iam::123456789012:role/SampleReadOnlyRole "
        "with an explicit deny in a service control policy external_id=top-secret-ext"
    )
    bad_session = MagicMock()
    bad_session.client.return_value = bad_client

    outcome = AWSDiscoveryService().collect_into_memory(
        aws_session=bad_session,
        account_id="123456789012",
        region="ap-south-1",
    )
    for info in outcome.service_permissions.values():
        err_txt = info.get("error", "")
        assert "123456789012" not in err_txt
        assert "top-secret-ext" not in err_txt
        assert "service control policy" not in err_txt.lower()

    cw_bad = MagicMock()
    cw_bad.get_metric_statistics.side_effect = RuntimeError(
        "AccessDenied on arn:aws:cloudwatch:ap-south-1:123456789012:alarm/test"
    )
    cw_sess = MagicMock()
    cw_sess.client.return_value = cw_bad
    cw_res = CloudWatchMetricsProvider().collect_for_resources(
        aws_session=cw_sess,
        region="ap-south-1",
        resources=[{"resource_type": "aws_instance", "resource_id": "i-123"}],
    )
    assert "123456789012" not in cw_res["reason"]

    # 4. Health sanitization + literal ILIKE wildcard escaping
    dev_app = create_app(Settings(ENVIRONMENT="development", REDIS_URL=""))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "p5e_dev.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}", echo=False)
        session_maker = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async def override_db():
            async with session_maker() as s:
                yield s

        dev_app.dependency_overrides[get_db] = override_db
        async with session_maker() as s:
            u = User(
                id=uuid4(),
                email="dev@p5e.local",
                hashed_password=hash_password("DevPass123!"),
                full_name="Dev 5E",
                role=UserRole.ADMIN,
                tenant_id="tenant-dev",
                is_active=True,
            )
            cr1 = ChangeRequest(
                id=uuid4(),
                tenant_id="tenant-dev",
                created_by_id=u.id,
                title="100% literal match",
                terraform_plan="{}",
                parsed_changes={"resources": []},
                status=ChangeStatus.ANALYZED,
                raw_content_hmac="h1",
                redacted_checksum="c1",
            )
            cr2 = ChangeRequest(
                id=uuid4(),
                tenant_id="tenant-dev",
                created_by_id=u.id,
                title="Normal change",
                terraform_plan="{}",
                parsed_changes={"resources": []},
                status=ChangeStatus.ANALYZED,
                raw_content_hmac="h2",
                redacted_checksum="c2",
            )
            s.add_all([u, cr1, cr2])
            await s.commit()

        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=dev_app), base_url="http://test") as client:
                # Dev /metrics remains accessible without token when ATLAS_METRICS_TOKEN is unset
                m_res = await client.get("/metrics")
                assert m_res.status_code == 200
                # Dev HTTP does NOT emit HSTS
                assert "Strict-Transport-Security" not in m_res.headers

                login = await client.post("/api/v1/auth/login", json={"email": "dev@p5e.local", "password": "DevPass123!"})
                hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
                mem = await client.get("/api/v1/memory/history?q=%", headers=hdr)
                titles = [item["title"] for item in mem.json()["items"]]
                assert titles == ["100% literal match"]

                # Health DB failure hides raw exception string
                async def broken_db():
                    bad = MagicMock()

                    async def _fail(*args, **kwargs):
                        raise RuntimeError("sqlite3 internal file path /secret/db.sqlite")

                    bad.execute = _fail
                    yield bad

                dev_app.dependency_overrides[get_db] = broken_db
                h_res = await client.get("/api/v1/health")
                assert h_res.status_code == 200
                h_body = h_res.json()
                assert h_body["status"] == "degraded"
                assert "/secret/db.sqlite" not in h_body["services"]["database"]["details"]
                assert h_body["services"]["database"]["details"] == "Database connectivity check failed"
        finally:
            dev_app.dependency_overrides.clear()
            await engine.dispose()
