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
        TestModule11PassportGenerator,
        TestModule12DeploymentGovernance,
    ]:
        suite.addTests(loader.loadTestsFromTestCase(test_class))

    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
