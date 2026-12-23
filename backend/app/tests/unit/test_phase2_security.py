"""
Phase 2A Security Remediation Regression Tests
Covers Passport verification auth/tenant isolation, cross-tenant & orphaned-record
containment, password-change token revocation, Passport signing key separation,
CI Passport RBAC enforcement, and ambient AWS credential restrictions.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.core.database import get_db
from app.core.security import hash_password
from app.main import app
from app.models import (
    AuditEvent,
    Base,
    ChaosExperiment,
    DebtStatus,
    ExperimentStatus,
    RecoveryObjective,
    ResilienceDebt,
    Severity,
    SimulationScenario,
    User,
    UserRole,
)
from app.services.aws.client_factory import AWSClientFactory
from app.services.demo_scenarios import DEMO_SCENARIOS


def _sample_plan() -> dict:
    for s in DEMO_SCENARIOS:
        if s["id"] == "scenario-c":
            return s["terraform_plan"]
    raise AssertionError("scenario-c not found")


@pytest.mark.asyncio
async def test_phase2_security_controls_isolated_db():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "pytest_phase2_security.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", poolclass=NullPool)
        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async def _override_db():
            async with session_maker() as session:
                yield session

        app.dependency_overrides[get_db] = _override_db

        async with session_maker() as s:
            admin_a = User(
                id=uuid4(),
                email="admin-a@sec.local",
                full_name="Tenant A Admin",
                hashed_password=hash_password("PassA1234!"),
                role=UserRole.ADMIN,
                tenant_id="tenant-a",
                is_active=True,
            )
            eng_a = User(
                id=uuid4(),
                email="eng-a@sec.local",
                full_name="Tenant A Engineer",
                hashed_password=hash_password("PassA1234!"),
                role=UserRole.ENGINEER,
                tenant_id="tenant-a",
                is_active=True,
            )
            rev_a = User(
                id=uuid4(),
                email="rev-a@sec.local",
                full_name="Tenant A Reviewer",
                hashed_password=hash_password("PassA1234!"),
                role=UserRole.REVIEWER,
                tenant_id="tenant-a",
                is_active=True,
            )
            admin_b = User(
                id=uuid4(),
                email="admin-b@sec.local",
                full_name="Tenant B Admin",
                hashed_password=hash_password("PassB1234!"),
                role=UserRole.ADMIN,
                tenant_id="tenant-b",
                is_active=True,
            )
            s.add_all([admin_a, eng_a, rev_a, admin_b])
            await s.commit()

        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                async def _login(email: str, password: str) -> dict:
                    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
                    assert res.status_code == 200
                    return res.json()

                tok_adm_a = (await _login("admin-a@sec.local", "PassA1234!"))["access_token"]
                tok_eng_a = (await _login("eng-a@sec.local", "PassA1234!"))["access_token"]
                tok_rev_a = (await _login("rev-a@sec.local", "PassA1234!"))["access_token"]
                tok_adm_b = (await _login("admin-b@sec.local", "PassB1234!"))["access_token"]

                h_adm_a = {"Authorization": f"Bearer {tok_adm_a}"}
                h_eng_a = {"Authorization": f"Bearer {tok_eng_a}"}
                h_rev_a = {"Authorization": f"Bearer {tok_rev_a}"}
                h_adm_b = {"Authorization": f"Bearer {tok_adm_b}"}

                # ── 1. Passport Verification Auth & Cross-Tenant Isolation ───
                cr_a = await client.post(
                    "/api/v1/changes/",
                    headers=h_adm_a,
                    json={"title": "Tenant A Plan", "terraform_plan": _sample_plan(), "force_reanalysis": True},
                )
                assert cr_a.status_code == 201
                change_id_a = cr_a.json()["id"]

                p_a = await client.post(f"/api/v1/passports/generate/{change_id_a}", headers=h_adm_a)
                assert p_a.status_code == 200
                passport_id_a = p_a.json()["passport_id"]

                # Unauthenticated GET/POST verify rejected
                assert (await client.get(f"/api/v1/passports/{passport_id_a}/verify")).status_code in (401, 403)
                assert (await client.post(f"/api/v1/passports/{passport_id_a}/verify")).status_code in (401, 403)

                # Cross-tenant verify returns 404 without leaking Passport metadata
                assert (await client.get(f"/api/v1/passports/{passport_id_a}/verify", headers=h_adm_b)).status_code == 404
                assert (await client.post(f"/api/v1/passports/{passport_id_a}/verify", headers=h_adm_b)).status_code == 404

                # Same-tenant verify succeeds
                ok_v = await client.get(f"/api/v1/passports/{passport_id_a}/verify", headers=h_eng_a)
                assert ok_v.status_code == 200
                assert ok_v.json()["is_valid"] is True

                # ── 2. Cross-Tenant & Orphaned (IS NULL) Record Containment ──
                sim_a = await client.post(
                    "/api/v1/simulations/compare",
                    headers=h_adm_a,
                    json={"name": "Tenant A Private Sim", "persist": True},
                )
                assert sim_a.status_code == 200

                obj_a = await client.post(
                    "/api/v1/chaos/objectives",
                    headers=h_adm_a,
                    json={"service_name": "Tenant-A-SLO", "max_mttd_seconds": 5.0, "max_mttr_seconds": 20.0, "min_availability_percent": 99.5},
                )
                assert obj_a.status_code == 201
                obj_a_id = obj_a.json()["id"]

                orphan_sim_id = uuid4()
                orphan_obj_id = uuid4()
                orphan_debt_id = uuid4()
                orphan_audit_id = uuid4()
                staged_cross_obj_exp_id = uuid4()

                async with session_maker() as s:
                    s.add(
                        SimulationScenario(
                            id=orphan_sim_id,
                            created_by_id=None,
                            change_request_id=None,
                            name="Orphaned Global Scenario",
                            baseline_config={},
                            alternative_config={},
                            comparison_result={},
                            status="completed",
                        )
                    )
                    s.add(
                        RecoveryObjective(
                            id=orphan_obj_id,
                            owner_id=None,
                            service_name="Orphaned Global SLO",
                            max_mttd_seconds=10.0,
                            max_mttr_seconds=30.0,
                            min_availability_percent=99.0,
                        )
                    )
                    s.add(
                        ResilienceDebt(
                            id=orphan_debt_id,
                            change_request_id=None,
                            reported_by_id=None,
                            title="Orphaned Debt Item",
                            description="Unowned orphan row",
                            severity=Severity.HIGH,
                            status=DebtStatus.OPEN,
                            suggested_remediation="Remediate orphaned resource safely.",
                        )
                    )
                    s.add(
                        AuditEvent(
                            id=orphan_audit_id,
                            user_id=None,
                            action="orphaned_system_action",
                            resource_type="system",
                            resource_id="none",
                        )
                    )
                    # Stage a Tenant B experiment whose configuration references Tenant A's RecoveryObjective
                    s.add(
                        ChaosExperiment(
                            id=staged_cross_obj_exp_id,
                            created_by_id=admin_b.id,
                            name="Tenant B Staged Cross-Objective Test",
                            experiment_type="cpu_stress",
                            target={"resource": "mock-sandbox-1"},
                            configuration={
                                "duration_seconds": 30,
                                "parameters": {},
                                "execution_mode": "SIMULATED",
                                "objective_id": str(obj_a_id),
                            },
                            status=ExperimentStatus.QUEUED,
                        )
                    )
                    await s.commit()

                # Simulations: Tenant B sees neither Tenant A's sim nor orphan
                hist_b = await client.get("/api/v1/simulations/history", headers=h_adm_b)
                assert hist_b.status_code == 200
                assert hist_b.json() == []
                hist_a = await client.get("/api/v1/simulations/history", headers=h_adm_a)
                assert len(hist_a.json()) == 1
                assert hist_a.json()[0]["name"] == "Tenant A Private Sim"

                # Audit Events: Tenant B does not see Tenant A or orphaned events
                audit_b = await client.get("/api/v1/memory/audit-events", headers=h_adm_b)
                assert audit_b.status_code == 200
                b_actions = {e["action"] for e in audit_b.json()["events"]}
                assert "orphaned_system_action" not in b_actions
                assert "passport_issued" not in b_actions

                # Chaos RecoveryObjectives: Tenant B sees neither Tenant A's nor orphaned SLO
                objs_b = await client.get("/api/v1/chaos/objectives", headers=h_adm_b)
                assert objs_b.status_code == 200
                assert objs_b.json() == []

                # Tenant B cannot reference Tenant A's or orphaned RecoveryObjective during creation or execution
                bad_exp_a = await client.post(
                    "/api/v1/chaos/experiments",
                    headers=h_adm_b,
                    json={
                        "name": "Cross-Tenant Obj",
                        "experiment_type": "cpu_stress",
                        "target_resource": "mock-sandbox-1",
                        "objective_id": obj_a_id,
                        "auto_execute": True,
                    },
                )
                assert bad_exp_a.status_code == 404
                bad_exp_orphan = await client.post(
                    "/api/v1/chaos/experiments",
                    headers=h_adm_b,
                    json={
                        "name": "Orphan Obj",
                        "experiment_type": "cpu_stress",
                        "target_resource": "mock-sandbox-1",
                        "objective_id": str(orphan_obj_id),
                        "auto_execute": True,
                    },
                )
                assert bad_exp_orphan.status_code == 404

                bad_exec = await client.post(
                    f"/api/v1/chaos/experiments/{staged_cross_obj_exp_id}/execute",
                    headers=h_adm_b,
                )
                assert bad_exec.status_code == 404

                # Resilience Debt & Dashboard: Tenant B sees neither Tenant A's nor orphaned debt
                debt_b = await client.get("/api/v1/resilience/debt", headers=h_adm_b)
                assert debt_b.status_code == 200
                assert debt_b.json() == []
                mut_orphan = await client.put(
                    f"/api/v1/resilience/debt/{orphan_debt_id}/status",
                    headers=h_adm_b,
                    json={"status": "resolved", "resolution_notes": "Attempt cross-tenant mutation"},
                )
                assert mut_orphan.status_code == 404
                dash_b = await client.get("/api/v1/dashboard/stats", headers=h_adm_b)
                assert dash_b.status_code == 200
                assert dash_b.json()["open_resilience_debt"] == 0

                # ── 3. Password-Change Token & Refresh Revocation ─────────────
                login_bundle = await _login("eng-a@sec.local", "PassA1234!")
                old_access = login_bundle["access_token"]
                old_refresh = login_bundle["refresh_token"]

                chg_pwd = await client.post(
                    "/api/v1/auth/change-password",
                    headers={"Authorization": f"Bearer {old_access}"},
                    json={"current_password": "PassA1234!", "new_password": "NewStrongPass999!"},
                )
                assert chg_pwd.status_code == 200

                # Old access and refresh tokens must be rejected immediately
                assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_access}"})).status_code == 401
                assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})).status_code == 401

                # New login after password change works cleanly
                new_bundle = await _login("eng-a@sec.local", "NewStrongPass999!")
                assert (
                    await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_bundle['access_token']}"})
                ).status_code == 200
                assert (
                    await client.post("/api/v1/auth/refresh", json={"refresh_token": new_bundle["refresh_token"]})
                ).status_code == 200

                # ── 4. CI Endpoint RBAC Enforcement ───────────────────────────
                ci_eng_gen = await client.post(
                    "/api/v1/ci/evaluate",
                    headers={"Authorization": f"Bearer {new_bundle['access_token']}"},
                    json={"title": "Eng CI Bypass Attempt", "terraform_plan": _sample_plan(), "auto_generate_passport": True},
                )
                assert ci_eng_gen.status_code == 403

                ci_rev_gen = await client.post(
                    "/api/v1/ci/evaluate",
                    headers=h_rev_a,
                    json={"title": "Rev CI Bypass Attempt", "terraform_plan": _sample_plan(), "auto_generate_passport": True},
                )
                assert ci_rev_gen.status_code == 403

                ci_eng_no_gen = await client.post(
                    "/api/v1/ci/evaluate",
                    headers={"Authorization": f"Bearer {new_bundle['access_token']}"},
                    json={"title": "Eng Safe Eval Only", "terraform_plan": _sample_plan(), "auto_generate_passport": False},
                )
                assert ci_eng_no_gen.status_code == 200
                assert ci_eng_no_gen.json()["passport_id"] is None

                ci_adm_gen = await client.post(
                    "/api/v1/ci/evaluate",
                    headers=h_adm_a,
                    json={"title": "Admin CI Passport Issue", "terraform_plan": _sample_plan(), "auto_generate_passport": True},
                )
                assert ci_adm_gen.status_code == 200
                assert ci_adm_gen.json()["passport_id"] is not None

                async with session_maker() as s:
                    issued_audits = (
                        await s.execute(
                            select(AuditEvent).where(
                                AuditEvent.action == "passport_issued",
                                AuditEvent.resource_id == ci_adm_gen.json()["passport_id"],
                            )
                        )
                    ).scalars().all()
                    assert len(issued_audits) == 1

                # ── 5. Ambient AWS Credential Containment ─────────────────────
                amb_res = await client.post(
                    "/api/v1/aws/connections",
                    headers=h_adm_a,
                    json={"name": "Host Ambient Attempt", "region": "ap-south-1", "connection_mode": "ambient_iam"},
                )
                assert amb_res.status_code == 403

                # STS AssumeRole registration still succeeds cleanly
                sts_res = await client.post(
                    "/api/v1/aws/connections",
                    headers=h_adm_a,
                    json={
                        "name": "Scoped STS Connection",
                        "region": "ap-south-1",
                        "connection_mode": "sts_assume_role",
                        "role_arn": "arn:aws:iam::123456789012:role/SampleReadOnlyRole",
                    },
                )
                assert sts_res.status_code == 201

                factory_check = AWSClientFactory().create_and_validate_session(
                    region="ap-south-1",
                    connection_mode="ambient_iam",
                )
                assert factory_check.connected is False
                assert factory_check.status == "error"
                assert "ATLAS_ALLOW_AMBIENT_IAM=false" in (factory_check.reason or "")
        finally:
            app.dependency_overrides.clear()
            await engine.dispose()


def test_passport_signing_key_configuration():
    # Dedicated ATLAS_PASSPORT_SECRET_KEY resolves separately from JWT SECRET_KEY
    cfg_explicit = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="jwt-secret-distinct-production-key-32-chars",
        ATLAS_PASSPORT_SECRET_KEY="passport-hmac-dedicated-secret-32-chars",
        ATLAS_IDEMPOTENCY_SECRET="idempotency-dedicated-prod-key-32-chars",
        ATLAS_DATA_ENCRYPTION_KEY="cHJvZC1kYXRhLWVuYy1rZXktMzJieXRlcy0wMDAwMDE=",
    )
    assert cfg_explicit.passport_key == "passport-hmac-dedicated-secret-32-chars"
    assert cfg_explicit.passport_key != cfg_explicit.SECRET_KEY

    # Dev fallback remains separated from JWT SECRET_KEY
    cfg_dev = Settings(
        ENVIRONMENT="development",
        SECRET_KEY="jwt-dev-secret-key-32-characters-long",
        ATLAS_PASSPORT_SECRET_KEY=None,
        PASSPORT_SIGNING_KEY=None,
    )
    assert cfg_dev.passport_key != cfg_dev.SECRET_KEY

    # Production refuses missing dedicated Passport key
    with pytest.raises(ValueError, match="ATLAS_PASSPORT_SECRET_KEY"):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="jwt-prod-secret-key-32-characters-long",
            ATLAS_IDEMPOTENCY_SECRET="idempotency-dedicated-prod-key-32-chars",
            ATLAS_DATA_ENCRYPTION_KEY="cHJvZC1kYXRhLWVuYy1rZXktMzJieXRlcy0wMDAwMDE=",
            ATLAS_PASSPORT_SECRET_KEY=None,
            PASSPORT_SIGNING_KEY=None,
        )

    # Production refuses reusing JWT SECRET_KEY for Passport signing
    shared_key = "shared-secret-key-should-be-rejected-in-prod"
    with pytest.raises(ValueError, match="distinct from JWT SECRET_KEY"):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY=shared_key,
            ATLAS_PASSPORT_SECRET_KEY=shared_key,
            ATLAS_IDEMPOTENCY_SECRET="idempotency-dedicated-prod-key-32-chars",
        )
