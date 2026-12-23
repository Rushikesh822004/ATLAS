"""
Phase 3A High-Priority Functional Remediation Regression Tests
Covers Governance conditional deadlock & state gates, Dashboard live AWS security findings,
Consequence Analyzer fixes (None port, S3 correlation, IAM false-positives, tenant region),
Dependency Graph critical paths & fallback cycle parity, RDS Multi-AZ update cost delta,
and AWS-SEC-001 complete port-range checks.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload
from sqlalchemy.pool import NullPool

from app.core.database import get_db
from app.core.security import hash_password
from app.main import app
from app.models import (
    Base,
    ChangeRequest,
    ChangeStatus,
    SecurityFinding,
    Severity,
    TenantPlatformSetting,
    User,
    UserRole,
)
from app.services.aws.security_auditor import AWSSecurityAuditor
from app.services.consequence.analyzer import ConsequenceAnalyzer
from app.services.cost.cost_engine import CostIntelligenceEngine
from app.services.discovery.terraform_parser import TerraformPlanParser
from app.services.governance.governance_engine import GovernanceEngine
from app.services.graph.dependency_graph import DependencyGraphEngine


def _low_risk_plan() -> dict:
    return {
        "format_version": "1.0",
        "terraform_version": "1.6.4",
        "resource_changes": [
            {
                "address": "aws_instance.app",
                "type": "aws_instance",
                "name": "app",
                "change": {
                    "actions": ["update"],
                    "before": {"instance_type": "t3.medium", "monitoring": False},
                    "after": {"instance_type": "t3.medium", "monitoring": True},
                },
            }
        ],
    }


@pytest.mark.asyncio
async def test_governance_conditional_and_dashboard_live_aws_findings():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "pytest_phase3_api.db"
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
                email="adm-a@p3.local",
                full_name="P3 Admin A",
                hashed_password=hash_password("Pass1234!"),
                role=UserRole.ADMIN,
                tenant_id="tenant-p3-a",
                is_active=True,
            )
            rev_a = User(
                id=uuid4(),
                email="rev-a@p3.local",
                full_name="P3 Reviewer A",
                hashed_password=hash_password("Pass1234!"),
                role=UserRole.REVIEWER,
                tenant_id="tenant-p3-a",
                is_active=True,
            )
            eng_a = User(
                id=uuid4(),
                email="eng-a@p3.local",
                full_name="P3 Engineer A",
                hashed_password=hash_password("Pass1234!"),
                role=UserRole.ENGINEER,
                tenant_id="tenant-p3-a",
                is_active=True,
            )
            admin_b = User(
                id=uuid4(),
                email="adm-b@p3.local",
                full_name="P3 Admin B",
                hashed_password=hash_password("Pass1234!"),
                role=UserRole.ADMIN,
                tenant_id="tenant-p3-b",
                is_active=True,
            )
            s.add_all([admin_a, rev_a, eng_a, admin_b])
            await s.flush()

            # Add live AWS security findings (change_request_id=None) for Tenant A, Tenant B, and Orphan
            s.add_all([
                SecurityFinding(
                    id=uuid4(),
                    tenant_id="tenant-p3-a",
                    change_request_id=None,
                    check_id="AWS-SEC-002",
                    title="Tenant A Live IAM Wildcard",
                    description="Live AWS IAM finding",
                    severity=Severity.CRITICAL,
                    affected_resources=["RoleA"],
                    evidence={"detection_source": "aws_live_config", "tenant_id": "tenant-p3-a"},
                    remediation="Scope IAM role",
                ),
                SecurityFinding(
                    id=uuid4(),
                    tenant_id="tenant-p3-b",
                    change_request_id=None,
                    check_id="AWS-SEC-002",
                    title="Tenant B Live IAM Wildcard",
                    description="Live AWS IAM finding",
                    severity=Severity.HIGH,
                    affected_resources=["RoleB"],
                    evidence={"detection_source": "aws_live_config", "tenant_id": "tenant-p3-b"},
                    remediation="Scope IAM role",
                ),
                SecurityFinding(
                    id=uuid4(),
                    change_request_id=None,
                    check_id="AWS-SEC-002",
                    title="Orphan Live IAM Finding",
                    description="Orphan row missing tenant_id",
                    severity=Severity.CRITICAL,
                    affected_resources=["OrphanRole"],
                    evidence={"detection_source": "aws_live_config"},
                    remediation="None",
                ),
            ])
            await s.commit()

        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                async def _hdr(email: str) -> dict[str, str]:
                    res = await client.post("/api/v1/auth/login", json={"email": email, "password": "Pass1234!"})
                    assert res.status_code == 200
                    return {"Authorization": f"Bearer {res.json()['access_token']}"}

                h_adm_a = await _hdr("adm-a@p3.local")
                h_rev_a = await _hdr("rev-a@p3.local")
                h_eng_a = await _hdr("eng-a@p3.local")
                h_adm_b = await _hdr("adm-b@p3.local")

                # 1. Dashboard security_findings count includes live AWS findings (change_request_id=None) & matches API
                dash_a = await client.get("/api/v1/dashboard/stats", headers=h_adm_a)
                sec_a = await client.get("/api/v1/security/findings", headers=h_adm_a)
                assert dash_a.status_code == 200 and sec_a.status_code == 200
                assert dash_a.json()["security_findings"] == len(sec_a.json()) == 1

                dash_b = await client.get("/api/v1/dashboard/stats", headers=h_adm_b)
                sec_b = await client.get("/api/v1/security/findings", headers=h_adm_b)
                assert dash_b.json()["security_findings"] == len(sec_b.json()) == 1

                # 2. Engineer submits low-risk change -> Admin issues Passport -> Reviewer records Conditional -> Approved
                cr1 = await client.post(
                    "/api/v1/changes/",
                    headers=h_eng_a,
                    json={"title": "Safe Tag Update", "terraform_plan": _low_risk_plan(), "force_reanalysis": True},
                )
                assert cr1.status_code == 201
                cid1 = cr1.json()["id"]

                p1 = await client.post(f"/api/v1/passports/generate/{cid1}", headers=h_adm_a)
                assert p1.status_code == 200
                pid1 = p1.json()["passport_id"]

                # Conditional decision leaves Passport ISSUED (does not deadlock reviewer)
                cond = await client.post(
                    "/api/v1/governance/approvals",
                    headers=h_rev_a,
                    json={"passport_id": pid1, "decision": "conditional", "comments": "Pending maintenance window"},
                )
                assert cond.status_code == 200
                assert cond.json()["passport_status"] == "issued"

                # Same reviewer transitions conditional -> approved cleanly
                app_after_cond = await client.post(
                    "/api/v1/governance/approvals",
                    headers=h_rev_a,
                    json={"passport_id": pid1, "decision": "approved", "comments": "Window verified"},
                )
                assert app_after_cond.status_code == 200
                assert app_after_cond.json()["passport_status"] == "approved"

                # Attempting duplicate submission after final approval still fails
                dup_rev = await client.post(
                    "/api/v1/governance/approvals",
                    headers=h_rev_a,
                    json={"passport_id": pid1, "decision": "approved", "comments": "Duplicate"},
                )
                assert dup_rev.status_code == 400

                # 3. Conditional -> Rejected transitions properly on another Passport
                plan2 = _low_risk_plan()
                plan2["resource_changes"][0]["address"] = "aws_instance.app_two"
                cr2 = await client.post(
                    "/api/v1/changes/",
                    headers=h_eng_a,
                    json={"title": "Second Safe Update", "terraform_plan": plan2, "force_reanalysis": True},
                )
                assert cr2.status_code == 201
                p2 = await client.post(f"/api/v1/passports/generate/{cr2.json()['id']}", headers=h_adm_a)
                pid2 = p2.json()["passport_id"]

                assert (
                    await client.post(
                        "/api/v1/governance/approvals",
                        headers=h_rev_a,
                        json={"passport_id": pid2, "decision": "conditional", "comments": "Hold"},
                    )
                ).status_code == 200
                rej = await client.post(
                    "/api/v1/governance/approvals",
                    headers=h_rev_a,
                    json={"passport_id": pid2, "decision": "rejected", "comments": "Rejected on follow-up"},
                )
                assert rej.status_code == 200
                assert rej.json()["passport_status"] == "rejected"

                # 4. Duplicate final approval prevention on ISSUED dual-approval passport
                async with session_maker() as s:
                    unassessed_ch = ChangeRequest(
                        id=uuid4(),
                        tenant_id="tenant-p3-a",
                        created_by_id=eng_a.id,
                        title="Pending Unassessed Plan",
                        terraform_plan=_low_risk_plan(),
                        parsed_changes={},
                        status=ChangeStatus.FAILED,
                        raw_content_hmac=f"failed-{uuid4().hex}",
                        redacted_checksum="none",
                    )
                    s.add(unassessed_ch)
                    await s.commit()
                    reloaded_ch = (
                        await s.execute(
                            select(ChangeRequest)
                            .where(ChangeRequest.id == unassessed_ch.id)
                            .options(selectinload(ChangeRequest.security_findings))
                        )
                    ).scalar_one()
                    elig_failed = GovernanceEngine().check_eligibility(
                        change=reloaded_ch,
                        assessment=None,
                        passport=SimpleNamespace(id=uuid4(), status="issued"),
                        approvals=[SimpleNamespace(decision="approved", reviewer_id=admin_a.id)],
                    )
                    assert elig_failed.is_eligible is False
                    assert elig_failed.decision == "BLOCKED"
                    assert any("Incomplete or failed assessment" in r for r in elig_failed.blocking_reasons)
        finally:
            app.dependency_overrides.clear()
            await engine.dispose()


@pytest.mark.asyncio
async def test_consequence_analyzer_phase3_fixes():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "pytest_phase3_analyzer.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", poolclass=NullPool)
        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        # Plan testing:
        # 1) SG with from_port=0 and to_port=None (previously raised TypeError)
        # 2) Valid least-privilege IAM role (should NOT trigger false-positive SEC-002)
        # 3) New S3 bucket + separate SSE config referencing it via dependencies with unknown bucket name
        # 4) EC2 instance in tenant with default_region='ap-south-1'
        plan = {
            "format_version": "1.0",
            "terraform_version": "1.6.4",
            "resource_changes": [
                {
                    "address": "aws_security_group.null_to_port",
                    "type": "aws_security_group",
                    "name": "null_to_port",
                    "change": {
                        "actions": ["create"],
                        "before": None,
                        "after": {
                            "ingress": [{"from_port": 0, "to_port": None, "protocol": "tcp", "cidr_blocks": ["0.0.0.0/0"]}]
                        },
                    },
                },
                {
                    "address": "aws_iam_role.valid_least_priv",
                    "type": "aws_iam_role",
                    "name": "valid_least_priv",
                    "change": {
                        "actions": ["create"],
                        "before": None,
                        "after": {
                            "name": "valid-app-role",
                            "assume_role_policy": '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"sts:AssumeRole","Resource":"arn:aws:iam::123456789012:role/valid-app-role"}]}',
                        },
                    },
                },
                {
                    "address": "aws_s3_bucket.encrypted_logs",
                    "type": "aws_s3_bucket",
                    "name": "encrypted_logs",
                    "change": {
                        "actions": ["create"],
                        "before": None,
                        "after": {"acl": "private"},
                        "after_unknown": {"bucket": True},
                    },
                },
                {
                    "address": "aws_s3_bucket_server_side_encryption_configuration.logs_sse",
                    "type": "aws_s3_bucket_server_side_encryption_configuration",
                    "name": "logs_sse",
                    "change": {
                        "actions": ["create"],
                        "before": None,
                        "after": {"rule": [{"apply_server_side_encryption_by_default": {"sse_algorithm": "AES256"}}]},
                        "after_unknown": {"bucket": True},
                    },
                },
                {
                    "address": "aws_instance.mumbai_node",
                    "type": "aws_instance",
                    "name": "mumbai_node",
                    "change": {
                        "actions": ["create"],
                        "before": None,
                        "after": {"instance_type": "t3.medium", "monitoring": True},
                    },
                },
            ],
            "configuration": {
                "root_module": {
                    "resources": [
                        {
                            "address": "aws_s3_bucket_server_side_encryption_configuration.logs_sse",
                            "expressions": {"bucket": {"references": ["aws_s3_bucket.encrypted_logs.id"]}},
                        }
                    ]
                }
            },
        }

        async with session_maker() as s:
            s.add(TenantPlatformSetting(tenant_id="mumbai-tenant", default_region="ap-south-1"))
            await s.flush()

            parsed = TerraformPlanParser().parse(plan)
            ch = ChangeRequest(
                id=uuid4(),
                tenant_id="mumbai-tenant",
                title="Phase 3 Analyzer Verification",
                terraform_plan=plan,
                parsed_changes=parsed,
                raw_content_hmac=f"p3-{uuid4().hex}",
                redacted_checksum=parsed["redacted_checksum"],
            )
            s.add(ch)
            await s.flush()

            assess = await ConsequenceAnalyzer(s).analyze(ch)
            await s.refresh(ch, ["security_findings"])
            check_ids = [sf.check_id for sf in ch.security_findings]

            # Port=0, to_port=None handled without TypeError and emits SEC-001
            assert "SEC-001" in check_ids
            # Least-privilege IAM role produces NO false-positive SEC-002
            assert "SEC-002" not in check_ids
            # S3 bucket linked via dependencies to SSE config produces NO false-positive SEC-003
            assert "SEC-003" not in check_ids

            # Cost delta reflects ap-south-1 multiplier (1.07 * 30.37 = 32.50), not hardcoded US-East-1 (30.37)
            mumbai_cost = CostIntelligenceEngine().analyze_plan_cost(parsed["resources"], region="ap-south-1").monthly_net_delta
            us_cost = CostIntelligenceEngine().analyze_plan_cost(parsed["resources"], region="us-east-1").monthly_net_delta
            assert assess.summary["estimated_monthly_delta_usd"] == mumbai_cost
            assert assess.summary["estimated_monthly_delta_usd"] != us_cost

        await engine.dispose()


def test_dependency_graph_dag_cycles_and_critical_paths():
    engine = DependencyGraphEngine()

    # Multi-hop DAG: app -> subnet -> vpc (plus disconnected s3 component -> 2 connected components)
    dag_resources = [
        {"address": "aws_vpc.core", "resource_type": "aws_vpc", "category": "network", "action": "update", "is_destructive": False, "dependencies": []},
        {"address": "aws_subnet.priv", "resource_type": "aws_subnet", "category": "network", "action": "no-op", "is_destructive": False, "dependencies": [{"target": "aws_vpc.core", "attribute": "vpc_id", "source": "config"}]},
        {"address": "aws_instance.app", "resource_type": "aws_instance", "category": "compute", "action": "create", "is_destructive": False, "dependencies": [{"target": "aws_subnet.priv", "attribute": "subnet_id", "source": "config"}]},
        {"address": "aws_s3_bucket.standalone", "resource_type": "aws_s3_bucket", "category": "storage", "action": "create", "is_destructive": False, "dependencies": []},
    ]

    nx_graph, _ = engine.build_from_parsed_resources(dag_resources)
    py_graph, _ = engine._build_pure_python_graph(dag_resources)

    for g in (nx_graph, py_graph):
        assert g["metrics"]["is_dag"] is True
        assert g["connected_components"] == 2
        assert ["aws_instance.app", "aws_subnet.priv", "aws_vpc.core"] in g["critical_paths"]
        # Every consecutive node pair in every critical path must be a genuine directed edge
        edge_set = {(e["source"], e["target"]) for e in g["edges"]}
        for path in g["critical_paths"]:
            for i in range(len(path) - 1):
                assert (path[i], path[i + 1]) in edge_set

    # Non-DAG cyclic resources: both NetworkX and pure Python fallback detect cycle accurately
    cyclic_resources = [
        {"address": "aws_a.one", "resource_type": "aws_vpc", "category": "network", "action": "create", "dependencies": [{"target": "aws_b.two", "attribute": "ref"}]},
        {"address": "aws_b.two", "resource_type": "aws_subnet", "category": "network", "action": "create", "dependencies": [{"target": "aws_a.one", "attribute": "ref"}]},
    ]
    nx_cyc, _ = engine.build_from_parsed_resources(cyclic_resources)
    py_cyc, _ = engine._build_pure_python_graph(cyclic_resources)
    assert nx_cyc["metrics"]["is_dag"] is False
    assert py_cyc["metrics"]["is_dag"] is False
    assert nx_cyc["critical_paths"] == []
    assert py_cyc["critical_paths"] == []


def test_rds_multiaz_cost_scenarios():
    engine = CostIntelligenceEngine()

    def _rds(action: str, before: dict | None, after: dict | None) -> list[dict]:
        return [
            {
                "address": "aws_rds_instance.db",
                "resource_type": "aws_rds_instance",
                "action": action,
                "before_config": before,
                "after_config": after,
            }
        ]

    # Create Single-AZ vs Multi-AZ
    single_create = engine.analyze_plan_cost(_rds("create", None, {"instance_class": "db.m5.large", "multi_az": False}))
    multi_create = engine.analyze_plan_cost(_rds("create", None, {"instance_class": "db.m5.large", "multi_az": True}))
    assert single_create.monthly_net_delta == 128.48
    assert multi_create.monthly_net_delta == 256.96

    # Explicit False -> True update doubles cost
    enable_explicit = engine.analyze_plan_cost(
        _rds("update", {"instance_class": "db.m5.large", "multi_az": False}, {"instance_class": "db.m5.large", "multi_az": True})
    )
    assert enable_explicit.monthly_net_delta == 128.48
    assert enable_explicit.items[0].price_status == "ESTIMATED"

    # Explicit True -> False update halves cost
    disable_explicit = engine.analyze_plan_cost(
        _rds("update", {"instance_class": "db.m5.large", "multi_az": True}, {"instance_class": "db.m5.large", "multi_az": False})
    )
    assert disable_explicit.monthly_net_delta == -128.48

    # Update enabling Multi-AZ when before omitted multi_az must NOT report $0.00 and must label uncertainty
    omitted_before = engine.analyze_plan_cost(
        _rds("update", {"instance_class": "db.m5.large"}, {"instance_class": "db.m5.large", "multi_az": True})
    )
    assert omitted_before.monthly_net_delta == 128.48
    assert omitted_before.pricing_mode == "STATIC CATALOG ESTIMATE"
    assert omitted_before.items[0].price_status == "ESTIMATED_UNCERTAIN"
    assert "uncertain" in omitted_before.items[0].notes.lower()
    assert any("Uncertain Cost Baseline" in a for a in omitted_before.anomalies)


def test_aws_security_auditor_port_zero_and_ranges():
    auditor = AWSSecurityAuditor()
    findings = auditor.evaluate_resources(
        account_id="123456789012",
        region="ap-south-1",
        tenant_id="test",
        snapshot_id="snap-1",
        resources=[
            {
                "resource_type": "aws_security_group",
                "resource_id": "sg-range-pg",
                "resource_name": "pg-range-sg",
                "configuration": {
                    "ingress": [{"from_port": 5000, "to_port": 6000, "protocol": "tcp", "cidr_blocks": ["0.0.0.0/0"]}]
                },
            },
            {
                "resource_type": "aws_security_group",
                "resource_id": "sg-port-zero",
                "resource_name": "zero-port-sg",
                "configuration": {
                    "ingress": [{"from_port": 0, "to_port": 0, "protocol": "tcp", "cidr_blocks": ["0.0.0.0/0"]}]
                },
            },
        ],
    )
    by_id = {f["affected_resources"][0]: f for f in findings}
    assert by_id["sg-range-pg"]["check_id"] == "AWS-SEC-001"
    assert by_id["sg-range-pg"]["severity"] == "critical"
    assert by_id["sg-port-zero"]["check_id"] == "AWS-SEC-001"
    assert by_id["sg-port-zero"]["evidence"]["rule"]["from_port"] == 0
    assert by_id["sg-port-zero"]["severity"] == "high"
