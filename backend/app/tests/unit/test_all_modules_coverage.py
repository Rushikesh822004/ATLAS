"""
ATLAS — Comprehensive Pytest Unit & ASGI Integration Coverage Suite.
Covers Core Policy, All 12 Modules, Read-Only AWS Mocks, CI Gate, Pricing & CloudWatch Providers.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.database import Base, get_db
from app.core.policy import get_active_policy
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models import ChangeRequest, User, UserRole
from app.services.aws.client_factory import AWSClientFactory
from app.services.aws.discovery_service import AWSDiscoveryService
from app.services.aws.security_auditor import AWSSecurityAuditor
from app.services.chaos.chaos_engine import (
    ChaosEngineeringEngine,
    ExecutionMode,
    ExperimentExecutionPlan,
)
from app.services.consequence.analyzer import ConsequenceAnalyzer
from app.services.cost.cost_engine import CostIntelligenceEngine
from app.services.cost.pricing_providers import (
    AWSCostExplorerProvider,
    AWSPricingAPIProvider,
    StaticCatalogPricingProvider,
)
from app.services.demo_scenarios import DEMO_SCENARIOS
from app.services.discovery.terraform_parser import TerraformPlanParser
from app.services.governance.governance_engine import ApprovalDecision, GovernanceEngine
from app.services.graph.dependency_graph import DependencyGraphEngine
from app.services.monitoring.cloudwatch_provider import CloudWatchMetricsProvider
from app.services.passport.passport_generator import PassportGenerator, render_passport_pdf
from app.services.recovery.proof_engine import RecoveryProofEngine
from app.services.simulation.simulator import CounterfactualSimulator

os.environ["ATLAS_TESTING"] = "1"
os.environ.setdefault("SECRET_KEY", "test-secret-key-min-32-chars-for-ci")

SAMPLE_FULL_PLAN = {
    "format_version": "1.0",
    "terraform_version": "1.6.0",
    "resource_changes": [
        {
            "address": "aws_vpc.main",
            "type": "aws_vpc",
            "name": "main",
            "change": {
                "actions": ["create"],
                "before": None,
                "after": {"cidr_block": "10.0.0.0/16"},
            },
        },
        {
            "address": "aws_security_group.web",
            "type": "aws_security_group",
            "name": "web",
            "change": {
                "actions": ["create"],
                "before": None,
                "after": {
                    "vpc_id": "vpc-123",
                    "ingress": [
                        {
                            "from_port": 22,
                            "to_port": 22,
                            "protocol": "tcp",
                            "cidr_blocks": ["0.0.0.0/0"],
                        }
                    ],
                },
            },
        },
        {
            "address": "aws_rds_instance.primary",
            "type": "aws_rds_instance",
            "name": "primary",
            "change": {
                "actions": ["delete"],
                "before": {
                    "identifier": "prod-db",
                    "instance_class": "db.m5.large",
                    "multi_az": False,
                    "storage_encrypted": False,
                    "publicly_accessible": True,
                },
                "after": None,
            },
        },
        {
            "address": "aws_instance.app",
            "type": "aws_instance",
            "name": "app",
            "change": {
                "actions": ["update"],
                "before": {"instance_type": "t3.medium"},
                "after": {"instance_type": "c6i.xlarge"},
            },
        },
        {
            "address": "aws_ebs_volume.data",
            "type": "aws_ebs_volume",
            "name": "data",
            "change": {
                "actions": ["create"],
                "before": None,
                "after": {"type": "gp3", "size": 100, "encrypted": False},
            },
        },
        {
            "address": "aws_s3_bucket.assets",
            "type": "aws_s3_bucket",
            "name": "assets",
            "change": {
                "actions": ["create"],
                "before": None,
                "after": {"acl": "public-read", "bucket": "public-assets-bucket"},
            },
        },
        {
            "address": "aws_iam_role_policy.admin_policy",
            "type": "aws_iam_role_policy",
            "name": "admin_policy",
            "change": {
                "actions": ["create"],
                "before": None,
                "after": {
                    "policy": '{"Statement":[{"Effect":"Allow","Action":"*","Resource":"*"}]}'
                },
            },
        },
    ],
}


def test_policy_and_scenarios():
    policy = get_active_policy()
    assert policy.critical_threshold == 60.0
    assert policy.required_approvals(35.0, "high") == 2
    assert policy.required_approvals(10.0, "low") == 1
    assert policy.score_to_level_name(65.0) == "critical"

    assert len(DEMO_SCENARIOS) >= 5
    sc = next(s for s in DEMO_SCENARIOS if s["id"] == "scenario-c")
    assert "terraform_plan" in sc


def test_consequence_cost_simulation_chaos_recovery_passport_governance():
    parser = TerraformPlanParser()
    parsed = parser.parse(SAMPLE_FULL_PLAN)
    graph_engine = DependencyGraphEngine()
    graph_data, blast_radius = graph_engine.build_from_parsed_resources(parsed["resources"])

    analyzer = ConsequenceAnalyzer(db=None)
    all_risk = []
    all_sec = []
    for res in parsed["resources"]:
        out = analyzer._analyze_resource(res, graph_data, blast_radius, set(), {})
        all_risk.extend(out["risk"])
        all_sec.extend(out["security"])
    assert len(all_risk) > 0
    assert len(all_sec) > 0
    result = SimpleNamespace(
        risk_score=65.0,
        risk_level="critical",
        risk_findings=[SimpleNamespace(**{
            "severity": r["severity"],
            "category": r["category"],
            "title": r["title"],
            "description": r["description"],
        }) for r in all_risk],
    )

    cost_engine = CostIntelligenceEngine()
    report = cost_engine.analyze_plan_cost(parsed["resources"], region="us-west-2")
    assert report.pricing_mode == "STATIC CATALOG ESTIMATE"
    assert len(report.items) == len(parsed["resources"])
    assert report.currency == "USD"

    sim = CounterfactualSimulator()
    sim_res = sim.compare_compute_scenario("t3.medium", 2, "c6i.xlarge", 4, multi_az=True)
    assert sim_res.cost_difference_monthly > 0
    assert len(sim_res.modeled_assumptions) > 0

    chaos = ChaosEngineeringEngine()
    with pytest.raises(PermissionError):
        chaos.validate_plan(
            ExperimentExecutionPlan(
                experiment_type="cpu_stress",
                target_resource="prod-db",
                duration_seconds=30,
                execution_mode=ExecutionMode.SIMULATED.value,
            )
        )
    exec_res = chaos.execute_controlled_simulation(
        ExperimentExecutionPlan(
            experiment_type="cpu_stress",
            target_resource="mock-sandbox-pod-1",
            duration_seconds=30,
            execution_mode=ExecutionMode.SIMULATED.value,
        )
    )
    assert exec_res.is_simulated is True

    proof = RecoveryProofEngine()
    eval_res = proof.evaluate_experiment(
        SimpleNamespace(
            execution_mode="SIMULATED",
            is_simulated=True,
            detection_time_seconds=5.0,
            recovery_time_seconds=12.0,
            failed_requests=2,
        ),
        SimpleNamespace(
            target_mttd_seconds=10.0,
            target_mttr_seconds=30.0,
            target_rpo_seconds=60.0,
            target_availability_percent=95.0,
        ),
        telemetry={
            "detection_time_seconds": 5.0,
            "recovery_time_seconds": 12.0,
            "total_requests": 1000,
            "failed_requests": 2,
        },
    )
    assert eval_res.objective_met is True

    gen = PassportGenerator()
    change_obj = SimpleNamespace(
        id=uuid4(),
        title="Unit Test Plan",
        parsed_changes=parsed,
        source_plan_checksum=parsed["redacted_checksum"],
        created_at=None,
        security_findings=[SimpleNamespace(check_id="SEC-001", severity="high", title="Open SG", affected_resources=["aws_security_group.web"], is_resolved=False, remediation="Restrict CIDR")],
        resilience_debt=[],
    )
    assess_obj = SimpleNamespace(
        id=uuid4(),
        risk_score=result.risk_score,
        risk_level=result.risk_level,
        risk_findings=[SimpleNamespace(id=uuid4(), severity=f.severity, category=f.category, title=f.title, description=f.description, confidence=0.9, affected_resources=[], recommended_action="Fix") for f in result.risk_findings],
        dependency_graph=graph_data,
        blast_radius=blast_radius,
    )
    passport_content = gen.build_passport_payload(
        change=change_obj,
        assessment=assess_obj,
        cost_impact={"pricing_mode": "STATIC CATALOG ESTIMATE", "monthly_net_delta": 12.0},
    )
    c_hash = gen.compute_hash(passport_content)
    sig = gen.generate_signature(c_hash)
    assert gen.verify_integrity(passport_content, c_hash, sig)
    pdf_bytes = render_passport_pdf(
        SimpleNamespace(
            passport_number="CCP-1",
            status="issued",
            content=passport_content,
            content_hash=c_hash,
            signature=sig,
        )
    )
    assert pdf_bytes.startswith(b"%PDF-1.4")

    gov = GovernanceEngine()
    elig = gov.check_eligibility(
        change_obj,
        assessment=SimpleNamespace(id=change_obj.id, risk_score=45.0, risk_level="high"),
        passport=SimpleNamespace(id=uuid4(), passport_number="CCP-1", status="issued"),
        approvals=[],
    )
    assert not elig.is_eligible
    assert elig.approvals_required == 2
    assert gov.required_approvals_for(45.0, "high") == 2


def test_aws_mocks_pricing_and_cloudwatch():
    assert StaticCatalogPricingProvider().get_instance_monthly_rate("t3.medium", "us-east-1").pricing_mode == "STATIC CATALOG ESTIMATE"
    assert StaticCatalogPricingProvider().get_instance_monthly_rate("unknown.size", "us-east-1").pricing_mode == "UNKNOWN"

    cw_unavail = CloudWatchMetricsProvider().collect_for_resources(aws_session=None, region="us-east-1", resources=[])
    assert cw_unavail["measurement_type"] == "UNAVAILABLE METRICS"

    class FakeSTS:
        def assume_role(self, **kwargs):
            return {
                "Credentials": {
                    "AccessKeyId": "ASIA123",
                    "SecretAccessKey": "sec",
                    "SessionToken": "tok",
                }
            }

        def get_caller_identity(self):
            return {"Account": "123456789012", "Arn": "arn:aws:sts::123456789012:assumed-role/ReadOnly/atlas"}

    class FakePaginator:
        def __init__(self, page_data):
            self.page_data = page_data

        def paginate(self, **kwargs):
            yield self.page_data

    class FakeClient:
        def __init__(self, svc):
            self.svc = svc

        def describe_availability_zones(self):
            return {"AvailabilityZones": [{"ZoneName": "us-east-1a"}]}

        def describe_vpcs(self):
            return {"Vpcs": [{"VpcId": "vpc-1", "CidrBlock": "10.0.0.0/16", "State": "available"}]}

        def describe_subnets(self):
            return {"Subnets": [{"SubnetId": "subnet-1", "VpcId": "vpc-1", "AvailabilityZone": "us-east-1a"}]}

        def describe_security_groups(self):
            return {
                "SecurityGroups": [
                    {
                        "GroupId": "sg-1",
                        "GroupName": "open-ssh",
                        "VpcId": "vpc-1",
                        "IpPermissions": [{"FromPort": 22, "ToPort": 22, "IpProtocol": "tcp", "IpRanges": [{"CidrIp": "0.0.0.0/0"}]}],
                    }
                ]
            }

        def get_paginator(self, name):
            if name == "describe_vpcs":
                return FakePaginator(self.describe_vpcs())
            if name == "describe_subnets":
                return FakePaginator(self.describe_subnets())
            if name == "describe_security_groups":
                return FakePaginator(self.describe_security_groups())
            if name == "describe_instances":
                return FakePaginator({"Reservations": [{"Instances": [{"InstanceId": "i-1", "InstanceType": "t3.micro", "VpcId": "vpc-1", "SubnetId": "subnet-1", "SecurityGroups": [{"GroupId": "sg-1"}], "State": {"Name": "running"}}]}]})
            if name == "describe_db_instances":
                return FakePaginator({"DBInstances": [{"DBInstanceIdentifier": "db-1", "PubliclyAccessible": True, "StorageEncrypted": False, "MultiAZ": False}]})
            if name == "describe_load_balancers":
                return FakePaginator({"LoadBalancers": [{"LoadBalancerArn": "arn:elb", "LoadBalancerName": "lb-1", "VpcId": "vpc-1"}]})
            return FakePaginator({"Roles": [{"RoleName": "r-1", "Arn": "arn:role"}]})

        def list_buckets(self):
            return {"Buckets": [{"Name": "b-1"}]}

        def get_public_access_block(self, **_kwargs):
            return {"PublicAccessBlockConfiguration": {"BlockPublicAcls": False, "BlockPublicPolicy": True, "IgnorePublicAcls": False, "RestrictPublicBuckets": False}}

        def get_bucket_encryption(self, **_kwargs):
            raise RuntimeError("ServerSideEncryptionConfigurationNotFoundError")

        def get_metric_statistics(self, **kwargs):
            return {"Datapoints": [{"Average": 42.0}]}

        def get_products(self, **kwargs):
            return {"PriceList": ['{"terms":{"OnDemand":{"T":{"priceDimensions":{"D":{"pricePerUnit":{"USD":"0.0416"}}}}}}}']}

        def get_cost_and_usage(self, **kwargs):
            return {"ResultsByTime": [{"Groups": [{"Keys": ["AmazonEC2"], "Metrics": {"UnblendedCost": {"Amount": "123.45", "Unit": "USD"}}}]}]}

    class FakeSession:
        def __init__(self, **_kwargs):
            pass

        def get_credentials(self):
            return True

        def client(self, service_name, **kwargs):
            return FakeSTS() if service_name == "sts" else FakeClient(service_name)

    class FakeBoto3:
        Session = FakeSession

    factory = AWSClientFactory(boto3_module=FakeBoto3())
    val_res = factory.create_and_validate_session(
        connection_mode="sts_assume_role",
        role_arn="arn:aws:iam::123456789012:role/ATLASReadOnly",
        external_id="ext-1",
        region="us-east-1",
    )
    assert val_res.connected is True
    assert val_res.account_id == "123456789012"

    outcome = AWSDiscoveryService(factory).collect_into_memory(
        aws_session=val_res.session,
        account_id="123456789012",
        region="us-east-1",
    )
    assert len(outcome.resources) >= 6
    sec_findings = AWSSecurityAuditor().evaluate_resources(
        resources=outcome.resources,
        account_id="123456789012",
        region="us-east-1",
        tenant_id="test",
        snapshot_id="snap-1",
    )
    assert len(sec_findings) >= 2

    cw_live = CloudWatchMetricsProvider().collect_for_resources(
        aws_session=FakeSession(),
        region="us-east-1",
        resources=outcome.resources,
    )
    assert cw_live["measurement_type"] == "LIVE METRICS"
    assert AWSPricingAPIProvider().get_ec2_monthly_rate("t3.medium", "us-east-1", aws_session=FakeSession()).pricing_mode == "AWS PRICING API ESTIMATE"
    assert AWSCostExplorerProvider().fetch_last_30_days(FakeSession())["available"] is True


@pytest.mark.asyncio
async def test_full_api_workflow_and_rbac():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "pytest_api.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", poolclass=NullPool)
        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async def _override_db():
            async with session_maker() as session:
                yield session

        app.dependency_overrides[get_db] = _override_db

        # Seed users directly in temp DB
        async with session_maker() as s:
            tenant_slug = f"alpha-{uuid4().hex[:6]}"
            u1 = User(
                id=uuid4(),
                email="admin@pytest.local",
                full_name="Admin User",
                hashed_password=hash_password("AdminPass123!"),
                role=UserRole.ADMIN,
                tenant_id=tenant_slug,
                is_active=True,
            )
            u2 = User(
                id=uuid4(),
                email="reviewer@pytest.local",
                full_name="Reviewer User",
                hashed_password=hash_password("ReviewerPass123!"),
                role=UserRole.REVIEWER,
                tenant_id=tenant_slug,
                is_active=True,
            )
            s.add_all([u1, u2])
            await s.commit()
            token_admin = create_access_token(str(u1.id))
            token_rev = create_access_token(str(u2.id))

        headers_admin = {"Authorization": f"Bearer {token_admin}"}
        headers_rev = {"Authorization": f"Bearer {token_rev}"}

        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                h = await client.get("/api/v1/health/live")
                assert h.status_code == 200

                sc_res = await client.get("/api/v1/changes/scenarios", headers=headers_admin)
                assert sc_res.status_code == 200

                cr_res = await client.post(
                    "/api/v1/changes/",
                    headers=headers_admin,
                    json={"title": "Pytest Full Plan", "terraform_plan": SAMPLE_FULL_PLAN, "force_reanalysis": True},
                )
                assert cr_res.status_code == 201
                change_id = cr_res.json()["id"]

                assert (await client.get("/api/v1/changes/", headers=headers_admin)).status_code == 200
                assert (await client.get(f"/api/v1/changes/{change_id}", headers=headers_admin)).status_code == 200
                assert (await client.get(f"/api/v1/graph/topology?change_id={change_id}", headers=headers_admin)).status_code == 200
                assert (await client.get("/api/v1/cost/summary", headers=headers_admin)).status_code == 200
                assert (await client.get(f"/api/v1/cost/changes/{change_id}", headers=headers_admin)).status_code == 200
                assert (await client.get("/api/v1/cost/actual-billing", headers=headers_admin)).status_code == 200
                assert (await client.get("/api/v1/security/findings", headers=headers_admin)).status_code == 200
                assert (await client.get("/api/v1/resilience/debt", headers=headers_admin)).status_code == 200
                assert (await client.get("/api/v1/dashboard/stats", headers=headers_admin)).status_code == 200
                assert (await client.get("/api/v1/governance/policy", headers=headers_admin)).status_code == 200

                p_res = await client.post(f"/api/v1/passports/generate/{change_id}", headers=headers_admin)
                assert p_res.status_code == 200
                pid = p_res.json()["passport_id"]
                assert (await client.get(f"/api/v1/passports/{pid}/pdf", headers=headers_admin)).status_code == 200
                tamper_res = await client.post(
                    f"/api/v1/passports/{pid}/verify-tamper",
                    headers=headers_admin,
                    json={},
                )
                assert tamper_res.status_code == 200
                assert tamper_res.json()["tampered_valid"] is False

                # Governance 2-reviewer sign-off
                assert (
                    await client.post(
                        "/api/v1/governance/approvals",
                        headers=headers_admin,
                        json={"passport_id": pid, "decision": ApprovalDecision.APPROVED.value, "comments": "ok1"},
                    )
                ).status_code == 200
                rev_ap = await client.post(
                    "/api/v1/governance/approvals",
                    headers=headers_rev,
                    json={"passport_id": pid, "decision": ApprovalDecision.APPROVED.value, "comments": "ok2"},
                )
                assert rev_ap.status_code == 200
                assert rev_ap.json()["passport_status"] == "issued"

                # AWS invalid key rejection + STS register + delete
                bad_aws = await client.post(
                    "/api/v1/aws/connections",
                    headers=headers_admin,
                    json={"name": "bad", "region": "us-east-1", "aws_secret_access_key": "NOPE"},
                )
                assert bad_aws.status_code == 422
                good_aws = await client.post(
                    "/api/v1/aws/connections",
                    headers=headers_admin,
                    json={"name": "good", "region": "us-east-1", "connection_mode": "sts_assume_role", "role_arn": "arn:aws:iam::123456789012:role/ATLASReadOnly"},
                )
                assert good_aws.status_code == 201
                conn_id = good_aws.json()["id"]
                assert (await client.delete(f"/api/v1/aws/connections/{conn_id}", headers=headers_admin)).status_code == 200

                # CI/CD evaluate & memory
                assert (
                    await client.post(
                        "/api/v1/ci/evaluate",
                        headers=headers_admin,
                        json={"title": "CI Eval", "terraform_plan": SAMPLE_FULL_PLAN},
                    )
                ).status_code == 200
                assert (await client.get("/api/v1/memory/history", headers=headers_admin)).status_code == 200
                assert (await client.get("/api/v1/memory/audit-events", headers=headers_admin)).status_code == 200
                assert (await client.get("/metrics")).status_code == 200

            async with session_maker() as s:
                await s.execute(delete(ChangeRequest))
                await s.commit()
        finally:
            app.dependency_overrides.clear()
            await engine.dispose()


@pytest.mark.asyncio
async def test_scenarios_a_through_e_functional_consistency():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "pytest_scenarios.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", poolclass=NullPool)
        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        parser = TerraformPlanParser()
        cost_eng = CostIntelligenceEngine()
        gov_eng = GovernanceEngine()
        p_gen = PassportGenerator()

        expected_levels = {
            "scenario-a": ("info", 1),
            "scenario-b": ("critical", 2),
            "scenario-c": ("critical", 2),
            "scenario-d": ("critical", 2),
            "scenario-e": ("high", 2),
        }

        async with session_maker() as db:
            u = User(
                id=uuid4(),
                email="audit@pytest.local",
                full_name="Audit Engineer",
                hashed_password=hash_password("AuditPass123!"),
                role=UserRole.ADMIN,
                tenant_id="audit-tenant",
                is_active=True,
            )
            db.add(u)
            await db.flush()

            for sc in DEMO_SCENARIOS:
                parsed = parser.parse(sc["terraform_plan"])
                ch = ChangeRequest(
                    id=uuid4(),
                    tenant_id="audit-tenant",
                    title=sc["title"],
                    terraform_plan=sc["terraform_plan"],
                    parsed_changes=parsed,
                    redacted_checksum=parsed["redacted_checksum"],
                    raw_content_hmac=f"hmac-{sc['id']}",
                    created_by_id=u.id,
                )
                db.add(ch)
                await db.flush()

                assess = await ConsequenceAnalyzer(db).analyze(ch)
                await db.refresh(ch, ["security_findings", "resilience_debt", "assessment"])
                await db.refresh(assess, ["risk_findings"])

                exp_level, exp_approvals = expected_levels[sc["id"]]
                assert assess.risk_level.value == exp_level, f"{sc['id']} mismatch"

                crep = cost_eng.analyze_plan_cost(parsed["resources"])
                passport = p_gen.issue_passport(
                    change=ch,
                    assessment=assess,
                    generated_by=u,
                    cost_impact={"estimated_monthly_delta_usd": crep.monthly_net_delta, "pricing_mode": crep.pricing_mode, "is_estimate": True},
                )
                elig = gov_eng.check_eligibility(ch, assessment=assess, passport=passport, approvals=[])
                assert elig.approvals_required == exp_approvals
                assert passport.content["dependency_and_blast_radius"]["risk_score"] == assess.risk_score
                assert len(passport.content["risk_findings"]) == len(assess.risk_findings)
                assert len(passport.content["security_findings"]) == len(ch.security_findings)

                if sc["id"] == "scenario-c":
                    sec_risk_titles = [rf.title for rf in assess.risk_findings if rf.category == "security_posture"]
                    assert len(sec_risk_titles) == len(ch.security_findings) == 4
                    sg_finding = next(sf for sf in ch.security_findings if sf.check_id == "SEC-001")
                    assert "22" in str(sg_finding.evidence.get("port"))
                    assert "5432" in str(sg_finding.evidence.get("port"))

                if sc["id"] == "scenario-e":
                    assert crep.monthly_net_delta > 950.0
                    assert len(crep.anomalies) >= 1

        await engine.dispose()
