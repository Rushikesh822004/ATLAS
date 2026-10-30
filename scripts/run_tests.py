"""
ATLAS — Standard Library Test Runner
Executes parser and engine tests using Python's built-in unittest framework.
"""
import sys
import unittest
from pathlib import Path

# Add backend directory to PYTHONPATH
backend_dir = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

from app.services.discovery.terraform_parser import TerraformPlanParser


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
                    "instance_type": "t3.micro",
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
                },
                "after": None,
            },
        },
    ],
}


class TestTerraformPlanParserStandard(unittest.TestCase):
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


if __name__ == "__main__":
    suite = unittest.TestLoader().loadTestsFromTestCase(TestTerraformPlanParserStandard)
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
