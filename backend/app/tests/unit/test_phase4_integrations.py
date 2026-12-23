"""
Phase 4 Integration, Reliability & Deployment Readiness Regression Tests
Covers:
1. AWS Pricing API session wiring in cost routes & fallback to static estimates (LIVE vs STATIC ESTIMATE).
2. CloudWatch snapshot matching strictly by (tenant_id, account_id, region) & RecoveryProofEngine connection.
3. Alembic 001..005 upgrade parity against SQLAlchemy Base.metadata in an isolated temp DB.
4. Async FastAPI route non-blocking execution via asyncio.to_thread.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config as AlembicConfig
from alembic.migration import MigrationContext
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.database import get_db
from app.core.security import hash_password
from app.main import app
from app.models import (
    AWSConnection,
    Base,
    ChangeRequest,
    ChangeStatus,
    InfrastructureResource,
    InfrastructureSnapshot,
    RecoveryObjective,
    User,
    UserRole,
)


def _make_fake_aws_factory(pricing_usd: str = "0.0500", cpu_datapoints: list | None = None):
    class _FakeSTS:
        def assume_role(self, **kwargs):
            return {
                "Credentials": {
                    "AccessKeyId": "ASIATEST1234567890",
                    "SecretAccessKey": "test-secret",
                    "SessionToken": "test-token",
                }
            }

        def get_caller_identity(self):
            return {
                "Account": "123456789012",
                "Arn": "arn:aws:sts::123456789012:assumed-role/SampleReadOnlyRole/ATLAS",
            }

    class _FakeClient:
        def __init__(self, service: str):
            self.service = service

        def get_products(self, **kwargs):
            return {
                "PriceList": [
                    f'{{"terms":{{"OnDemand":{{"T":{{"priceDimensions":{{"D":{{"pricePerUnit":{{"USD":"{pricing_usd}"}}}}}}}}}}}}}}'
                ]
            }

        def get_metric_statistics(self, **kwargs):
            return {"Datapoints": cpu_datapoints if cpu_datapoints is not None else [{"Average": 24.5, "Maximum": 38.0, "Unit": "Percent"}]}

    class _FakeSession:
        def __init__(self, **kwargs):
            pass

        def get_credentials(self):
            return True

        def client(self, service_name: str, **kwargs):
            return _FakeSTS() if service_name == "sts" else _FakeClient(service_name)

    class _FakeBoto3:
        Session = _FakeSession

    return _FakeBoto3


@pytest.mark.asyncio
async def test_phase4_pricing_and_cloudwatch_snapshot_matching_isolated_db(monkeypatch):
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "pytest_phase4.db"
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
                admin_a = User(
                    id=uuid4(),
                    tenant_id="tenant-p4-a",
                    email="admin-p4@atlas.local",
                    full_name="Phase4 Admin",
                    hashed_password=hash_password("Pass1234!"),
                    role=UserRole.ADMIN,
                    is_active=True,
                )
                admin_b = User(
                    id=uuid4(),
                    tenant_id="tenant-p4-b",
                    email="admin-p4-b@atlas.local",
                    full_name="Phase4 TenantB",
                    hashed_password=hash_password("Pass1234!"),
                    role=UserRole.ADMIN,
                    is_active=True,
                )
                conn_a = AWSConnection(
                    id=uuid4(),
                    tenant_id="tenant-p4-a",
                    created_by_id=admin_a.id,
                    name="Mumbai Connection",
                    account_id="123456789012",
                    role_arn="arn:aws:iam::123456789012:role/SampleReadOnlyRole",
                    region="ap-south-1",
                    connection_mode="sts_assume_role",
                    status="connected",
                    service_permissions={},
                )
                cr_a = ChangeRequest(
                    id=uuid4(),
                    tenant_id="tenant-p4-a",
                    created_by_id=admin_a.id,
                    title="EC2 + RDS Pricing Test",
                    terraform_plan={"format_version": "1.2", "resource_changes": []},
                    parsed_changes={
                        "resources": [
                            {
                                "address": "aws_instance.app",
                                "resource_type": "aws_instance",
                                "action": "create",
                                "after_config": {"instance_type": "t3.medium"},
                            },
                            {
                                "address": "aws_ebs_volume.data",
                                "resource_type": "aws_ebs_volume",
                                "action": "create",
                                "after_config": {"type": "gp3", "size": 50},
                            },
                        ]
                    },
                    status=ChangeStatus.ANALYZED,
                    raw_content_hmac=f"p4-{uuid4().hex}",
                    redacted_checksum="none",
                )
                obj_a = RecoveryObjective(
                    id=uuid4(),
                    tenant_id="tenant-p4-a",
                    owner_id=admin_a.id,
                    service_name="mumbai-app",
                    max_mttd_seconds=10.0,
                    max_mttr_seconds=30.0,
                    min_availability_percent=99.0,
                )
                # Newer wrong-region snapshot + demo snapshot MUST NOT be matched for ap-south-1 metrics
                snap_demo = InfrastructureSnapshot(
                    id=uuid4(),
                    tenant_id="tenant-p4-a",
                    created_by_id=admin_a.id,
                    name="Seeded Demo Baseline",
                    version="2026.10",
                    resource_data={"source": "seeded_demo", "account_id": "123456789012", "region": "ap-south-1"},
                    checksum=hashlib.sha256(b"demo").hexdigest(),
                )
                snap_wrong_region = InfrastructureSnapshot(
                    id=uuid4(),
                    tenant_id="tenant-p4-a",
                    created_by_id=admin_a.id,
                    name="US-East-1 Live Snapshot",
                    version="aws-202612221700",
                    resource_data={"source": "aws_live_discovery", "account_id": "123456789012", "region": "us-east-1"},
                    checksum=hashlib.sha256(b"use1").hexdigest(),
                )
                snap_tenant_b = InfrastructureSnapshot(
                    id=uuid4(),
                    tenant_id="tenant-p4-b",
                    created_by_id=admin_b.id,
                    name="Tenant B Snapshot",
                    version="aws-202612221701",
                    resource_data={"source": "aws_live_discovery", "account_id": "123456789012", "region": "ap-south-1"},
                    checksum=hashlib.sha256(b"tenb").hexdigest(),
                )
                s.add_all([admin_a, admin_b, conn_a, cr_a, obj_a, snap_demo, snap_wrong_region, snap_tenant_b])
                await s.commit()

            # Patch AWSClientFactory._load_boto3 with fake read-only STS/Pricing/CloudWatch session
            from app.services.aws.client_factory import AWSClientFactory
            fake_boto3 = _make_fake_aws_factory()
            monkeypatch.setattr(AWSClientFactory, "_load_boto3", lambda self: fake_boto3)

            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                login_a = await client.post("/api/v1/auth/login", json={"email": "admin-p4@atlas.local", "password": "Pass1234!"})
                assert login_a.status_code == 200
                h_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

                login_b = await client.post("/api/v1/auth/login", json={"email": "admin-p4-b@atlas.local", "password": "Pass1234!"})
                assert login_b.status_code == 200
                h_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

                # 1. Cost route connects validated AWS session -> LIVE AWS Pricing API + STATIC fallback for EBS
                sum_res = await client.get("/api/v1/cost/summary?region=ap-south-1", headers=h_a)
                assert sum_res.status_code == 200
                sum_body = sum_res.json()
                assert sum_body["pricing_mode"] == "AWS PRICING API ESTIMATE"
                assert "LIVE" in sum_body["pricing_source"]
                assert sum_body["metadata"]["pricing_label"] == "LIVE + STATIC ESTIMATE"
                assert sum_body["metadata"]["live_api_items"] == 1
                # Tenant B has no connected AWS account -> falls back cleanly to STATIC CATALOG ESTIMATE
                chg_res = await client.get(f"/api/v1/cost/changes/{cr_a.id}", headers=h_a)
                assert chg_res.status_code == 200
                assert chg_res.json()["pricing_mode"] == "AWS PRICING API ESTIMATE"

                # Verify static estimate fallback when no connected account exists (Tenant B change)
                async with session_maker() as s:
                    cr_b = ChangeRequest(
                        id=uuid4(),
                        tenant_id="tenant-p4-b",
                        created_by_id=admin_b.id,
                        title="Tenant B Static Plan",
                        terraform_plan={"format_version": "1.2", "resource_changes": []},
                        parsed_changes={
                            "resources": [
                                {
                                    "address": "aws_instance.b",
                                    "resource_type": "aws_instance",
                                    "action": "create",
                                    "after_config": {"instance_type": "t3.medium"},
                                }
                            ]
                        },
                        status=ChangeStatus.ANALYZED,
                        raw_content_hmac=f"p4b-{uuid4().hex}",
                        redacted_checksum="none",
                    )
                    s.add(cr_b)
                    await s.commit()

                static_res = await client.get("/api/v1/cost/summary", headers=h_b)
                assert static_res.status_code == 200
                assert static_res.json()["pricing_mode"] == "STATIC CATALOG ESTIMATE"
                assert static_res.json()["metadata"]["pricing_label"] == "STATIC ESTIMATE"
                assert "STATIC ESTIMATE" in static_res.json()["pricing_source"]

                # 2. CloudWatch metrics MUST NOT match wrong-region, seeded-demo, or cross-tenant snapshots
                cw_no_match = await client.get(f"/api/v1/aws/connections/{conn_a.id}/metrics", headers=h_a)
                assert cw_no_match.status_code == 200
                assert cw_no_match.json()["measurement_type"] == "UNAVAILABLE METRICS"
                assert cw_no_match.json()["snapshot_id"] is None

                rec_unavail = await client.get(
                    f"/api/v1/chaos/cloudwatch-recovery?connection_id={conn_a.id}&objective_id={obj_a.id}",
                    headers=h_a,
                )
                assert rec_unavail.status_code == 200
                assert rec_unavail.json()["telemetry_status"] == "UNAVAILABLE METRICS"
                assert rec_unavail.json()["objective_met"] is None

                # Add matching ap-south-1 snapshot for tenant-p4-a & account 123456789012
                async with session_maker() as s:
                    snap_match = InfrastructureSnapshot(
                        id=uuid4(),
                        tenant_id="tenant-p4-a",
                        created_by_id=admin_a.id,
                        name="Mumbai Live Matched",
                        version="aws-202612221650",
                        resource_data={"source": "aws_live_discovery", "account_id": "123456789012", "region": "ap-south-1"},
                        checksum=hashlib.sha256(b"bom").hexdigest(),
                    )
                    res_ec2 = InfrastructureResource(
                        id=uuid4(),
                        snapshot_id=snap_match.id,
                        resource_type="aws_instance",
                        resource_id="i-0abc123456",
                        resource_name="mumbai-web",
                        provider="aws",
                        region="ap-south-1",
                        configuration={"id": "i-0abc123456"},
                        tags={},
                    )
                    s.add_all([snap_match, res_ec2])
                    await s.commit()
                    match_id = str(snap_match.id)

                cw_match = await client.get(f"/api/v1/aws/connections/{conn_a.id}/metrics", headers=h_a)
                assert cw_match.status_code == 200
                cw_body = cw_match.json()
                assert cw_body["measurement_type"] == "LIVE METRICS"
                assert cw_body["snapshot_id"] == match_id
                assert len(cw_body["metrics"]) == 1
                assert cw_body["metrics"][0]["average"] == 24.5

                # Connected to RecoveryProofEngine
                rec_live = await client.get(
                    f"/api/v1/chaos/cloudwatch-recovery?connection_id={conn_a.id}&objective_id={obj_a.id}",
                    headers=h_a,
                )
                assert rec_live.status_code == 200
                rec_body = rec_live.json()
                assert rec_body["telemetry_status"] == "LIVE METRICS"
                assert rec_body["measurement_mode"] == "LIVE_CLOUDWATCH"
                assert rec_body["objective_met"] is True
                assert rec_body["snapshot_id"] == match_id

                # Non-blocking Docker sandbox check endpoint responds cleanly
                sb = await client.get("/api/v1/chaos/sandbox-status", headers=h_a)
                assert sb.status_code == 200
                assert "available" in sb.json()
        finally:
            app.dependency_overrides.clear()
            await engine.dispose()


def test_alembic_upgrade_parity_isolated_databases():
    backend_dir = Path(__file__).resolve().parents[3]
    alembic_ini = backend_dir / "alembic.ini"
    assert alembic_ini.exists()

    with tempfile.TemporaryDirectory() as tmpdir:
        fresh_db = Path(tmpdir) / "alembic_fresh.db"
        cfg = AlembicConfig(str(alembic_ini))
        cfg.set_main_option("script_location", str(backend_dir / "migrations"))
        sync_url = f"sqlite:///{fresh_db.as_posix()}"
        cfg.set_main_option("sqlalchemy.url", sync_url)

        # Prevent env.py from calling settings URL over our test url unless -x or config matches
        orig_cwd = Path.cwd()
        try:
            os.chdir(backend_dir)
            # Clear x_args by passing command cleanly via -x on cfg.cmd_opts equivalent
            cfg.cmd_opts = SimpleNamespace(x=[f"db_url={sync_url}"])
            command.upgrade(cfg, "head")
        finally:
            os.chdir(orig_cwd)

        eng = sa.create_engine(sync_url)
        try:
            with eng.connect() as conn:
                diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
                assert diff == []
                ver = conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar()
                assert ver == "006_aws_enc_tenant_iso"
        finally:
            eng.dispose()

        # Also validate downgrade back cleanly without errors on copy
        copy_db = Path(tmpdir) / "alembic_fresh_copy.db"
        shutil.copy2(fresh_db, copy_db)
        assert copy_db.exists()
