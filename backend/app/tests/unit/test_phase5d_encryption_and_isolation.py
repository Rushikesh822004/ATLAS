"""
Phase 5D — AWS Credential Encryption, Error Sanitization, Explicit Tenant Isolation & Migration 006 Tests
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config as AlembicConfig
from cryptography.fernet import Fernet
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.database import Base, get_db
from app.core.encryption import decrypt_secret, encrypt_secret, resolve_aws_external_id
from app.core.security import hash_password
from app.main import app
from app.models import (
    ORPHANED_TENANT_ID,
    AWSConnection,
    ChangeRequest,
    ChangeStatus,
    ChaosExperiment,
    DebtStatus,
    RecoveryObjective,
    ResilienceDebt,
    SecurityFinding,
    Severity,
    SimulationScenario,
    User,
    UserRole,
)
from app.services.audit import record_audit_event
from app.services.aws.client_factory import AWSClientFactory, sanitize_aws_error


def test_fernet_encryption_roundtrip_and_prod_validation():
    key = Fernet.generate_key().decode("utf-8")
    ct = encrypt_secret("my-external-id-12345", key=key)
    assert ct and ct != "my-external-id-12345"
    assert decrypt_secret(ct, key=key) == "my-external-id-12345"

    # Tampered ciphertext fails closed
    with pytest.raises(ValueError, match="Failed to decrypt"):
        decrypt_secret(ct[:-4] + "AAAA", key=key)

    # Wrong key fails closed
    other_key = Fernet.generate_key().decode("utf-8")
    with pytest.raises(ValueError, match="Failed to decrypt"):
        decrypt_secret(ct, key=other_key)

    # Production requires ATLAS_DATA_ENCRYPTION_KEY and rejects invalid/reused keys
    base_prod = {
        "ENVIRONMENT": "production",
        "DEBUG": False,
        "SECRET_KEY": "prod-jwt-secret-key-with-sufficient-entropy-32c",
        "ATLAS_IDEMPOTENCY_SECRET": "prod-idempotency-secret-with-entropy-32chars",
        "ATLAS_PASSPORT_SECRET_KEY": "prod-passport-hmac-secret-with-entropy-32c",
    }
    with pytest.raises(ValueError, match="ATLAS_DATA_ENCRYPTION_KEY must be explicitly configured"):
        Settings(**base_prod, _env_file=None)

    with pytest.raises(ValueError, match="valid 32-byte URL-safe base64 Fernet key"):
        Settings(**base_prod, ATLAS_DATA_ENCRYPTION_KEY="not-a-fernet-key")

    # Development also rejects invalid key format if explicitly set
    with pytest.raises(ValueError, match="valid 32-byte URL-safe base64 Fernet key"):
        Settings(ENVIRONMENT="development", ATLAS_DATA_ENCRYPTION_KEY="invalid-key")


def test_resolve_aws_external_id_rejects_plaintext_in_production(monkeypatch):
    conn = SimpleNamespace(external_id="legacy-plaintext-ext", external_id_encrypted=None)
    monkeypatch.setenv("ENVIRONMENT", "development")
    from app.core import config as cfg_mod

    cfg_mod.get_settings.cache_clear()
    try:
        assert resolve_aws_external_id(conn) == "legacy-plaintext-ext"
    finally:
        cfg_mod.get_settings.cache_clear()

    prod_settings = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="prod-jwt-secret-key-with-sufficient-entropy-32c",
        ATLAS_IDEMPOTENCY_SECRET="prod-idempotency-secret-with-entropy-32chars",
        ATLAS_PASSPORT_SECRET_KEY="prod-passport-hmac-secret-with-entropy-32c",
        ATLAS_DATA_ENCRYPTION_KEY=Fernet.generate_key().decode("utf-8"),
    )
    monkeypatch.setattr("app.core.encryption.get_settings", lambda: prod_settings)
    with pytest.raises(ValueError, match="Plaintext AWS external_id is not permitted in production"):
        resolve_aws_external_id(conn)


def test_aws_error_sanitization_and_sts_compatibility():
    raw_err = RuntimeError(
        "An error occurred (AccessDenied) when calling AssumeRole: User: "
        "arn:aws:iam::123456789012:user/svc is not authorized with an explicit deny in "
        "a service control policy for external_id=super-secret-ext-id"
    )
    cleaned = sanitize_aws_error(raw_err, prefix="AWS STS validation failed")
    assert "AccessDenied" in cleaned
    assert "123456789012" not in cleaned
    assert "super-secret-ext-id" not in cleaned
    assert "service control policy" not in cleaned.lower()

    # Verify AWSClientFactory AssumeRole still passes ExternalId cleanly
    sts_client = MagicMock()
    sts_client.assume_role.return_value = {
        "Credentials": {
            "AccessKeyId": "ASIAEXAMPLE",
            "SecretAccessKey": "SECRET",
            "SessionToken": "TOKEN",
        }
    }
    verify_sts = MagicMock()
    verify_sts.get_caller_identity.return_value = {
        "Account": "123456789012",
        "Arn": "arn:aws:sts::123456789012:assumed-role/SampleReadOnlyRole/ATLASReadOnlyAudit",
    }
    base_sess = MagicMock()
    base_sess.get_credentials.return_value = object()
    base_sess.client.return_value = sts_client
    assumed_sess = MagicMock()
    assumed_sess.client.return_value = verify_sts

    boto3_mock = MagicMock()
    boto3_mock.Session.side_effect = [base_sess, assumed_sess]

    res = AWSClientFactory(boto3_module=boto3_mock).create_and_validate_session(
        region="ap-south-1",
        connection_mode="sts_assume_role",
        role_arn="arn:aws:iam::123456789012:role/SampleReadOnlyRole",
        external_id="decrypted-ext-id",
    )
    assert res.connected is True
    assert sts_client.assume_role.call_args.kwargs["ExternalId"] == "decrypted-ext-id"


@pytest.mark.asyncio
async def test_phase5d_aws_encryption_and_explicit_tenant_isolation():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "phase5d.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}", echo=False)
        session_maker = async_sessionmaker(engine, expire_on_commit=False)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async def override_get_db():
            async with session_maker() as s:
                yield s

        app.dependency_overrides[get_db] = override_get_db

        async with session_maker() as s:
            admin_a = User(
                id=uuid4(),
                email="admin_a@p5d.local",
                hashed_password=hash_password("Pass1234!"),
                full_name="Admin A",
                role=UserRole.ADMIN,
                tenant_id="tenant-5d-a",
                is_active=True,
            )
            admin_b = User(
                id=uuid4(),
                email="admin_b@p5d.local",
                hashed_password=hash_password("Pass1234!"),
                full_name="Admin B",
                role=UserRole.ADMIN,
                tenant_id="tenant-5d-b",
                is_active=True,
            )
            cr_b = ChangeRequest(
                id=uuid4(),
                tenant_id="tenant-5d-b",
                created_by_id=admin_b.id,
                title="Tenant B Change",
                parsed_changes={"resources": []},
                status=ChangeStatus.ANALYZED,
                raw_content_hmac=f"p5d-{uuid4().hex}",
                redacted_checksum="none",
            )
            s.add_all([admin_a, admin_b, cr_b])
            await s.flush()

            # Tenant B & Orphaned records across all 6 tables
            s.add_all([
                SecurityFinding(
                    id=uuid4(),
                    tenant_id="tenant-5d-b",
                    change_request_id=cr_b.id,
                    check_id="SEC-B",
                    title="Tenant B Finding",
                    description="desc",
                    severity=Severity.HIGH,
                    remediation="fix",
                ),
                SecurityFinding(
                    id=uuid4(),
                    tenant_id=ORPHANED_TENANT_ID,
                    change_request_id=None,
                    check_id="SEC-ORPHAN",
                    title="Orphan Finding",
                    description="desc",
                    severity=Severity.CRITICAL,
                    remediation="fix",
                ),
                ChaosExperiment(
                    id=uuid4(),
                    tenant_id="tenant-5d-b",
                    created_by_id=admin_b.id,
                    name="Tenant B Chaos",
                    experiment_type="cpu_stress",
                ),
                ChaosExperiment(
                    id=uuid4(),
                    tenant_id=ORPHANED_TENANT_ID,
                    name="Orphan Chaos",
                    experiment_type="cpu_stress",
                ),
                SimulationScenario(
                    id=uuid4(),
                    tenant_id="tenant-5d-b",
                    created_by_id=admin_b.id,
                    name="Tenant B Sim",
                ),
                SimulationScenario(
                    id=uuid4(),
                    tenant_id=ORPHANED_TENANT_ID,
                    name="Orphan Sim",
                ),
                RecoveryObjective(
                    id=uuid4(),
                    tenant_id="tenant-5d-b",
                    owner_id=admin_b.id,
                    service_name="svc-b",
                    max_mttd_seconds=5.0,
                    max_mttr_seconds=10.0,
                ),
                RecoveryObjective(
                    id=uuid4(),
                    tenant_id=ORPHANED_TENANT_ID,
                    service_name="svc-orphan",
                    max_mttd_seconds=5.0,
                    max_mttr_seconds=10.0,
                ),
                ResilienceDebt(
                    id=uuid4(),
                    tenant_id="tenant-5d-b",
                    change_request_id=cr_b.id,
                    title="Tenant B Debt",
                    description="desc",
                    severity=Severity.MEDIUM,
                    suggested_remediation="fix",
                    status=DebtStatus.OPEN,
                ),
                ResilienceDebt(
                    id=uuid4(),
                    tenant_id=ORPHANED_TENANT_ID,
                    title="Orphan Debt",
                    description="desc",
                    severity=Severity.MEDIUM,
                    suggested_remediation="fix",
                    status=DebtStatus.OPEN,
                ),
            ])
            await record_audit_event(db=s, user=admin_b, action="b_action", resource_type="test", resource_id="1")
            await record_audit_event(db=s, user=None, action="sys_orphan_action", resource_type="test", resource_id="2")
            await s.commit()

        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                login_a = await client.post("/api/v1/auth/login", json={"email": "admin_a@p5d.local", "password": "Pass1234!"})
                h_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

                # 1. AWS connection encrypts external_id at rest and never exposes plaintext
                create_conn = await client.post(
                    "/api/v1/aws/connections",
                    headers=h_a,
                    json={
                        "name": "Tenant A AWS",
                        "region": "ap-south-1",
                        "connection_mode": "sts_assume_role",
                        "role_arn": "arn:aws:iam::123456789012:role/SampleReadOnlyRole",
                        "external_id": "secret-external-id-a",
                    },
                )
                assert create_conn.status_code == 201
                conn_body = create_conn.json()
                assert conn_body["has_external_id"] is True
                assert "secret-external-id-a" not in json.dumps(conn_body)

                async with session_maker() as s:
                    db_conn = (await s.execute(select_stmt := sa.select(AWSConnection))).scalar_one()
                    assert db_conn.external_id is None
                    assert db_conn.external_id_encrypted is not None
                    assert "secret-external-id-a" not in db_conn.external_id_encrypted
                    assert resolve_aws_external_id(db_conn) == "secret-external-id-a"
                    assert select_stmt is not None

                # 2. Tenant A sees ZERO Tenant B or Orphaned records across all 6 tables
                assert (await client.get("/api/v1/security/findings", headers=h_a)).json() == []
                assert (await client.get("/api/v1/chaos/experiments", headers=h_a)).json() == []
                assert (await client.get("/api/v1/simulations/history", headers=h_a)).json() == []
                assert (await client.get("/api/v1/chaos/objectives", headers=h_a)).json() == []
                assert (await client.get("/api/v1/resilience/debt", headers=h_a)).json() == []

                audit_a = await client.get("/api/v1/memory/audit-events", headers=h_a)
                actions_a = {ev["action"] for ev in audit_a.json()["events"]}
                assert "b_action" not in actions_a
                assert "sys_orphan_action" not in actions_a
                assert "aws_connection_created" in actions_a
        finally:
            app.dependency_overrides.clear()
            await engine.dispose()


def test_migration_006_upgrade_downgrade_isolated_db(monkeypatch):
    backend_dir = Path(__file__).resolve().parents[3]
    alembic_ini = backend_dir / "alembic.ini"
    fernet_key = Fernet.generate_key().decode("utf-8")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        mig_db = Path(tmpdir) / "mig_006.db"
        sync_url = f"sqlite:///{mig_db.as_posix()}"
        cfg = AlembicConfig(str(alembic_ini))
        cfg.set_main_option("script_location", str(backend_dir / "migrations"))
        cfg.set_main_option("sqlalchemy.url", sync_url)
        cfg.cmd_opts = SimpleNamespace(x=[f"db_url={sync_url}"])

        orig_cwd = Path.cwd()
        try:
            os.chdir(backend_dir)
            # Step 1: Upgrade to 005
            command.upgrade(cfg, "005_sync_platform_settings")

            eng = sa.create_engine(sync_url)
            with eng.begin() as conn:
                u_id = uuid4().hex
                cr_id = uuid4().hex
                aws_id = uuid4().hex
                conn.execute(
                    sa.text(
                        "INSERT INTO users (id, email, hashed_password, full_name, role, tenant_id, is_active, created_at, updated_at) "
                        "VALUES (:id, 'm@t.local', 'h', 'M User', 'ADMIN', 'tenant-mig', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                    ),
                    {"id": u_id},
                )
                conn.execute(
                    sa.text(
                        "INSERT INTO change_requests (id, tenant_id, created_by_id, title, terraform_plan, parsed_changes, status, raw_content_hmac, redacted_checksum, revision_number, is_active_revision, created_at, updated_at) "
                        "VALUES (:id, 'tenant-mig', :u, 'CR1', '{}', '{}', 'ANALYZED', 'hmac1', 'chk1', 1, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                    ),
                    {"id": cr_id, "u": u_id},
                )
                conn.execute(
                    sa.text(
                        "INSERT INTO aws_connections (id, tenant_id, name, region, connection_mode, status, service_permissions, external_id, created_at, updated_at) "
                        "VALUES (:id, 'tenant-mig', 'Conn', 'ap-south-1', 'sts_assume_role', 'connected', '{}', 'plain-ext-006', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                    ),
                    {"id": aws_id},
                )
                # Insert linked + orphaned rows in the 6 tables
                conn.execute(
                    sa.text(
                        "INSERT INTO security_findings (id, change_request_id, check_id, title, description, severity, affected_resources, evidence, remediation, is_resolved, found_at, created_at, updated_at) "
                        "VALUES (:id1, :cr, 'C1', 'T1', 'D', 'HIGH', '[]', '{}', 'R', 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP), "
                        "(:id2, NULL, 'C2', 'Live', 'D', 'HIGH', '[]', '{\"tenant_id\": \"tenant-live\"}', 'R', 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP), "
                        "(:id3, NULL, 'C3', 'Orphan', 'D', 'HIGH', '[]', '{}', 'R', 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                    ),
                    {"id1": uuid4().hex, "id2": uuid4().hex, "id3": uuid4().hex, "cr": cr_id},
                )
                conn.execute(
                    sa.text(
                        "INSERT INTO audit_events (id, user_id, action, resource_type, occurred_at) "
                        "VALUES (:id1, :u, 'login', 'auth', CURRENT_TIMESTAMP), (:id2, NULL, 'sys', 'auth', CURRENT_TIMESTAMP)"
                    ),
                    {"id1": uuid4().hex, "u": u_id, "id2": uuid4().hex},
                )
            eng.dispose()

            # Step 2: Upgrade to 006 MUST fail safely when key is missing and plaintext exists
            monkeypatch.delenv("ATLAS_DATA_ENCRYPTION_KEY", raising=False)
            with pytest.raises(RuntimeError, match="ATLAS_DATA_ENCRYPTION_KEY"):
                command.upgrade(cfg, "head")

            # Verify plaintext was NOT lost on failed upgrade
            eng = sa.create_engine(sync_url)
            with eng.connect() as conn:
                plain = conn.execute(sa.text("SELECT external_id FROM aws_connections")).scalar()
                assert plain == "plain-ext-006"
            eng.dispose()

            # Step 3: Upgrade to 006 with valid key succeeds
            monkeypatch.setenv("ATLAS_DATA_ENCRYPTION_KEY", fernet_key)
            command.upgrade(cfg, "head")

            eng = sa.create_engine(sync_url)
            with eng.connect() as conn:
                row = conn.execute(sa.text("SELECT external_id, external_id_encrypted FROM aws_connections")).fetchone()
                assert row[0] is None
                assert row[1] is not None
                assert Fernet(fernet_key.encode()).decrypt(row[1].encode()).decode() == "plain-ext-006"

                sf_tenants = dict(conn.execute(sa.text("SELECT check_id, tenant_id FROM security_findings")).fetchall())
                assert sf_tenants == {"C1": "tenant-mig", "C2": "tenant-live", "C3": ORPHANED_TENANT_ID}

                ae_tenants = dict(conn.execute(sa.text("SELECT action, tenant_id FROM audit_events")).fetchall())
                assert ae_tenants == {"login": "tenant-mig", "sys": ORPHANED_TENANT_ID}
            eng.dispose()

            # Step 4: Downgrade MUST abort safely if key is unavailable
            monkeypatch.delenv("ATLAS_DATA_ENCRYPTION_KEY", raising=False)
            with pytest.raises(RuntimeError, match="ATLAS_DATA_ENCRYPTION_KEY"):
                command.downgrade(cfg, "005_sync_platform_settings")

            # Step 5: Downgrade with valid key restores plaintext external_id without data loss
            monkeypatch.setenv("ATLAS_DATA_ENCRYPTION_KEY", fernet_key)
            command.downgrade(cfg, "005_sync_platform_settings")

            eng = sa.create_engine(sync_url)
            with eng.connect() as conn:
                plain_restored = conn.execute(sa.text("SELECT external_id FROM aws_connections")).scalar()
                assert plain_restored == "plain-ext-006"
                ver = conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar()
                assert ver == "005_sync_platform_settings"
            eng.dispose()
        finally:
            os.chdir(orig_cwd)
