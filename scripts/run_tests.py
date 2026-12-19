"""
ATLAS — Comprehensive Unit Test Suite
Standard library test runner validating core engines:
- Module 1: Terraform Plan Parser
- Module 2: Dependency Graph Engine
- Module 4: Counterfactual Simulator
- Module 5: Chaos Engineering Laboratory & Safety Guardrails
- Module 6: Recovery Proof Engine
- Module 8: Cloud Cost Intelligence Engine
- Module 11: Cloud Consequence Passport (Cryptographic Signing & Integrity)
- Module 12: Deployment Governance & Policy Enforcement
"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

# Add backend directory to PYTHONPATH
backend_dir = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

from app.services.discovery.terraform_parser import TerraformPlanParser
from app.services.graph.dependency_graph import DependencyGraphEngine
from app.services.simulation.simulator import CounterfactualSimulator
from app.services.passport.passport_generator import PassportGenerator
from app.services.recovery.proof_engine import RecoveryProofEngine
from app.services.cost.cost_engine import CostIntelligenceEngine
from app.services.chaos.chaos_engine import ChaosEngineeringEngine, ExperimentExecutionPlan, ExperimentStatus, ExperimentResult
from app.services.governance.governance_engine import GovernanceEngine


SAMPLE_PLAN = {
    "format_version": "1.0",
    "terraform_version": "1.6.0",
    "resource_changes": [
        {
            "address": "aws_instance.web",
            "type": "aws_instance",
            "name": "web",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["create"],
                "before": None,
                "after": {
                    "ami": "ami-12345678",
                    "instance_type": "t3.medium",
                },
            },
        },
        {
            "address": "aws_rds_instance.db",
            "type": "aws_rds_instance",
            "name": "db",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["delete"],
                "before": {
                    "identifier": "main-db",
                    "instance_class": "db.m5.large",
                },
                "after": None,
            },
        },
    ],
}


class MockEntity:
    """Lightweight test entity mock to decouple unit tests from ORM dependencies."""
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


class TestModule1TerraformParser(unittest.TestCase):
    def setUp(self):
        self.parser = TerraformPlanParser()

    def test_parse_structure(self):
        result = self.parser.parse(SAMPLE_PLAN)
        self.assertIsInstance(result, dict)
        self.assertEqual(result["terraform_version"], "1.6.0")
        self.assertEqual(len(result["resources"]), 2)

    def test_actions_and_destructive_flags(self):
        result = self.parser.parse(SAMPLE_PLAN)
        rds = next(r for r in result["resources"] if r["address"] == "aws_rds_instance.db")
        self.assertEqual(rds["action"], "delete")
        self.assertTrue(rds["is_destructive"])
        self.assertEqual(rds["category"], "database")

        ec2 = next(r for r in result["resources"] if r["address"] == "aws_instance.web")
        self.assertEqual(ec2["action"], "create")
        self.assertFalse(ec2["is_destructive"])
        self.assertEqual(ec2["category"], "compute")

    def test_checksum_generated(self):
        result = self.parser.parse(SAMPLE_PLAN)
        self.assertTrue("checksum" in result)
        self.assertEqual(len(result["checksum"]), 64)


class TestModule2DependencyGraph(unittest.TestCase):
    def setUp(self):
        self.engine = DependencyGraphEngine()

    def test_graph_nodes_and_blast_radius(self):
        resources = [
            {"address": "aws_vpc.vpc1", "resource_type": "aws_vpc", "category": "network", "action": "no-op"},
            {"address": "aws_subnet.sub1", "resource_type": "aws_subnet", "category": "network", "action": "no-op"},
            {"address": "aws_instance.srv1", "resource_type": "aws_instance", "category": "compute", "action": "delete"},
        ]
        graph_data, blast_radius = self.engine.build_from_parsed_resources(resources)
        self.assertIn("nodes", graph_data)
        self.assertEqual(len(graph_data["nodes"]), 3)
        self.assertIn("aws_instance.srv1", blast_radius)


class TestModule4CounterfactualSimulator(unittest.TestCase):
    def setUp(self):
        self.simulator = CounterfactualSimulator()

    def test_compute_scenario_comparison(self):
        res = self.simulator.compare_compute_scenario(
            baseline_instance_type="t3.medium",
            baseline_count=2,
            alternative_instance_type="c6i.xlarge",
            alternative_count=4,
            multi_az=True,
        )
        self.assertGreater(res.cost_difference_monthly, 0)
        self.assertGreater(res.availability_improvement_score, 0)
        self.assertTrue(any("US-East-1" in a for a in res.modeled_assumptions))

    def test_compare_request_payload_validation(self):
        """Test valid payload execution and invalid payload boundary rejections."""
        from pydantic import ValidationError
        from app.api.routes.simulations import ScenarioCompareRequest

        # Valid payload
        valid_req = ScenarioCompareRequest(
            name="Scale Cluster",
            baseline_instance_type="t3.medium",
            baseline_count=2,
            alternative_instance_type="c6i.xlarge",
            alternative_count=4,
            multi_az=True,
            persist=True,
        )
        self.assertEqual(valid_req.baseline_count, 2)
        self.assertEqual(valid_req.alternative_count, 4)

        # Invalid: baseline_count < 1
        with self.assertRaises(ValidationError):
            ScenarioCompareRequest(baseline_count=0)

        # Invalid: baseline_count > 100
        with self.assertRaises(ValidationError):
            ScenarioCompareRequest(baseline_count=101)

        # Invalid: alternative_count < 1
        with self.assertRaises(ValidationError):
            ScenarioCompareRequest(alternative_count=-1)

        # Invalid: alternative_count > 100
        with self.assertRaises(ValidationError):
            ScenarioCompareRequest(alternative_count=105)

    def test_simulation_compare_and_persistence_across_refresh(self):
        """Test executing simulation, persisting record to isolated SQLite db, and verifying in fresh session."""
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from app.core.database import Base
        from app.models import SimulationScenario, User, UserRole

        test_db = backend_dir.parent / "data" / "test_module4_isolated.db"
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{test_db}{ext}")
            if p.exists():
                p.unlink(missing_ok=True)

        sync_engine = create_engine(f"sqlite:///{test_db.as_posix()}")
        try:
            Base.metadata.create_all(sync_engine)
            user_id = uuid4()
            scen_id = uuid4()

            # 1. Create User
            with Session(sync_engine) as session:
                user = User(
                    id=user_id,
                    tenant_id="tenant-alpha",
                    email="engineer@alpha.test",
                    hashed_password="fake-pw-hash",
                    full_name="Alpha Engineer",
                    role=UserRole.ENGINEER,
                    is_active=True,
                )
                session.add(user)
                session.commit()

            # 2. Simulate and persist scenario
            result = self.simulator.compare_compute_scenario(
                baseline_instance_type="t3.medium",
                baseline_count=2,
                alternative_instance_type="c6i.xlarge",
                alternative_count=4,
                multi_az=True,
            )
            comparison_dict = {
                "baseline": result.baseline_summary,
                "alternative": result.alternative_summary,
                "cost_difference_monthly": result.cost_difference_monthly,
                "cost_percent_change": result.cost_percent_change,
                "availability_improvement_score": result.availability_improvement_score,
                "recommendation": result.recommendation,
                "modeled_assumptions": result.modeled_assumptions,
            }

            with Session(sync_engine) as session:
                scen = SimulationScenario(
                    id=scen_id,
                    created_by_id=user_id,
                    name="Multi-AZ Ingress Cluster Upgrade",
                    description="2x t3.medium to 4x c6i.xlarge Multi-AZ",
                    baseline_config={"instance_type": "t3.medium", "count": 2},
                    alternative_config={"instance_type": "c6i.xlarge", "count": 4, "multi_az": True},
                    comparison_result=comparison_dict,
                    status="completed",
                )
                session.add(scen)
                session.commit()

            # 3. Simulate browser refresh / fresh DB session
            with Session(sync_engine) as session:
                saved = session.get(SimulationScenario, scen_id)
                self.assertIsNotNone(saved)
                self.assertEqual(saved.name, "Multi-AZ Ingress Cluster Upgrade")
                self.assertEqual(saved.status, "completed")
                self.assertEqual(saved.baseline_config["instance_type"], "t3.medium")
                self.assertEqual(saved.alternative_config["instance_type"], "c6i.xlarge")
                self.assertTrue(saved.alternative_config["multi_az"])
                self.assertGreater(saved.comparison_result["cost_difference_monthly"], 0)
                self.assertEqual(saved.comparison_result["availability_improvement_score"], 75.0)
        finally:
            sync_engine.dispose()
            for ext in ["", "-wal", "-shm"]:
                p = Path(f"{test_db}{ext}")
                if p.exists():
                    p.unlink(missing_ok=True)

    def test_simulation_history_and_tenancy_isolation(self):
        """Test tenant scoping: verifying that simulation history for Tenant Alpha excludes Tenant Beta scenarios."""
        from sqlalchemy import create_engine, select
        from sqlalchemy.orm import Session
        from app.core.database import Base
        from app.models import SimulationScenario, User, UserRole

        test_db = backend_dir.parent / "data" / "test_module4_tenant_isolated.db"
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{test_db}{ext}")
            if p.exists():
                p.unlink(missing_ok=True)

        sync_engine = create_engine(f"sqlite:///{test_db.as_posix()}")
        try:
            Base.metadata.create_all(sync_engine)
            user_a_id = uuid4()
            user_b_id = uuid4()
            scen_a_id = uuid4()
            scen_b_id = uuid4()

            with Session(sync_engine) as session:
                user_a = User(
                    id=user_a_id,
                    tenant_id="tenant-alpha",
                    email="alpha@test.org",
                    hashed_password="pw",
                    full_name="User Alpha",
                    role=UserRole.ENGINEER,
                    is_active=True,
                )
                user_b = User(
                    id=user_b_id,
                    tenant_id="tenant-beta",
                    email="beta@test.org",
                    hashed_password="pw",
                    full_name="User Beta",
                    role=UserRole.ENGINEER,
                    is_active=True,
                )
                scen_a = SimulationScenario(
                    id=scen_a_id,
                    created_by_id=user_a_id,
                    name="Tenant Alpha Scenario",
                    baseline_config={"instance_type": "t3.small", "count": 1},
                    alternative_config={"instance_type": "t3.medium", "count": 2},
                    comparison_result={"cost_difference_monthly": 15.0},
                    status="completed",
                )
                scen_b = SimulationScenario(
                    id=scen_b_id,
                    created_by_id=user_b_id,
                    name="Tenant Beta Scenario",
                    baseline_config={"instance_type": "c6i.large", "count": 2},
                    alternative_config={"instance_type": "c6i.xlarge", "count": 4},
                    comparison_result={"cost_difference_monthly": 120.0},
                    status="completed",
                )
                session.add_all([user_a, user_b, scen_a, scen_b])
                session.commit()

            # Query as Tenant Alpha
            with Session(sync_engine) as session:
                query_alpha = (
                    select(SimulationScenario)
                    .outerjoin(User, SimulationScenario.created_by_id == User.id)
                    .where((User.tenant_id == "tenant-alpha") | (SimulationScenario.created_by_id.is_(None)))
                    .order_by(SimulationScenario.created_at.desc())
                )
                results_alpha = session.execute(query_alpha).scalars().all()
                self.assertEqual(len(results_alpha), 1)
                self.assertEqual(results_alpha[0].id, scen_a_id)
                self.assertEqual(results_alpha[0].name, "Tenant Alpha Scenario")

            # Query as Tenant Beta
            with Session(sync_engine) as session:
                query_beta = (
                    select(SimulationScenario)
                    .outerjoin(User, SimulationScenario.created_by_id == User.id)
                    .where((User.tenant_id == "tenant-beta") | (SimulationScenario.created_by_id.is_(None)))
                    .order_by(SimulationScenario.created_at.desc())
                )
                results_beta = session.execute(query_beta).scalars().all()
                self.assertEqual(len(results_beta), 1)
                self.assertEqual(results_beta[0].id, scen_b_id)
                self.assertEqual(results_beta[0].name, "Tenant Beta Scenario")
        finally:
            sync_engine.dispose()
            for ext in ["", "-wal", "-shm"]:
                p = Path(f"{test_db}{ext}")
                if p.exists():
                    p.unlink(missing_ok=True)


class TestModule5ChaosEngineering(unittest.TestCase):
    def setUp(self):
        self.engine = ChaosEngineeringEngine()

    def test_safe_execution(self):
        plan = ExperimentExecutionPlan(
            experiment_type="container_termination",
            target_resource="staging-api-worker",
            duration_seconds=30,
        )
        result = self.engine.execute_controlled_simulation(plan)
        self.assertEqual(result.status, ExperimentStatus.COMPLETED)
        self.assertEqual(result.result, ExperimentResult.PASSED)
        self.assertGreater(result.detection_time_seconds, 0)
        self.assertGreater(result.recovery_time_seconds, 0)

    def test_prohibited_prod_target_blocked(self):
        plan = ExperimentExecutionPlan(
            experiment_type="cpu_stress",
            target_resource="production-db-node",
            duration_seconds=30,
        )
        with self.assertRaises(PermissionError):
            self.engine.validate_plan(plan)


class TestModule6RecoveryProof(unittest.TestCase):
    def setUp(self):
        self.engine = RecoveryProofEngine()

    def test_recovery_evaluation_satisfies_slo(self):
        exp = MockEntity(
            id=uuid4(),
            name="test-exp",
            result=ExperimentResult.PASSED,
            detection_time_seconds=3.0,
            recovery_time_seconds=8.0,
            failed_requests=2,
        )
        obj = MockEntity(
            max_mttd_seconds=10.0,
            max_mttr_seconds=30.0,
            min_availability_percent=99.0,
        )
        res = self.engine.evaluate_experiment(
            experiment=exp,
            objective=obj,
            telemetry={"total_requests": 1000, "failed_requests": 2, "detection_time_seconds": 3.0, "recovery_time_seconds": 8.0},
        )
        self.assertTrue(res.objective_met)
        self.assertEqual(len(res.breaches), 0)

    def test_recovery_evaluation_detects_breach(self):
        exp = MockEntity(
            id=uuid4(),
            name="test-breach-exp",
            result=ExperimentResult.FAILED,
            detection_time_seconds=45.0,
            recovery_time_seconds=120.0,
            failed_requests=200,
        )
        obj = MockEntity(
            max_mttd_seconds=10.0,
            max_mttr_seconds=30.0,
            min_availability_percent=99.0,
        )
        res = self.engine.evaluate_experiment(
            experiment=exp,
            objective=obj,
            telemetry={"total_requests": 500, "failed_requests": 200, "detection_time_seconds": 45.0, "recovery_time_seconds": 120.0},
        )
        self.assertFalse(res.objective_met)
        self.assertGreater(len(res.breaches), 0)


class TestModule8CostIntelligence(unittest.TestCase):
    def setUp(self):
        self.engine = CostIntelligenceEngine()

    def test_cost_analysis(self):
        resources = [
            {
                "address": "aws_instance.worker",
                "resource_type": "aws_instance",
                "action": "create",
                "changes": {"instance_type": {"after": "t3.large"}},
            },
            {
                "address": "aws_rds_instance.primary",
                "resource_type": "aws_rds_instance",
                "action": "delete",
                "changes": {"instance_class": {"before": "db.m5.large"}},
            },
        ]
        report = self.engine.analyze_plan_cost(resources)
        self.assertEqual(len(report.items), 2)
        self.assertNotEqual(report.monthly_net_delta, 0.0)

    def test_ec2_create_and_delete_calculations(self):
        """Test EC2 compute cost calculation for create and delete lifecycle actions."""
        resources = [
            {
                "address": "aws_instance.web",
                "resource_type": "aws_instance",
                "action": "create",
                "changes": {"instance_type": {"after": "c6i.xlarge"}},
            },
            {
                "address": "aws_instance.legacy",
                "resource_type": "aws_instance",
                "action": "delete",
                "changes": {"instance_type": {"before": "t3.small"}},
            },
        ]
        report = self.engine.analyze_plan_cost(resources)
        web_item = next(i for i in report.items if i.address == "aws_instance.web")
        legacy_item = next(i for i in report.items if i.address == "aws_instance.legacy")

        self.assertEqual(web_item.monthly_cost_before, 0.0)
        self.assertEqual(web_item.monthly_cost_after, 124.10)
        self.assertEqual(web_item.monthly_delta, 124.10)

        self.assertEqual(legacy_item.monthly_cost_before, 15.18)
        self.assertEqual(legacy_item.monthly_cost_after, 0.0)
        self.assertEqual(legacy_item.monthly_delta, -15.18)

        self.assertEqual(report.total_monthly_before, 15.18)
        self.assertEqual(report.total_monthly_after, 124.10)
        self.assertEqual(report.monthly_net_delta, 108.92)

    def test_ec2_instance_resize_delta(self):
        """Test EC2 instance resize: verifies cost_before uses BEFORE type and cost_after uses AFTER type."""
        resources = [
            {
                "address": "aws_instance.app_server",
                "resource_type": "aws_instance",
                "action": "update",
                "changes": {
                    "instance_type": {
                        "before": "t3.medium",
                        "after": "c6i.xlarge",
                    }
                },
            }
        ]
        report = self.engine.analyze_plan_cost(resources)
        self.assertEqual(len(report.items), 1)
        item = report.items[0]

        # t3.medium = $30.37, c6i.xlarge = $124.10
        self.assertEqual(item.monthly_cost_before, 30.37)
        self.assertEqual(item.monthly_cost_after, 124.10)
        self.assertEqual(item.monthly_delta, 93.73)
        self.assertEqual(report.total_monthly_before, 30.37)
        self.assertEqual(report.total_monthly_after, 124.10)
        self.assertEqual(report.monthly_net_delta, 93.73)
        self.assertEqual(report.percentage_change, 308.63)
        self.assertIn("Resize: t3.medium ($30.37/mo) -> c6i.xlarge ($124.10/mo)", item.notes)

    def test_ebs_volume_creation_resizing_and_deletion(self):
        """Test EBS storage cost calculation for volume create, resize, and delete lifecycle actions."""
        resources = [
            {
                "address": "aws_ebs_volume.data_disk",
                "resource_type": "aws_ebs_volume",
                "action": "create",
                "changes": {
                    "type": {"after": "gp3"},
                    "size": {"after": 100},
                },
            },
            {
                "address": "aws_ebs_volume.logs_disk",
                "resource_type": "aws_ebs_volume",
                "action": "update",
                "changes": {
                    "type": {"after": "gp3"},
                    "size": {"before": 50, "after": 200},
                },
            },
            {
                "address": "aws_ebs_volume.old_backup",
                "resource_type": "aws_ebs_volume",
                "action": "delete",
                "changes": {
                    "type": {"before": "gp3"},
                    "size": {"before": 500},
                },
            },
            {
                "address": "aws_ebs_volume.unsupported_tier",
                "resource_type": "aws_ebs_volume",
                "action": "create",
                "changes": {
                    "type": {"after": "sc1_unsupported"},
                    "size": {"after": 1000},
                },
            },
            {
                "address": "aws_ebs_volume.missing_size",
                "resource_type": "aws_ebs_volume",
                "action": "create",
                "changes": {
                    "type": {"after": "gp3"},
                },
            },
        ]
        report = self.engine.analyze_plan_cost(resources)

        # 1. Create: 100 GB gp3 @ $0.08/GB = $8.00/mo
        data_disk = next(i for i in report.items if i.address == "aws_ebs_volume.data_disk")
        self.assertEqual(data_disk.monthly_cost_before, 0.0)
        self.assertEqual(data_disk.monthly_cost_after, 8.0)
        self.assertEqual(data_disk.monthly_delta, 8.0)

        # 2. Resize: 50 GB ($4.00) -> 200 GB ($16.00), delta = +$12.00
        logs_disk = next(i for i in report.items if i.address == "aws_ebs_volume.logs_disk")
        self.assertEqual(logs_disk.monthly_cost_before, 4.0)
        self.assertEqual(logs_disk.monthly_cost_after, 16.0)
        self.assertEqual(logs_disk.monthly_delta, 12.0)
        self.assertIn("EBS Resize: 50 GB ($4.00/mo) -> 200 GB ($16.00/mo)", logs_disk.notes)

        # 3. Delete: 500 GB ($40.00) -> $0.00, delta = -$40.00
        old_backup = next(i for i in report.items if i.address == "aws_ebs_volume.old_backup")
        self.assertEqual(old_backup.monthly_cost_before, 40.0)
        self.assertEqual(old_backup.monthly_cost_after, 0.0)
        self.assertEqual(old_backup.monthly_delta, -40.0)

        # 4. Disclosed limitation for unsupported volume type: excluded from total
        unsupported = next(i for i in report.items if i.address == "aws_ebs_volume.unsupported_tier")
        self.assertEqual(unsupported.monthly_cost_after, 0.0)
        self.assertIn("unsupported", unsupported.notes)

        # 5. Disclosed limitation for missing volume size: excluded from total
        missing_size = next(i for i in report.items if i.address == "aws_ebs_volume.missing_size")
        self.assertEqual(missing_size.monthly_cost_after, 0.0)
        self.assertIn("missing", missing_size.notes)

    def test_rds_multi_az_calculation(self):
        """Test RDS database cost calculation including Multi-AZ doubling."""
        # Single AZ create: db.m5.large = $128.48
        single_az_rep = self.engine.analyze_plan_cost([
            {
                "address": "aws_rds_instance.primary",
                "resource_type": "aws_rds_instance",
                "action": "create",
                "changes": {
                    "instance_class": {"after": "db.m5.large"},
                    "multi_az": {"after": False},
                },
            }
        ])
        self.assertEqual(single_az_rep.total_monthly_after, 128.48)

        # Multi-AZ create: db.m5.large = $128.48 * 2.0 = $256.96
        multi_az_rep = self.engine.analyze_plan_cost([
            {
                "address": "aws_rds_instance.primary",
                "resource_type": "aws_rds_instance",
                "action": "create",
                "changes": {
                    "instance_class": {"after": "db.m5.large"},
                    "multi_az": {"after": True},
                },
            }
        ])
        self.assertEqual(multi_az_rep.total_monthly_after, 256.96)

        # Multi-AZ update: upgrade from single-AZ to Multi-AZ
        upgrade_rep = self.engine.analyze_plan_cost([
            {
                "address": "aws_rds_instance.primary",
                "resource_type": "aws_rds_instance",
                "action": "update",
                "changes": {
                    "instance_class": {"before": "db.m5.large", "after": "db.m5.large"},
                    "multi_az": {"before": False, "after": True},
                },
            }
        ])
        self.assertEqual(upgrade_rep.total_monthly_before, 128.48)
        self.assertEqual(upgrade_rep.total_monthly_after, 256.96)
        self.assertEqual(upgrade_rep.monthly_net_delta, 128.48)

    def test_cost_anomaly_alerts(self):
        """Test cost spike and complete deletion anomaly detection rules."""
        # Cost Spike (> $500 delta)
        spike_rep = self.engine.analyze_plan_cost([
            {
                "address": "aws_instance.cluster_node_1",
                "resource_type": "aws_instance",
                "action": "create",
                "changes": {"instance_type": {"after": "r6i.xlarge"}}, # 183.96
            },
            {
                "address": "aws_instance.cluster_node_2",
                "resource_type": "aws_instance",
                "action": "create",
                "changes": {"instance_type": {"after": "r6i.xlarge"}}, # 183.96
            },
            {
                "address": "aws_rds_instance.primary",
                "resource_type": "aws_rds_instance",
                "action": "create",
                "changes": {
                    "instance_class": {"after": "db.m5.xlarge"}, # 256.96 * 2 = 513.92
                    "multi_az": {"after": True},
                },
            },
        ])
        self.assertGreater(spike_rep.monthly_net_delta, 500.0)
        self.assertTrue(any("Cost Spike Alert" in a for a in spike_rep.anomalies))

        # Complete Deletion Alert (before > 100, after == 0)
        deletion_rep = self.engine.analyze_plan_cost([
            {
                "address": "aws_instance.prod_large",
                "resource_type": "aws_instance",
                "action": "delete",
                "changes": {"instance_type": {"before": "c6i.xlarge"}}, # 124.10
            }
        ])
        self.assertEqual(deletion_rep.total_monthly_after, 0.0)
        self.assertGreater(deletion_rep.total_monthly_before, 100.0)
        self.assertTrue(any("Complete Deletion Alert" in a for a in deletion_rep.anomalies))

    def test_tenant_isolation_cost_summary_and_changes(self):
        """Test tenant scoping: verifying that cost summary and change cost queries strictly isolate tenant data."""
        from sqlalchemy import create_engine, select
        from sqlalchemy.orm import Session
        from app.core.database import Base
        from app.models import ChangeRequest, ChangeStatus, User, UserRole

        test_db = backend_dir.parent / "data" / "test_module8_isolated.db"
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{test_db}{ext}")
            if p.exists():
                p.unlink(missing_ok=True)

        sync_engine = create_engine(f"sqlite:///{test_db.as_posix()}")
        try:
            Base.metadata.create_all(sync_engine)
            user_a_id = uuid4()
            user_b_id = uuid4()
            cr_a_id = uuid4()
            cr_b_id = uuid4()

            with Session(sync_engine) as session:
                user_a = User(
                    id=user_a_id,
                    tenant_id="tenant-alpha",
                    email="alpha@test.org",
                    hashed_password="pw",
                    full_name="User Alpha",
                    role=UserRole.ENGINEER,
                    is_active=True,
                )
                user_b = User(
                    id=user_b_id,
                    tenant_id="tenant-beta",
                    email="beta@test.org",
                    hashed_password="pw",
                    full_name="User Beta",
                    role=UserRole.ENGINEER,
                    is_active=True,
                )
                cr_a = ChangeRequest(
                    id=cr_a_id,
                    tenant_id="tenant-alpha",
                    created_by_id=user_a_id,
                    title="Tenant Alpha Change",
                    terraform_plan={},
                    parsed_changes={
                        "resources": [
                            {
                                "address": "aws_instance.worker",
                                "resource_type": "aws_instance",
                                "action": "create",
                                "changes": {"instance_type": {"after": "t3.small"}},
                            }
                        ]
                    },
                    status=ChangeStatus.ANALYZED,
                    is_active_revision=True,
                )
                cr_b = ChangeRequest(
                    id=cr_b_id,
                    tenant_id="tenant-beta",
                    created_by_id=user_b_id,
                    title="Tenant Beta Change",
                    terraform_plan={},
                    parsed_changes={
                        "resources": [
                            {
                                "address": "aws_instance.worker",
                                "resource_type": "aws_instance",
                                "action": "create",
                                "changes": {"instance_type": {"after": "c6i.xlarge"}},
                            }
                        ]
                    },
                    status=ChangeStatus.ANALYZED,
                    is_active_revision=True,
                )
                session.add_all([user_a, user_b, cr_a, cr_b])
                session.commit()

            # 1. Same-tenant query on summary: Tenant Alpha only gets Tenant Alpha's latest change
            with Session(sync_engine) as session:
                q_alpha = (
                    select(ChangeRequest)
                    .where(ChangeRequest.tenant_id == "tenant-alpha", ChangeRequest.is_active_revision == True)
                    .order_by(ChangeRequest.created_at.desc())
                    .limit(1)
                )
                res_alpha = session.execute(q_alpha).scalar_one_or_none()
                self.assertIsNotNone(res_alpha)
                self.assertEqual(res_alpha.id, cr_a_id)

                rep_alpha = self.engine.analyze_plan_cost(res_alpha.parsed_changes["resources"])
                self.assertEqual(rep_alpha.total_monthly_after, 15.18) # t3.small

            # 2. Same-tenant query on specific change: Tenant Alpha can access cr_a
            with Session(sync_engine) as session:
                q_same = select(ChangeRequest).where(
                    ChangeRequest.id == cr_a_id,
                    ChangeRequest.tenant_id == "tenant-alpha",
                )
                res_same = session.execute(q_same).scalar_one_or_none()
                self.assertIsNotNone(res_same)
                self.assertEqual(res_same.id, cr_a_id)

            # 3. Cross-tenant query on specific change: Tenant Beta cannot access cr_a (strictly returns None -> 404)
            with Session(sync_engine) as session:
                q_cross = select(ChangeRequest).where(
                    ChangeRequest.id == cr_a_id,
                    ChangeRequest.tenant_id == "tenant-beta",
                )
                res_cross = session.execute(q_cross).scalar_one_or_none()
                self.assertIsNone(res_cross, "Security breach: Tenant Beta accessed Tenant Alpha's change request cost data!")

        finally:
            sync_engine.dispose()
            for ext in ["", "-wal", "-shm"]:
                p = Path(f"{test_db}{ext}")
                if p.exists():
                    p.unlink(missing_ok=True)


class TestModule11PassportGenerator(unittest.TestCase):
    def setUp(self):
        self.gen = PassportGenerator(signing_key="test-key-123456789012345678901234")

    def test_hash_and_signature_integrity(self):
        payload = {"sample": "evidence", "risk_score": 42.5}
        c_hash = self.gen.compute_hash(payload)
        sig = self.gen.generate_signature(c_hash)

        # Integrity passes on untampered payload
        self.assertTrue(self.gen.verify_integrity(payload, c_hash, sig))

        # Integrity fails if payload is tampered
        tampered = {"sample": "evidence", "risk_score": 0.0}
        self.assertFalse(self.gen.verify_integrity(tampered, c_hash, sig))

    def test_valid_signature_verification(self):
        """Test cryptographic HMAC-SHA256 signature verification for valid passport payload."""
        payload = {
            "passport_version": "1.0",
            "system": "ATLAS Cloud Consequence Intelligence",
            "change": {"change_id": "test-uuid-001", "title": "Upgrade DB Engine", "status": "approved"},
            "blast_radius": {"total_affected": 3, "estimated_severity": "low"},
            "risk_score": 25.0,
        }
        c_hash = self.gen.compute_hash(payload)
        sig = self.gen.generate_signature(c_hash)
        # Untampered verification succeeds
        self.assertTrue(self.gen.verify_integrity(payload, c_hash, sig))

    def test_tampered_content_and_signature_rejection(self):
        """Test that tampered content, altered hash, or corrupted signature are strictly rejected."""
        payload = {"sample": "evidence", "risk_score": 42.5}
        c_hash = self.gen.compute_hash(payload)
        sig = self.gen.generate_signature(c_hash)

        # 1. Tampered payload content
        tampered_payload = {"sample": "evidence", "risk_score": 99.9}
        self.assertFalse(self.gen.verify_integrity(tampered_payload, c_hash, sig))

        # 2. Corrupted content hash
        tampered_hash = "0000000000000000000000000000000000000000000000000000000000000000"
        self.assertFalse(self.gen.verify_integrity(payload, tampered_hash, sig))

        # 3. Corrupted signature
        tampered_sig = "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
        self.assertFalse(self.gen.verify_integrity(payload, c_hash, tampered_sig))

    def test_passport_generation_and_persistence_across_refresh(self):
        """Test generating passport, persisting to SQLite database, and loading in new session."""
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from app.core.database import Base
        from app.models import ChangeRequest, ChangeAssessment, ConsequencePassport, PassportStatus, ChangeStatus, RiskLevel

        test_db = backend_dir.parent / "data" / "test_module11_isolated.db"
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{test_db}{ext}")
            if p.exists():
                p.unlink(missing_ok=True)

        sync_engine = create_engine(f"sqlite:///{test_db.as_posix()}")
        try:
            Base.metadata.create_all(sync_engine)
            ch_id = uuid4()

            # 1. Create ChangeRequest & Assessment
            with Session(sync_engine) as session:
                cr = ChangeRequest(
                    id=ch_id,
                    tenant_id="tenant-test",
                    title="Production RDS Multi-AZ Migration",
                    description="Migrating single AZ RDS instance to Multi-AZ failover cluster",
                    terraform_plan={"format_version": "1.0"},
                    parsed_changes={"summary": {"total_resources": 3, "destructive_changes": 0}},
                    raw_content_hmac="test-hmac-val",
                    redacted_checksum="test-checksum-val",
                    status=ChangeStatus.ANALYZED,
                )
                assessment = ChangeAssessment(
                    id=uuid4(),
                    change_request_id=ch_id,
                    risk_score=30.0,
                    risk_level=RiskLevel.LOW,
                    blast_radius={"total_affected": 1},
                )
                session.add_all([cr, assessment])
                session.commit()

            # 2. Generate and persist passport
            with Session(sync_engine) as session:
                cr = session.get(ChangeRequest, ch_id)
                issued_passport = self.gen.issue_passport(
                    change=cr,
                    assessment=cr.assessment,
                )
                session.add(issued_passport)
                session.commit()
                passport_num = issued_passport.passport_number
                saved_hash = issued_passport.content_hash

            # 3. Fresh session (simulating page reload): verify persistence and relationship
            with Session(sync_engine) as session:
                cr = session.get(ChangeRequest, ch_id)
                self.assertIsNotNone(cr.passport)
                self.assertEqual(cr.passport.passport_number, passport_num)
                self.assertEqual(cr.passport.status, PassportStatus.ISSUED)
                self.assertEqual(cr.passport.content_hash, saved_hash)
                self.assertIsNotNone(cr.passport.signature)
                self.assertTrue(self.gen.verify_integrity(
                    cr.passport.content,
                    cr.passport.content_hash,
                    cr.passport.signature,
                ))
        finally:
            sync_engine.dispose()
            for ext in ["", "-wal", "-shm"]:
                p = Path(f"{test_db}{ext}")
                if p.exists():
                    p.unlink(missing_ok=True)

    def test_tenant_isolation_unauthorized_access(self):
        """Test tenant scoping: verifying that passports belonging to Tenant Alpha cannot be accessed by Tenant Beta."""
        from sqlalchemy import create_engine, select
        from sqlalchemy.orm import Session
        from app.core.database import Base
        from app.models import ChangeRequest, ConsequencePassport, PassportStatus, ChangeStatus

        test_db = backend_dir.parent / "data" / "test_module11_tenant_isolated.db"
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{test_db}{ext}")
            if p.exists():
                p.unlink(missing_ok=True)

        sync_engine = create_engine(f"sqlite:///{test_db.as_posix()}")
        try:
            Base.metadata.create_all(sync_engine)
            ch_id = uuid4()
            pass_id = uuid4()
            with Session(sync_engine) as session:
                # Tenant Alpha creates Change and Passport
                cr = ChangeRequest(
                    id=ch_id,
                    tenant_id="tenant-alpha",
                    title="Tenant Alpha Change",
                    terraform_plan={},
                    parsed_changes={"summary": {}},
                    raw_content_hmac="hmac-alpha",
                    redacted_checksum="sum-alpha",
                    status=ChangeStatus.ANALYZED,
                )
                passport = ConsequencePassport(
                    id=pass_id,
                    change_request_id=ch_id,
                    version="1.0",
                    passport_number="CCP-ALPHA-01",
                    content={"tenant": "tenant-alpha"},
                    content_hash="hash-alpha",
                    signature="sig-alpha",
                    status=PassportStatus.ISSUED,
                    issued_at=datetime.now(timezone.utc),
                )
                session.add_all([cr, passport])
                session.commit()

            # Query as Tenant Beta: Must return None (tenant isolated)
            with Session(sync_engine) as session:
                query = (
                    select(ConsequencePassport)
                    .join(ChangeRequest, ConsequencePassport.change_request_id == ChangeRequest.id)
                    .where(
                        ConsequencePassport.id == pass_id,
                        ChangeRequest.tenant_id == "tenant-beta",
                    )
                )
                result = session.execute(query).scalar_one_or_none()
                self.assertIsNone(result, "Cross-tenant security breach: tenant-beta accessed tenant-alpha passport!")
        finally:
            sync_engine.dispose()
            for ext in ["", "-wal", "-shm"]:
                p = Path(f"{test_db}{ext}")
                if p.exists():
                    p.unlink(missing_ok=True)


class TestModule10InfrastructureMemory(unittest.TestCase):
    """
    Test suite for Module 10: Infrastructure Memory & Drift Intelligence.
    Focuses on InfrastructureSnapshot tenant isolation, resource access validation,
    topology generation scoping, and migration safety.
    """
    def setUp(self):
        self.test_db = backend_dir.parent / "data" / "test_module10_tenant_isolated.db"
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{self.test_db}{ext}")
            if p.exists():
                p.unlink(missing_ok=True)

    def tearDown(self):
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{self.test_db}{ext}")
            if p.exists():
                p.unlink(missing_ok=True)

    def _seed_alpha_beta_environment(self, sync_engine):
        from sqlalchemy.orm import Session
        from app.models import HealthStatus, InfrastructureResource, InfrastructureSnapshot, User, UserRole

        user_a_id = uuid4()
        user_b_id = uuid4()
        snap_a_id = uuid4()
        snap_b_id = uuid4()

        with Session(sync_engine) as session:
            user_a = User(
                id=user_a_id,
                tenant_id="tenant-alpha",
                email="admin@alpha.test",
                hashed_password="hash",
                full_name="Alpha Admin",
                role=UserRole.ADMIN,
                is_active=True,
            )
            user_b = User(
                id=user_b_id,
                tenant_id="tenant-beta",
                email="admin@beta.test",
                hashed_password="hash",
                full_name="Beta Admin",
                role=UserRole.ADMIN,
                is_active=True,
            )
            session.add_all([user_a, user_b])
            session.commit()

            # Snapshot Alpha
            snap_a = InfrastructureSnapshot(
                id=snap_a_id,
                tenant_id="tenant-alpha",
                created_by_id=user_a_id,
                name="Alpha Production Topology",
                version="1.0",
                description="Alpha tenant baseline",
                resource_data={"env": "prod-alpha"},
                checksum="sum-alpha",
                captured_at=datetime.now(timezone.utc),
            )
            # Resources for Snapshot Alpha (VPC, Subnet, EC2)
            res_a1 = InfrastructureResource(
                id=uuid4(),
                snapshot_id=snap_a_id,
                resource_type="aws_vpc",
                resource_id="vpc-alpha-1",
                resource_name="alpha-vpc",
                provider="aws",
                region="us-east-1",
                health_status=HealthStatus.HEALTHY,
                configuration={"cidr_block": "10.0.0.0/16"},
                tags={"Tenant": "Alpha"},
            )
            res_a2 = InfrastructureResource(
                id=uuid4(),
                snapshot_id=snap_a_id,
                resource_type="aws_subnet",
                resource_id="subnet-alpha-1",
                resource_name="alpha-subnet",
                provider="aws",
                region="us-east-1",
                health_status=HealthStatus.HEALTHY,
                configuration={"vpc_id": "vpc-alpha-1"},
                tags={"Tenant": "Alpha"},
            )
            res_a3 = InfrastructureResource(
                id=uuid4(),
                snapshot_id=snap_a_id,
                resource_type="aws_instance",
                resource_id="i-alpha-1",
                resource_name="alpha-api",
                provider="aws",
                region="us-east-1",
                health_status=HealthStatus.HEALTHY,
                configuration={"subnet_id": "subnet-alpha-1", "instance_type": "t3.medium"},
                tags={"Tenant": "Alpha"},
            )

            # Snapshot Beta
            snap_b = InfrastructureSnapshot(
                id=snap_b_id,
                tenant_id="tenant-beta",
                created_by_id=user_b_id,
                name="Beta Staging Topology",
                version="2.0",
                description="Beta tenant baseline",
                resource_data={"env": "staging-beta"},
                checksum="sum-beta",
                captured_at=datetime.now(timezone.utc),
            )
            # Resources for Snapshot Beta (VPC, RDS)
            res_b1 = InfrastructureResource(
                id=uuid4(),
                snapshot_id=snap_b_id,
                resource_type="aws_vpc",
                resource_id="vpc-beta-1",
                resource_name="beta-vpc",
                provider="aws",
                region="us-west-2",
                health_status=HealthStatus.HEALTHY,
                configuration={"cidr_block": "172.16.0.0/16"},
                tags={"Tenant": "Beta"},
            )
            res_b2 = InfrastructureResource(
                id=uuid4(),
                snapshot_id=snap_b_id,
                resource_type="aws_rds_instance",
                resource_id="rds-beta-1",
                resource_name="beta-db",
                provider="aws",
                region="us-west-2",
                health_status=HealthStatus.HEALTHY,
                configuration={"instance_class": "db.t3.medium"},
                tags={"Tenant": "Beta"},
            )

            session.add_all([snap_a, res_a1, res_a2, res_a3, snap_b, res_b1, res_b2])
            session.commit()

        return {
            "user_a_id": user_a_id,
            "user_b_id": user_b_id,
            "snap_a_id": snap_a_id,
            "snap_b_id": snap_b_id,
        }

    def test_same_tenant_snapshot_listing_and_access(self):
        """Verify that same-tenant snapshot listing, resource retrieval, and topology generation succeed."""
        from sqlalchemy import create_engine, select
        from sqlalchemy.orm import Session
        from app.core.database import Base
        from app.models import InfrastructureResource, InfrastructureSnapshot
        from app.api.routes.infrastructure import build_snapshot_graph

        sync_engine = create_engine(f"sqlite:///{self.test_db.as_posix()}")
        try:
            Base.metadata.create_all(sync_engine)
            ids = self._seed_alpha_beta_environment(sync_engine)

            with Session(sync_engine) as session:
                # 1. Listing for Tenant Alpha returns only Snapshot Alpha
                q_list = (
                    select(InfrastructureSnapshot)
                    .where(InfrastructureSnapshot.tenant_id == "tenant-alpha")
                    .order_by(InfrastructureSnapshot.captured_at.desc())
                )
                snapshots_alpha = session.execute(q_list).scalars().all()
                self.assertEqual(len(snapshots_alpha), 1)
                self.assertEqual(snapshots_alpha[0].id, ids["snap_a_id"])
                self.assertEqual(snapshots_alpha[0].name, "Alpha Production Topology")

                # 2. Resources for Snapshot Alpha
                q_res = select(InfrastructureResource).where(InfrastructureResource.snapshot_id == ids["snap_a_id"])
                res_alpha = session.execute(q_res).scalars().all()
                self.assertEqual(len(res_alpha), 3)

                # 3. Topology generation for Snapshot Alpha
                topo = build_snapshot_graph(res_alpha)
                self.assertEqual(len(topo["nodes"]), 3)
                self.assertIn("metrics", topo)
                self.assertTrue(topo["metrics"]["node_count"] == 3)
        finally:
            sync_engine.dispose()

    def test_cross_tenant_snapshot_access_returns_none_404(self):
        """Verify that cross-tenant snapshot access strictly returns None (which generates HTTP 404)."""
        from sqlalchemy import create_engine, select
        from sqlalchemy.orm import Session
        from app.core.database import Base
        from app.models import InfrastructureSnapshot

        sync_engine = create_engine(f"sqlite:///{self.test_db.as_posix()}")
        try:
            Base.metadata.create_all(sync_engine)
            ids = self._seed_alpha_beta_environment(sync_engine)

            with Session(sync_engine) as session:
                # Tenant Beta querying Tenant Alpha's snapshot
                q_cross = select(InfrastructureSnapshot).where(
                    InfrastructureSnapshot.id == ids["snap_a_id"],
                    InfrastructureSnapshot.tenant_id == "tenant-beta",
                )
                res_cross = session.execute(q_cross).scalar_one_or_none()
                self.assertIsNone(
                    res_cross,
                    "Security breach: Tenant Beta accessed Tenant Alpha's infrastructure snapshot!"
                )
        finally:
            sync_engine.dispose()

    def test_cross_tenant_resource_and_topology_access_blocked(self):
        """Verify that resource and topology queries validate snapshot tenant ownership and block unauthorized tenants."""
        from sqlalchemy import create_engine, select
        from sqlalchemy.orm import Session
        from app.core.database import Base
        from app.models import InfrastructureSnapshot

        sync_engine = create_engine(f"sqlite:///{self.test_db.as_posix()}")
        try:
            Base.metadata.create_all(sync_engine)
            ids = self._seed_alpha_beta_environment(sync_engine)

            with Session(sync_engine) as session:
                # Simulating list_resources and get_snapshot_topology ownership check
                snapshot = session.execute(
                    select(InfrastructureSnapshot).where(
                        InfrastructureSnapshot.id == ids["snap_a_id"],
                        InfrastructureSnapshot.tenant_id == "tenant-beta",
                    )
                ).scalar_one_or_none()
                self.assertIsNone(
                    snapshot,
                    "Security breach: Snapshot ownership check passed for unauthorized tenant!"
                )
        finally:
            sync_engine.dispose()

    def test_snapshot_listing_does_not_expose_other_tenants(self):
        """Verify that snapshot listing never exposes records from other tenants."""
        from sqlalchemy import create_engine, select
        from sqlalchemy.orm import Session
        from app.core.database import Base
        from app.models import InfrastructureSnapshot

        sync_engine = create_engine(f"sqlite:///{self.test_db.as_posix()}")
        try:
            Base.metadata.create_all(sync_engine)
            ids = self._seed_alpha_beta_environment(sync_engine)

            with Session(sync_engine) as session:
                # Tenant Beta listing
                q_beta = (
                    select(InfrastructureSnapshot)
                    .where(InfrastructureSnapshot.tenant_id == "tenant-beta")
                    .order_by(InfrastructureSnapshot.captured_at.desc())
                )
                snapshots_beta = session.execute(q_beta).scalars().all()
                self.assertEqual(len(snapshots_beta), 1)
                self.assertEqual(snapshots_beta[0].id, ids["snap_b_id"])
                self.assertEqual(snapshots_beta[0].name, "Beta Staging Topology")

                # Verify Alpha snapshot is completely excluded
                beta_ids = [s.id for s in snapshots_beta]
                self.assertNotIn(ids["snap_a_id"], beta_ids)
        finally:
            sync_engine.dispose()

    def test_route_logic_tenant_enforcement(self):
        """Simulate the exact route handlers logic (list_snapshots, list_resources, get_snapshot_topology) under tenant isolation."""
        from sqlalchemy import create_engine, select
        from sqlalchemy.orm import Session
        from app.core.database import Base
        from app.models import InfrastructureResource, InfrastructureSnapshot
        from app.api.routes.infrastructure import build_snapshot_graph

        sync_engine = create_engine(f"sqlite:///{self.test_db.as_posix()}")
        try:
            Base.metadata.create_all(sync_engine)
            ids = self._seed_alpha_beta_environment(sync_engine)

            with Session(sync_engine) as session:
                # 1. list_snapshots for Alpha
                snaps_a = session.execute(
                    select(InfrastructureSnapshot)
                    .where(InfrastructureSnapshot.tenant_id == "tenant-alpha")
                    .order_by(InfrastructureSnapshot.captured_at.desc())
                ).scalars().all()
                self.assertEqual(len(snaps_a), 1)
                self.assertEqual(snaps_a[0].id, ids["snap_a_id"])

                # 2. list_snapshots for Beta
                snaps_b = session.execute(
                    select(InfrastructureSnapshot)
                    .where(InfrastructureSnapshot.tenant_id == "tenant-beta")
                    .order_by(InfrastructureSnapshot.captured_at.desc())
                ).scalars().all()
                self.assertEqual(len(snaps_b), 1)
                self.assertEqual(snaps_b[0].id, ids["snap_b_id"])

                # 3. list_resources for Alpha (Authorized: snapshot found -> returns 3 resources)
                snap_owner_a = session.execute(
                    select(InfrastructureSnapshot).where(
                        InfrastructureSnapshot.id == ids["snap_a_id"],
                        InfrastructureSnapshot.tenant_id == "tenant-alpha",
                    )
                ).scalar_one_or_none()
                self.assertIsNotNone(snap_owner_a)
                res_a = session.execute(
                    select(InfrastructureResource).where(InfrastructureResource.snapshot_id == ids["snap_a_id"])
                ).scalars().all()
                self.assertEqual(len(res_a), 3)

                # 4. list_resources for Beta on Alpha's snapshot (Unauthorized: snapshot is None -> triggers 404)
                snap_owner_cross = session.execute(
                    select(InfrastructureSnapshot).where(
                        InfrastructureSnapshot.id == ids["snap_a_id"],
                        InfrastructureSnapshot.tenant_id == "tenant-beta",
                    )
                ).scalar_one_or_none()
                self.assertIsNone(snap_owner_cross, "Cross-tenant access must yield None resulting in 404")

                # 5. get_snapshot_topology for Alpha (Authorized -> builds graph)
                snap_owner_topo_a = session.execute(
                    select(InfrastructureSnapshot).where(
                        InfrastructureSnapshot.id == ids["snap_a_id"],
                        InfrastructureSnapshot.tenant_id == "tenant-alpha",
                    )
                ).scalar_one_or_none()
                self.assertIsNotNone(snap_owner_topo_a)
                topo_a = build_snapshot_graph(res_a)
                self.assertEqual(len(topo_a["nodes"]), 3)

                # 6. get_snapshot_topology for Beta on Alpha's snapshot (Unauthorized: snapshot is None -> triggers 404)
                snap_owner_topo_cross = session.execute(
                    select(InfrastructureSnapshot).where(
                        InfrastructureSnapshot.id == ids["snap_a_id"],
                        InfrastructureSnapshot.tenant_id == "tenant-beta",
                    )
                ).scalar_one_or_none()
                self.assertIsNone(snap_owner_topo_cross, "Cross-tenant topology check must yield None resulting in 404")
        finally:
            sync_engine.dispose()

    def test_existing_records_migration_safety(self):
        """Verify that existing snapshots with created_by_id are safely updated to creator's tenant_id."""
        import sqlite3
        conn = sqlite3.connect(self.test_db.as_posix())
        try:
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE users (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL
                )
            """)
            cur.execute("""
                CREATE TABLE infrastructure_snapshots (
                    id TEXT PRIMARY KEY,
                    created_by_id TEXT,
                    tenant_id TEXT NOT NULL DEFAULT 'default'
                )
            """)
            user_gamma_id = "user-gamma-123"
            cur.execute("INSERT INTO users VALUES (?, ?)", (user_gamma_id, "tenant-gamma"))

            snap_id = "snap-legacy-456"
            cur.execute("INSERT INTO infrastructure_snapshots VALUES (?, ?, ?)", (snap_id, user_gamma_id, "default"))
            conn.commit()

            cur.execute("""
                UPDATE infrastructure_snapshots
                SET tenant_id = (SELECT tenant_id FROM users WHERE users.id = infrastructure_snapshots.created_by_id)
                WHERE created_by_id IS NOT NULL AND EXISTS (SELECT 1 FROM users WHERE users.id = infrastructure_snapshots.created_by_id)
            """)
            conn.commit()

            cur.execute("SELECT tenant_id FROM infrastructure_snapshots WHERE id = ?", (snap_id,))
            row = cur.fetchone()
            self.assertEqual(row[0], "tenant-gamma")
        finally:
            conn.close()


class TestModule12DeploymentGovernance(unittest.TestCase):
    def setUp(self):
        self.gov = GovernanceEngine()

    def test_unissued_passport_blocks_deployment(self):
        change = MockEntity(
            id=uuid4(),
            title="Risky DB Drop",
            parsed_changes={"summary": {"destructive_changes": 1}},
            security_findings=[],
        )
        assessment = MockEntity(
            risk_score=75.0,
            risk_level="critical",
        )
        report = self.gov.check_eligibility(
            change=change,
            assessment=assessment,
            passport=None, # Missing passport
            approvals=[],
        )
        self.assertFalse(report.is_eligible)
        self.assertEqual(report.decision, "BLOCKED")
        self.assertTrue(any("Missing or unissued" in r for r in report.blocking_reasons))

    def test_single_vs_dual_approval_thresholds(self):
        change = MockEntity(id=uuid4(), title="Routine Update", parsed_changes={"summary": {}}, security_findings=[])
        passport = MockEntity(status="issued")

        # Score < 30 (medium/low) -> requires 1 approval
        low_assessment = MockEntity(risk_score=20.0, risk_level="medium")
        rep_one_needed = self.gov.check_eligibility(
            change=change,
            assessment=low_assessment,
            passport=passport,
            approvals=[MockEntity(decision="approved", reviewer_id=uuid4())],
        )
        self.assertTrue(rep_one_needed.is_eligible)
        self.assertEqual(rep_one_needed.approvals_required, 1)

        # Score >= 30 (high/critical) -> requires 2 distinct reviewers
        high_assessment = MockEntity(risk_score=35.0, risk_level="high")
        rev1 = uuid4()
        rev2 = uuid4()
        rep_same_rev = self.gov.check_eligibility(
            change=change,
            assessment=high_assessment,
            passport=passport,
            approvals=[
                MockEntity(decision="approved", reviewer_id=rev1),
                MockEntity(decision="approved", reviewer_id=rev1),
            ],
        )
        self.assertFalse(rep_same_rev.is_eligible)
        self.assertEqual(rep_same_rev.approvals_required, 2)
        self.assertEqual(rep_same_rev.approvals_received, 1)

        rep_two_distinct = self.gov.check_eligibility(
            change=change,
            assessment=high_assessment,
            passport=passport,
            approvals=[
                MockEntity(decision="approved", reviewer_id=rev1),
                MockEntity(decision="approved", reviewer_id=rev2),
            ],
        )
        self.assertTrue(rep_two_distinct.is_eligible)
        self.assertEqual(rep_two_distinct.decision, "ELIGIBLE")


class TestModule1And2Extended(unittest.TestCase):
    def setUp(self):
        self.parser = TerraformPlanParser()
        self.graph_engine = DependencyGraphEngine()

    def test_sensitive_value_redaction(self):
        plan_with_secret = {
            "format_version": "1.0",
            "terraform_version": "1.6.0",
            "resource_changes": [
                {
                    "address": "aws_db_instance.secret_db",
                    "type": "aws_db_instance",
                    "name": "secret_db",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["create"],
                        "before": None,
                        "after": {"identifier": "prod-db", "password": "SuperSecretPassword123!"},
                        "after_sensitive": {"password": True},
                    },
                }
            ],
        }
        parsed = self.parser.parse(plan_with_secret)
        res = parsed["resources"][0]
        self.assertEqual(res["after_config"]["password"], "(sensitive)")
        self.assertNotIn("SuperSecretPassword123!", str(parsed))

    def test_scenarios_a_through_e_parse_cleanly(self):
        from app.services.demo_scenarios import DEMO_SCENARIOS

        self.assertEqual(len(DEMO_SCENARIOS), 5)
        for item in DEMO_SCENARIOS:
            parsed = self.parser.parse(item["terraform_plan"])
            self.assertGreater(parsed["summary"]["total_resources"], 0, f"{item['id']} produced 0 resources")
            graph_data, blast = self.graph_engine.build_from_parsed_resources(parsed["resources"])
            self.assertEqual(len(graph_data["nodes"]), len(parsed["resources"]))
            self.assertIn("metrics", graph_data)
            self.assertIsInstance(blast, dict)

    def test_multi_vpc_does_not_create_all_to_all_mesh(self):
        resources = [
            {"address": "aws_vpc.alpha", "resource_type": "aws_vpc", "action": "no-op", "after_config": {"id": "vpc-1"}, "dependencies": []},
            {"address": "aws_vpc.beta", "resource_type": "aws_vpc", "action": "no-op", "after_config": {"id": "vpc-2"}, "dependencies": []},
            {
                "address": "aws_subnet.alpha_1",
                "resource_type": "aws_subnet",
                "action": "create",
                "after_config": {"vpc_id": "vpc-1"},
                "dependencies": [{"target": "aws_vpc.alpha", "attribute": "vpc_id", "source": "attribute"}],
            },
            {
                "address": "aws_subnet.beta_1",
                "resource_type": "aws_subnet",
                "action": "create",
                "after_config": {"vpc_id": "vpc-2"},
                "dependencies": [{"target": "aws_vpc.beta", "attribute": "vpc_id", "source": "attribute"}],
            },
        ]
        graph_data, _ = self.graph_engine.build_from_parsed_resources(resources)
        edges = [(e["source"], e["target"]) for e in graph_data["edges"]]
        self.assertIn(("aws_subnet.alpha_1", "aws_vpc.alpha"), edges)
        self.assertIn(("aws_subnet.beta_1", "aws_vpc.beta"), edges)
        self.assertNotIn(("aws_subnet.beta_1", "aws_vpc.alpha"), edges)
        self.assertNotIn(("aws_subnet.alpha_1", "aws_vpc.beta"), edges)


class TestModule3And9And11Extended(unittest.TestCase):
    def test_risk_score_boundaries(self):
        from app.services.consequence.analyzer import score_to_level
        from app.models import RiskLevel

        self.assertEqual(score_to_level(0), RiskLevel.INFO)
        self.assertEqual(score_to_level(4.9), RiskLevel.INFO)
        self.assertEqual(score_to_level(5.0), RiskLevel.LOW)
        self.assertEqual(score_to_level(14.9), RiskLevel.LOW)
        self.assertEqual(score_to_level(15.0), RiskLevel.MEDIUM)
        self.assertEqual(score_to_level(29.9), RiskLevel.MEDIUM)
        self.assertEqual(score_to_level(30.0), RiskLevel.HIGH)
        self.assertEqual(score_to_level(59.9), RiskLevel.HIGH)
        self.assertEqual(score_to_level(60.0), RiskLevel.CRITICAL)

    def test_passport_pdf_generation(self):
        from app.services.passport.passport_generator import render_passport_pdf

        gen = PassportGenerator()
        change = MockEntity(id=uuid4(), title="Scenario PDF Check", parsed_changes={"summary": {"total_resources": 2, "total_changes": 1}})
        passport = gen.issue_passport(change=change)
        pdf_bytes = render_passport_pdf(passport)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        self.assertIn(b"EOF", pdf_bytes)

    def test_consequence_and_security_rules_across_scenarios(self):
        import asyncio
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
        from app.models import Base, ChangeRequest, User, UserRole
        from app.services.consequence.analyzer import ConsequenceAnalyzer
        from app.services.demo_scenarios import DEMO_SCENARIOS

        test_db = backend_dir.parent / "data" / "test_consequence_isolated.db"
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{test_db}{ext}")
            if p.exists():
                p.unlink(missing_ok=True)

        async def _run():
            engine = create_async_engine(f"sqlite+aiosqlite:///{test_db.as_posix()}")
            try:
                async with engine.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)
                SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
                parser = TerraformPlanParser()

                async with SessionLocal() as db:
                    user = User(
                        id=uuid4(),
                        tenant_id="tenant-sec",
                        email="sec@test.local",
                        hashed_password="hash",
                        full_name="Sec Engineer",
                        role=UserRole.ENGINEER,
                    )
                    db.add(user)
                    await db.flush()

                    # Scenario B (Dangerous DB delete) + Scenario C (Security exposure)
                    scenarios_by_id = {s["id"]: s for s in DEMO_SCENARIOS}
                    for key in ("scenario-b", "scenario-c"):
                        sc = scenarios_by_id[key]
                        parsed = parser.parse(sc["terraform_plan"])
                        cr = ChangeRequest(
                            tenant_id="tenant-sec",
                            title=sc["title"],
                            terraform_plan=sc["terraform_plan"],
                            parsed_changes=parsed,
                            redacted_checksum=parsed["checksum"],
                            created_by_id=user.id,
                        )
                        db.add(cr)
                        await db.flush()

                        analyzer = ConsequenceAnalyzer(db)
                        assessment = await analyzer.analyze(cr)
                        await db.commit()
                        self.assertGreaterEqual(assessment.risk_score, 30.0, f"{key} should score HIGH/CRITICAL")

                        if key == "scenario-c":
                            await db.refresh(cr, attribute_names=["security_findings"])
                            check_ids = {sf.check_id for sf in cr.security_findings}
                            self.assertTrue({"SEC-001", "SEC-002", "SEC-003"}.intersection(check_ids))
            finally:
                await engine.dispose()

        try:
            asyncio.run(_run())
        finally:
            for ext in ["", "-wal", "-shm"]:
                p = Path(f"{test_db}{ext}")
                if p.exists():
                    p.unlink(missing_ok=True)


class TestEndToEndHTTPWorkflowIntegration(unittest.TestCase):
    """Full FastAPI ASGITransport integration test covering Auth, RBAC, all modules, and tenant isolation."""

    def test_full_end_to_end_api_pipeline(self):
        import asyncio
        import os
        import httpx
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
        from app.main import app
        from app.core.database import get_db
        from app.core.security import hash_password
        from app.models import Base, User, UserRole

        test_db = backend_dir.parent / "data" / "test_e2e_api_suite.db"
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{test_db}{ext}")
            if p.exists():
                p.unlink(missing_ok=True)

        async def _run_api_tests():
            engine = create_async_engine(f"sqlite+aiosqlite:///{test_db.as_posix()}")
            SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

            async def override_get_db():
                async with SessionLocal() as session:
                    try:
                        yield session
                        await session.commit()
                    except Exception:
                        await session.rollback()
                        raise

            app.dependency_overrides[get_db] = override_get_db
            try:
                async with engine.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)

                async with SessionLocal() as db:
                    db.add_all([
                        User(
                            tenant_id="tenant-alpha",
                            email="admin@alpha.test",
                            hashed_password=hash_password("TestPass123!"),
                            full_name="Alpha Admin",
                            role=UserRole.ADMIN,
                            is_active=True,
                        ),
                        User(
                            tenant_id="tenant-alpha",
                            email="reviewer@alpha.test",
                            hashed_password=hash_password("TestPass123!"),
                            full_name="Alpha Reviewer",
                            role=UserRole.REVIEWER,
                            is_active=True,
                        ),
                        User(
                            tenant_id="tenant-alpha",
                            email="viewer@alpha.test",
                            hashed_password=hash_password("TestPass123!"),
                            full_name="Alpha Viewer",
                            role=UserRole.VIEWER,
                            is_active=True,
                        ),
                        User(
                            tenant_id="tenant-beta",
                            email="beta@beta.test",
                            hashed_password=hash_password("TestPass123!"),
                            full_name="Beta Admin",
                            role=UserRole.ADMIN,
                            is_active=True,
                        ),
                    ])
                    await db.commit()

                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test", follow_redirects=True) as client:
                    # 1. Login tokens
                    async def _login(email: str) -> dict:
                        r = await client.post("/api/v1/auth/login", json={"email": email, "password": "TestPass123!"})
                        self.assertEqual(r.status_code, 200, r.text)
                        return {"Authorization": f"Bearer {r.json()['access_token']}"}

                    admin_hdr = await _login("admin@alpha.test")
                    reviewer_hdr = await _login("reviewer@alpha.test")
                    viewer_hdr = await _login("viewer@alpha.test")
                    beta_hdr = await _login("beta@beta.test")

                    # 2. Fetch Scenario B plan & submit Change Request -> Parser + Graph + Consequence + Security + Cost + Debt
                    sc_resp = await client.get("/api/v1/changes/scenarios", headers=admin_hdr)
                    self.assertEqual(sc_resp.status_code, 200)
                    scenarios = sc_resp.json()["scenarios"]
                    self.assertEqual(len(scenarios), 5)
                    scen_b = next(s for s in scenarios if s["id"] == "scenario-b")

                    create_resp = await client.post(
                        "/api/v1/changes/",
                        json={"title": scen_b["title"], "description": scen_b["summary"], "terraform_plan": scen_b["terraform_plan"]},
                        headers=admin_hdr,
                    )
                    self.assertEqual(create_resp.status_code, 201, create_resp.text)
                    change_id = create_resp.json()["id"]

                    detail_resp = await client.get(f"/api/v1/changes/{change_id}", headers=admin_hdr)
                    self.assertEqual(detail_resp.status_code, 200)
                    assessment_id = detail_resp.json()["assessment"]["id"]

                    # 3. Dependency Graph, Assessment & Cost
                    g_resp = await client.get(f"/api/v1/graph/topology?change_id={change_id}", headers=admin_hdr)
                    self.assertEqual(g_resp.status_code, 200)
                    self.assertIn("nodes", g_resp.json())

                    a_resp = await client.get(f"/api/v1/assessments/{assessment_id}", headers=admin_hdr)
                    self.assertEqual(a_resp.status_code, 200)
                    self.assertGreaterEqual(a_resp.json()["risk_score"], 30.0)

                    c_resp = await client.get(f"/api/v1/cost/changes/{change_id}?region=us-west-2", headers=admin_hdr)
                    self.assertEqual(c_resp.status_code, 200)
                    self.assertIn("hourly_net_delta", c_resp.json())

                    # 4. Linked Counterfactual Simulation
                    sim_resp = await client.post(
                        "/api/v1/simulations/compare",
                        json={
                            "name": "Linked Sim Test",
                            "baseline_instance_type": "db.m5.large",
                            "baseline_count": 1,
                            "alternative_instance_type": "db.m5.large",
                            "alternative_count": 1,
                            "multi_az": True,
                            "change_request_id": change_id,
                        },
                        headers=admin_hdr,
                    )
                    self.assertEqual(sim_resp.status_code, 200, sim_resp.text)
                    self.assertIn("risk_changes", sim_resp.json())

                    # 5. Mode A Chaos Simulation + Recovery Proof
                    chaos_create = await client.post(
                        "/api/v1/chaos/experiments",
                        json={
                            "name": "API Pipeline Chaos",
                            "experiment_type": "container_termination",
                            "target_resource": "mock-sandbox-pod-1",
                            "duration_seconds": 15,
                            "execution_mode": "SIMULATED",
                            "confirm_execution": True,
                            "change_request_id": change_id,
                            "auto_execute": True,
                        },
                        headers=admin_hdr,
                    )
                    self.assertEqual(chaos_create.status_code, 201, chaos_create.text)
                    self.assertTrue(chaos_create.json()["is_simulated"])

                    # 6. Passport Generate, PDF Export & Tamper Verification Demo
                    pass_resp = await client.post(f"/api/v1/passports/generate/{change_id}", headers=admin_hdr)
                    self.assertEqual(pass_resp.status_code, 200, pass_resp.text)
                    passport_id = pass_resp.json()["passport_id"]

                    pdf_resp = await client.get(f"/api/v1/passports/{passport_id}/pdf", headers=admin_hdr)
                    self.assertEqual(pdf_resp.status_code, 200)
                    self.assertTrue(pdf_resp.content.startswith(b"%PDF-1.4"))

                    tamper_resp = await client.post(f"/api/v1/passports/{passport_id}/verify-tamper", json={}, headers=admin_hdr)
                    self.assertEqual(tamper_resp.status_code, 200, tamper_resp.text)
                    self.assertTrue(tamper_resp.json()["original_valid"])
                    self.assertFalse(tamper_resp.json()["tampered_valid"])

                    # 7. RBAC Viewer denial + Two-person Governance Enforcement
                    deny_resp = await client.post(
                        "/api/v1/governance/approvals",
                        json={"passport_id": passport_id, "decision": "approved", "comments": "Viewer attempt"},
                        headers=viewer_hdr,
                    )
                    self.assertEqual(deny_resp.status_code, 403)

                    elig_0 = await client.get(f"/api/v1/governance/eligibility/{change_id}", headers=admin_hdr)
                    self.assertFalse(elig_0.json()["is_eligible"])

                    app1 = await client.post(
                        "/api/v1/governance/approvals",
                        json={"passport_id": passport_id, "decision": "approved", "comments": "First approval"},
                        headers=admin_hdr,
                    )
                    self.assertEqual(app1.status_code, 200, app1.text)
                    elig_1 = await client.get(f"/api/v1/governance/eligibility/{change_id}", headers=admin_hdr)
                    self.assertFalse(elig_1.json()["is_eligible"]) # Needs 2 distinct reviewers!

                    app2 = await client.post(
                        "/api/v1/governance/approvals",
                        json={"passport_id": passport_id, "decision": "approved", "comments": "Second approval"},
                        headers=reviewer_hdr,
                    )
                    self.assertEqual(app2.status_code, 200, app2.text)
                    elig_2 = await client.get(f"/api/v1/governance/eligibility/{change_id}", headers=admin_hdr)
                    self.assertTrue(elig_2.json()["is_eligible"])
                    self.assertEqual(elig_2.json()["decision"], "ELIGIBLE")

                    # 8. Infrastructure Memory, Audit Events & Dashboard Metrics
                    mem_resp = await client.get("/api/v1/memory/history", headers=admin_hdr)
                    self.assertEqual(mem_resp.status_code, 200)
                    self.assertGreaterEqual(len(mem_resp.json()["items"]), 1)

                    aud_resp = await client.get("/api/v1/memory/audit-events", headers=admin_hdr)
                    self.assertEqual(aud_resp.status_code, 200)
                    self.assertGreaterEqual(len(aud_resp.json()["events"]), 1)

                    dash_resp = await client.get("/api/v1/dashboard/stats", headers=admin_hdr)
                    self.assertEqual(dash_resp.status_code, 200)
                    self.assertGreaterEqual(dash_resp.json()["total_changes"], 1)

                    # 9. Strict Cross-Tenant Isolation (tenant-beta must get 404)
                    self.assertEqual((await client.get(f"/api/v1/changes/{change_id}", headers=beta_hdr)).status_code, 404)
                    self.assertEqual((await client.get(f"/api/v1/graph/topology?change_id={change_id}", headers=beta_hdr)).status_code, 404)
                    self.assertEqual((await client.get(f"/api/v1/assessments/{assessment_id}", headers=beta_hdr)).status_code, 404)
                    self.assertEqual((await client.get(f"/api/v1/passports/{passport_id}/pdf", headers=beta_hdr)).status_code, 404)
                    self.assertEqual((await client.get(f"/api/v1/governance/eligibility/{change_id}", headers=beta_hdr)).status_code, 404)

                    # 10. Authoritative Policy, CI/CD Gate, Prometheus Metrics, and AWS Connection Endpoints
                    pol_resp = await client.get("/api/v1/governance/policy", headers=admin_hdr)
                    self.assertEqual(pol_resp.status_code, 200)
                    self.assertEqual(pol_resp.json()["dual_approval_min_risk_score"], 30.0)

                    # CI/CD Gate blocks Scenario B without dual approval & passes Scenario A? (Scenario A still needs 1 human approval)
                    ci_resp = await client.post(
                        "/api/v1/ci/evaluate",
                        json={"title": "CI Gate Block Check", "terraform_plan": scen_b["terraform_plan"]},
                        headers=admin_hdr,
                    )
                    self.assertEqual(ci_resp.status_code, 200, ci_resp.text)
                    self.assertEqual(ci_resp.json()["gate_status"], "BLOCK")
                    self.assertEqual(ci_resp.json()["exit_code"], 1)
                    self.assertIsNotNone(ci_resp.json()["passport_number"])

                    # AWS Connections: reject secret field extra, accept valid Role ARN, isolate cross-tenant
                    bad_secret_resp = await client.post(
                        "/api/v1/aws/connections",
                        json={"name": "Bad", "aws_secret_access_key": "DO-NOT-ALLOW"},
                        headers=admin_hdr,
                    )
                    self.assertEqual(bad_secret_resp.status_code, 422)

                    aws_create = await client.post(
                        "/api/v1/aws/connections",
                        json={
                            "name": "Prod Audit Role",
                            "region": "us-east-1",
                            "connection_mode": "sts_assume_role",
                            "role_arn": "arn:aws:iam::123456789012:role/ATLASReadOnlyRole",
                            "external_id": "ext-123",
                        },
                        headers=admin_hdr,
                    )
                    self.assertEqual(aws_create.status_code, 201, aws_create.text)
                    conn_id = aws_create.json()["id"]
                    self.assertEqual((await client.get(f"/api/v1/aws/connections/{conn_id}/metrics", headers=beta_hdr)).status_code, 404)

                    cw_resp = await client.get(f"/api/v1/aws/connections/{conn_id}/metrics", headers=admin_hdr)
                    self.assertEqual(cw_resp.status_code, 200)
                    self.assertEqual(cw_resp.json()["measurement_type"], "UNAVAILABLE METRICS")

                    bill_resp = await client.get("/api/v1/cost/actual-billing", headers=admin_hdr)
                    self.assertEqual(bill_resp.status_code, 200)
                    self.assertFalse(bill_resp.json()["available"])

                    metrics_resp = await client.get("/metrics")
                    self.assertEqual(metrics_resp.status_code, 200)
                    self.assertIn("atlas_http_requests_total", metrics_resp.text)
            finally:
                app.dependency_overrides.clear()
                await engine.dispose()

        prev_testing = os.environ.get("ATLAS_TESTING")
        os.environ["ATLAS_TESTING"] = "1"
        try:
            asyncio.run(_run_api_tests())
        finally:
            if prev_testing is None:
                os.environ.pop("ATLAS_TESTING", None)
            else:
                os.environ["ATLAS_TESTING"] = prev_testing
            for ext in ["", "-wal", "-shm"]:
                p = Path(f"{test_db}{ext}")
                if p.exists():
                    p.unlink(missing_ok=True)


class TestAWSIntegrationAndProviders(unittest.TestCase):
    """Mocked unit & DB persistence tests for AWS STS, Discovery, Pricing API, CloudWatch, and Security Auditor."""

    def test_sts_assume_role_and_paginated_discovery_with_partial_access_denied(self):
        import types
        import asyncio
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
        from app.models import Base, InfrastructureResource
        from sqlalchemy import select
        from app.services.aws.client_factory import AWSClientFactory
        from app.services.aws.discovery_service import AWSDiscoveryService
        from app.services.aws.security_auditor import AWSSecurityAuditor
        from app.services.cost.cost_engine import CostIntelligenceEngine
        from app.services.cost.pricing_providers import AWSCostExplorerProvider, AWSPricingAPIProvider
        from app.services.monitoring.cloudwatch_provider import CloudWatchMetricsProvider

        class FakePaginator:
            def __init__(self, pages):
                self._pages = pages
            def paginate(self, **kwargs):
                return iter(self._pages)

        class FakeSTS:
            def __init__(self, acct="111122223333"):
                self._acct = acct
            def assume_role(self, **kwargs):
                self.last_assume = kwargs
                return {"Credentials": {"AccessKeyId": "ASIAFAKE1", "SecretAccessKey": "SECRETFAKE", "SessionToken": "TOK"}}
            def get_caller_identity(self):
                return {"Account": self._acct, "Arn": f"arn:aws:sts::{self._acct}:assumed-role/ATLASReadOnly/session"}

        class FakeEC2:
            def describe_availability_zones(self, **kwargs):
                return {"AvailabilityZones": [{"ZoneName": "us-east-1a"}]}
            def get_paginator(self, op):
                mapping = {
                    "describe_vpcs": [{"Vpcs": [{"VpcId": "vpc-123", "CidrBlock": "10.0.0.0/16"}]}],
                    "describe_subnets": [{"Subnets": [{"SubnetId": "subnet-123", "VpcId": "vpc-123", "AvailabilityZone": "us-east-1a"}]}],
                    "describe_security_groups": [{"SecurityGroups": [{"GroupId": "sg-123", "VpcId": "vpc-123", "GroupName": "open-ssh", "IpPermissions": [{"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]}]}]}],
                    "describe_instances": [{"Reservations": [{"Instances": [{"InstanceId": "i-123", "InstanceType": "t3.medium", "State": {"Name": "running"}, "SubnetId": "subnet-123", "VpcId": "vpc-123", "SecurityGroups": [{"GroupId": "sg-123"}], "Placement": {"AvailabilityZone": "us-east-1a"}}]}]}],
                }
                return FakePaginator(mapping[op])

        class FakeS3:
            def list_buckets(self):
                return {"Buckets": [{"Name": "demo-unblocked-bucket"}]}
            def get_bucket_encryption(self, Bucket):
                raise RuntimeError("ServerSideEncryptionConfigurationNotFoundError")
            def get_public_access_block(self, Bucket):
                return {"PublicAccessBlockConfiguration": {"BlockPublicAcls": False}}

        class FakeRDSAccessDenied:
            def get_paginator(self, op):
                raise RuntimeError("AccessDenied: User is not authorized to perform rds:DescribeDBInstances")

        class FakeELB:
            def get_paginator(self, op):
                return FakePaginator([{"LoadBalancers": [{"LoadBalancerArn": "arn:aws:elasticloadbalancing:us-east-1:111122223333:loadbalancer/app/web/abc", "LoadBalancerName": "web-alb", "VpcId": "vpc-123", "State": {"Code": "active"}}]}])

        class FakeIAM:
            def get_paginator(self, op):
                return FakePaginator([{"Roles": [{"RoleId": "AROA123", "RoleName": "AdminRole", "Arn": "arn:aws:iam::111122223333:role/AdminRole"}]}])
            def list_attached_role_policies(self, RoleName):
                return {"AttachedPolicies": [{"PolicyArn": "arn:aws:iam::aws:policy/AdministratorAccess"}]}

        class FakePricing:
            def get_products(self, **kwargs):
                filters = {f["Field"]: f["Value"] for f in kwargs.get("Filters", [])}
                if filters.get("instanceType") == "p99.unknown":
                    return {"PriceList": []}
                return {"PriceList": ['{"terms":{"OnDemand":{"T1":{"priceDimensions":{"D1":{"pricePerUnit":{"USD":"0.05"}}}}}}}']}

        class FakeCE:
            def get_cost_and_usage(self, **kwargs):
                return {"ResultsByTime": [{"Groups": [{"Keys": ["AmazonEC2"], "Metrics": {"UnblendedCost": {"Amount": "42.50"}}}]}]}

        class FakeCW:
            def get_metric_statistics(self, **kwargs):
                return {"Datapoints": [{"Average": 23.4, "Maximum": 41.2, "Unit": "Percent", "Timestamp": "2026-12-19T00:00:00Z"}]}

        class FakeSession:
            def __init__(self, **kwargs):
                self._creds = kwargs.get("aws_access_key_id", "ambient")
            def get_credentials(self):
                return object() if self._creds else None
            def client(self, svc, region_name=None):
                return {
                    "sts": FakeSTS(),
                    "ec2": FakeEC2(),
                    "s3": FakeS3(),
                    "rds": FakeRDSAccessDenied(),
                    "elbv2": FakeELB(),
                    "iam": FakeIAM(),
                    "pricing": FakePricing(),
                    "ce": FakeCE(),
                    "cloudwatch": FakeCW(),
                }[svc]

        fake_boto3 = types.SimpleNamespace(Session=lambda **kw: FakeSession(**kw))
        factory = AWSClientFactory(boto3_module=fake_boto3)
        res = factory.create_and_validate_session(
            region="us-east-1",
            connection_mode="sts_assume_role",
            role_arn="arn:aws:iam::111122223333:role/ATLASReadOnly",
            external_id="atlas-ext-1",
        )
        self.assertTrue(res.connected)
        self.assertEqual(res.account_id, "111122223333")

        collector = AWSDiscoveryService(client_factory=factory)
        outcome = collector.collect_into_memory(aws_session=res.session, account_id=res.account_id, region="us-east-1")
        self.assertEqual(outcome.status, "partial")  # RDS had AccessDenied while others succeeded
        self.assertEqual(outcome.service_permissions["rds"]["status"], "access_denied")
        self.assertEqual(outcome.service_permissions["ec2:instances"]["count"], 1)
        self.assertGreaterEqual(len(outcome.resources), 7)

        # Verify Pricing API provider + Unknown pricing + Cost Explorer billing + CloudWatch live telemetry
        ce_data = AWSCostExplorerProvider().fetch_last_30_days(res.session)
        self.assertTrue(ce_data["available"])
        self.assertEqual(ce_data["pricing_mode"], "ACTUAL AWS BILLING DATA")
        self.assertEqual(ce_data["total_usd"], 42.50)

        cost_report = CostIntelligenceEngine().analyze_plan_cost([
            {"address": "aws_instance.api", "resource_type": "aws_instance", "action": "create", "after_config": {"instance_type": "t3.medium"}},
            {"address": "aws_instance.unknown_gpu", "resource_type": "aws_instance", "action": "create", "after_config": {"instance_type": "p99.unknown"}},
        ], region="us-east-1", aws_session=res.session)
        self.assertEqual(cost_report.pricing_mode, "AWS PRICING API ESTIMATE")
        self.assertEqual(cost_report.items[1].price_status, "UNKNOWN")

        cw_data = CloudWatchMetricsProvider().collect_for_resources(aws_session=res.session, region="us-east-1", resources=outcome.resources)
        self.assertEqual(cw_data["measurement_type"], "LIVE METRICS")
        self.assertGreaterEqual(len(cw_data["metrics"]), 1)

        # Verify DB persistence & deduplicated Live AWS Security Auditor
        test_db = backend_dir.parent / "data" / "test_aws_discovery_isolated.db"
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{test_db}{ext}")
            if p.exists():
                p.unlink(missing_ok=True)

        async def _persist_check():
            eng = create_async_engine(f"sqlite+aiosqlite:///{test_db.as_posix()}")
            SessionLocal = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
            async with eng.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with SessionLocal() as db:
                snap = await collector.persist_discovery(
                    db=db, outcome=outcome, tenant_id="tenant-aws", user_id=None,
                    snapshot_name="Live Test Snap", account_id=res.account_id, region="us-east-1",
                )
                auditor = AWSSecurityAuditor()
                sec = auditor.evaluate_resources(
                    resources=outcome.resources, account_id=res.account_id,
                    region="us-east-1", tenant_id="tenant-aws", snapshot_id=str(snap.id),
                )
                added1 = await auditor.persist_deduplicated_findings(db=db, findings=sec, tenant_id="tenant-aws")
                added2 = await auditor.persist_deduplicated_findings(db=db, findings=sec, tenant_id="tenant-aws")
                await db.commit()
                self.assertGreaterEqual(added1, 3)  # Open SSH + S3 public/unencrypted + AdminAccess
                self.assertEqual(added2, 0)  # Strictly deduplicated on second run!
                rows = (await db.execute(select(InfrastructureResource).where(InfrastructureResource.snapshot_id == snap.id))).scalars().all()
                self.assertEqual(len(rows), len(outcome.resources))
            await eng.dispose()

        try:
            asyncio.run(_persist_check())
        finally:
            for ext in ["", "-wal", "-shm"]:
                p = Path(f"{test_db}{ext}")
                if p.exists():
                    p.unlink(missing_ok=True)


if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for test_class in [
        TestModule1TerraformParser,
        TestModule2DependencyGraph,
        TestModule4CounterfactualSimulator,
        TestModule5ChaosEngineering,
        TestModule6RecoveryProof,
        TestModule8CostIntelligence,
        TestModule10InfrastructureMemory,
        TestModule11PassportGenerator,
        TestModule12DeploymentGovernance,
        TestModule1And2Extended,
        TestModule3And9And11Extended,
        TestEndToEndHTTPWorkflowIntegration,
        TestAWSIntegrationAndProviders,
    ]:
        suite.addTests(loader.loadTestsFromTestCase(test_class))

    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
