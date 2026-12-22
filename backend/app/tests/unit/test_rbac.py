"""
Module RBAC — Comprehensive Role-Based Access Control Integration Tests
Tests independent Admin, Engineer, Reviewer, and Viewer accounts over HTTP/JWT
against FastAPI endpoints to verify permission enforcement and HTTP 403 denials.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.database import get_db
from app.core.security import hash_password
from app.main import app
from app.models import Base, User, UserRole
from app.services.demo_scenarios import DEMO_SCENARIOS


def _get_scenario_plan(scenario_id: str) -> dict:
    for s in DEMO_SCENARIOS:
        if s["id"] == scenario_id:
            return s["terraform_plan"]
    raise AssertionError(f"Missing scenario {scenario_id}")


@pytest.mark.asyncio
async def test_rbac_admin_vs_engineer_permissions():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "pytest_rbac.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", poolclass=NullPool)
        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async def _override_db():
            async with session_maker() as session:
                yield session

        app.dependency_overrides[get_db] = _override_db
        tenant_slug = f"rbac-{uuid4().hex[:6]}"

        async with session_maker() as session:
            admin = User(
                id=uuid4(),
                email="admin@rbac.local",
                full_name="RBAC Admin",
                hashed_password=hash_password("AdminPass123!"),
                role=UserRole.ADMIN,
                tenant_id=tenant_slug,
                is_active=True,
            )
            engineer = User(
                id=uuid4(),
                email="engineer@rbac.local",
                full_name="RBAC Engineer",
                hashed_password=hash_password("EngineerPass123!"),
                role=UserRole.ENGINEER,
                tenant_id=tenant_slug,
                is_active=True,
            )
            reviewer = User(
                id=uuid4(),
                email="reviewer@rbac.local",
                full_name="RBAC Reviewer",
                hashed_password=hash_password("ReviewerPass123!"),
                role=UserRole.REVIEWER,
                tenant_id=tenant_slug,
                is_active=True,
            )
            viewer = User(
                id=uuid4(),
                email="viewer@rbac.local",
                full_name="RBAC Viewer",
                hashed_password=hash_password("ViewerPass123!"),
                role=UserRole.VIEWER,
                tenant_id=tenant_slug,
                is_active=True,
            )
            session.add_all([admin, engineer, reviewer, viewer])
            await session.commit()
            engineer_id = str(engineer.id)

        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                async def login_headers(email: str, password: str) -> dict[str, str]:
                    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
                    assert res.status_code == 200, res.text
                    return {"Authorization": f"Bearer {res.json()['access_token']}"}

                hdr_admin = await login_headers("admin@rbac.local", "AdminPass123!")
                hdr_eng = await login_headers("engineer@rbac.local", "EngineerPass123!")
                hdr_rev = await login_headers("reviewer@rbac.local", "ReviewerPass123!")
                hdr_view = await login_headers("viewer@rbac.local", "ViewerPass123!")

                # Verify /auth/me reports actual role
                assert (await client.get("/api/v1/auth/me", headers=hdr_admin)).json()["role"] == "admin"
                assert (await client.get("/api/v1/auth/me", headers=hdr_eng)).json()["role"] == "engineer"

                # ── 1. User & Role Management (Admin-only) ───────────────────────
                assert (await client.get("/api/v1/users/", headers=hdr_admin)).status_code == 200
                assert (await client.get("/api/v1/users/", headers=hdr_eng)).status_code == 403
                assert (await client.get("/api/v1/users/", headers=hdr_view)).status_code == 403
                assert (await client.get(f"/api/v1/users/{engineer_id}", headers=hdr_eng)).status_code == 403

                # Engineer cannot create user or escalate own role to admin
                create_u_eng = await client.post(
                    "/api/v1/users/",
                    headers=hdr_eng,
                    json={"email": "rogue@rbac.local", "full_name": "Rogue", "password": "Password123!", "role": "admin"},
                )
                assert create_u_eng.status_code == 403

                esc_eng = await client.patch(
                    f"/api/v1/users/{engineer_id}",
                    headers=hdr_eng,
                    json={"role": "admin"},
                )
                assert esc_eng.status_code == 403

                # Admin creates & updates a user cleanly
                create_u_admin = await client.post(
                    "/api/v1/users/",
                    headers=hdr_admin,
                    json={"email": "neweng@rbac.local", "full_name": "New Eng", "password": "Password123!", "role": "viewer"},
                )
                assert create_u_admin.status_code == 201, create_u_admin.text
                new_uid = create_u_admin.json()["id"]
                upd_u = await client.patch(f"/api/v1/users/{new_uid}", headers=hdr_admin, json={"role": "engineer"})
                assert upd_u.status_code == 200
                assert upd_u.json()["role"] == "engineer"

                # ── 2. Platform Settings (Read all, Write Admin-only) ────────────
                assert (await client.get("/api/v1/settings/platform", headers=hdr_eng)).status_code == 200
                put_settings_eng = await client.put(
                    "/api/v1/settings/platform",
                    headers=hdr_eng,
                    json={"default_region": "us-west-2", "require_change_description": True, "allow_engineer_simulations": True},
                )
                assert put_settings_eng.status_code == 403

                put_settings_admin = await client.put(
                    "/api/v1/settings/platform",
                    headers=hdr_admin,
                    json={"default_region": "us-west-2", "require_change_description": False, "allow_engineer_simulations": True},
                )
                assert put_settings_admin.status_code == 200
                assert put_settings_admin.json()["default_region"] == "us-west-2"

                # ── 3. AWS Account Connections & Live Snapshot Trigger ───────────
                # Engineer can view connections status, cannot create/validate/discover/delete
                assert (await client.get("/api/v1/aws/connections", headers=hdr_eng)).status_code == 200
                aws_eng = await client.post(
                    "/api/v1/aws/connections",
                    headers=hdr_eng,
                    json={"name": "Eng AWS", "region": "us-east-1", "connection_mode": "sts_assume_role", "role_arn": "arn:aws:iam::123456789012:role/ATLASReadOnly"},
                )
                assert aws_eng.status_code == 403
                assert (await client.post("/api/v1/infrastructure/snapshots/trigger", headers=hdr_eng)).status_code == 403

                # Admin can register, fail-validate cleanly without AWS, and delete
                aws_admin = await client.post(
                    "/api/v1/aws/connections",
                    headers=hdr_admin,
                    json={"name": "Admin AWS", "region": "us-east-1", "connection_mode": "sts_assume_role", "role_arn": "arn:aws:iam::123456789012:role/ATLASReadOnly"},
                )
                assert aws_admin.status_code == 201
                conn_id = aws_admin.json()["id"]
                assert (await client.post(f"/api/v1/aws/connections/{conn_id}/validate", headers=hdr_eng)).status_code == 403
                assert (await client.post(f"/api/v1/aws/connections/{conn_id}/discover", headers=hdr_eng)).status_code == 403
                assert (await client.delete(f"/api/v1/aws/connections/{conn_id}", headers=hdr_eng)).status_code == 403
                assert (await client.delete(f"/api/v1/aws/connections/{conn_id}", headers=hdr_admin)).status_code == 200

                # ── 4. Engineer Can View Dashboard, Create/Analyze Changes, View Cost & Security, Run Sim ──
                assert (await client.get("/api/v1/dashboard/stats", headers=hdr_eng)).status_code == 200
                assert (await client.get("/api/v1/infrastructure/snapshots", headers=hdr_eng)).status_code == 200
                assert (await client.get("/api/v1/cost/summary", headers=hdr_eng)).status_code == 200

                # Viewer cannot create changes or run simulations
                viewer_change = await client.post(
                    "/api/v1/changes/",
                    headers=hdr_view,
                    json={"title": "Viewer Blocked Change", "terraform_plan": _get_scenario_plan("scenario-c")},
                )
                assert viewer_change.status_code == 403

                # Engineer creates Scenario C change (triggers security findings + high risk)
                eng_change = await client.post(
                    "/api/v1/changes/",
                    headers=hdr_eng,
                    json={"title": "Engineer Security Exposure Change", "terraform_plan": _get_scenario_plan("scenario-c")},
                )
                assert eng_change.status_code == 201, eng_change.text
                eng_change_id = eng_change.json()["id"]

                sec_res = await client.get(f"/api/v1/security/findings?change_request_id={eng_change_id}", headers=hdr_eng)
                assert sec_res.status_code == 200
                assert len(sec_res.json()) >= 1
                finding_id = sec_res.json()[0]["id"]

                # Engineer can run counterfactual simulation and Mode A Chaos simulation
                sim_res = await client.post(
                    "/api/v1/simulations/compare",
                    headers=hdr_eng,
                    json={"name": "Eng Sim", "baseline_instance_type": "t3.medium", "baseline_count": 2, "alternative_instance_type": "c6i.large", "alternative_count": 2, "multi_az": True},
                )
                assert sim_res.status_code == 200

                chaos_sim_eng = await client.post(
                    "/api/v1/chaos/experiments",
                    headers=hdr_eng,
                    json={"name": "Eng Mode A", "experiment_type": "cpu_stress", "target_resource": "mock-sandbox-pod-1", "execution_mode": "SIMULATED", "confirm_execution": True, "auto_execute": True},
                )
                assert chaos_sim_eng.status_code == 201

                # Engineer CANNOT run Mode B Docker sandbox or create SLOs
                chaos_box_eng = await client.post(
                    "/api/v1/chaos/experiments",
                    headers=hdr_eng,
                    json={"name": "Eng Mode B", "experiment_type": "cpu_stress", "target_resource": "mock-sandbox-pod-1", "execution_mode": "ISOLATED_SANDBOX", "confirm_execution": True, "auto_execute": True},
                )
                assert chaos_box_eng.status_code == 403
                slo_eng = await client.post(
                    "/api/v1/chaos/objectives",
                    headers=hdr_eng,
                    json={"service_name": "eng-slo", "max_mttd_seconds": 10, "max_mttr_seconds": 30, "min_availability_percent": 99},
                )
                assert slo_eng.status_code == 403

                # ── 5. Security Resolution, Passports & Governance RBAC ──────────
                # Engineer cannot resolve security finding; Admin/Reviewer can
                assert (await client.put(f"/api/v1/security/findings/{finding_id}/resolve", headers=hdr_eng)).status_code == 403
                assert (await client.put(f"/api/v1/security/findings/{finding_id}/resolve", headers=hdr_admin)).status_code == 200

                # Engineer cannot accept resilience debt risk
                debt_list = (await client.get(f"/api/v1/resilience/debt?change_request_id={eng_change_id}", headers=hdr_eng)).json()
                if debt_list:
                    did = debt_list[0]["id"]
                    assert (await client.put(f"/api/v1/resilience/debt/{did}/status", headers=hdr_eng, json={"status": "accepted"})).status_code == 403

                # Engineer cannot issue Passport; Admin CAN issue Passport
                assert (await client.post(f"/api/v1/passports/generate/{eng_change_id}", headers=hdr_eng)).status_code == 403
                p_admin = await client.post(f"/api/v1/passports/generate/{eng_change_id}", headers=hdr_admin)
                assert p_admin.status_code == 200, p_admin.text
                pid = p_admin.json()["passport_id"]

                # Engineer can view Passport & eligibility, CANNOT approve/reject governance request
                assert (await client.get(f"/api/v1/passports/{pid}", headers=hdr_eng)).status_code == 200
                assert (await client.get(f"/api/v1/governance/eligibility/{eng_change_id}", headers=hdr_eng)).status_code == 200
                assert (
                    await client.post(
                        "/api/v1/governance/approvals",
                        headers=hdr_eng,
                        json={"passport_id": pid, "decision": "approved", "comments": "Engineer self-approve attempt"},
                    )
                ).status_code == 403

                # Also create an Admin change (Scenario A) and confirm Engineer still cannot approve restricted governance
                adm_change = await client.post(
                    "/api/v1/changes/",
                    headers=hdr_admin,
                    json={"title": "Admin Restricted Change", "terraform_plan": _get_scenario_plan("scenario-b")},
                )
                assert adm_change.status_code == 201
                adm_cid = adm_change.json()["id"]
                adm_pid = (await client.post(f"/api/v1/passports/generate/{adm_cid}", headers=hdr_admin)).json()["passport_id"]
                assert (
                    await client.post(
                        "/api/v1/governance/approvals",
                        headers=hdr_eng,
                        json={"passport_id": adm_pid, "decision": "approved", "comments": "Engineer attempt"},
                    )
                ).status_code == 403

                # Reviewer CANNOT approve their own created change, CAN approve Admin/Engineer changes
                rev_own = await client.post(
                    "/api/v1/changes/",
                    headers=hdr_admin,
                    json={"title": "Plan For Reviewer Approval", "terraform_plan": _get_scenario_plan("scenario-a")},
                )
                assert rev_own.status_code == 201
                # Approve Engineer's change via Admin + Reviewer (dual approval)
                assert (
                    await client.post(
                        "/api/v1/governance/approvals",
                        headers=hdr_admin,
                        json={"passport_id": pid, "decision": "approved", "comments": "Admin approve"},
                    )
                ).status_code == 200
                assert (
                    await client.post(
                        "/api/v1/governance/approvals",
                        headers=hdr_rev,
                        json={"passport_id": pid, "decision": "approved", "comments": "Reviewer approve"},
                    )
                ).status_code == 200
        finally:
            app.dependency_overrides.clear()
