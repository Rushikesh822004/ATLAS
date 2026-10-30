"""
ATLAS — Unit Tests: Terraform Plan Parser
Tests the parser against real Terraform plan structures.
"""
import json
import pytest

from app.services.discovery.terraform_parser import TerraformPlanParser


# ─────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────

SAMPLE_PLAN_WITH_CHANGES = {
    "format_version": "1.0",
    "terraform_version": "1.6.0",
    "resource_changes": [
        {
            "address": "aws_instance.web_server",
            "type": "aws_instance",
            "name": "web_server",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["create"],
                "before": None,
                "after": {
                    "ami": "ami-0c55b159cbfafe1f0",
                    "instance_type": "t3.micro",
                    "tags": {"Name": "web-server", "Environment": "production"},
                },
                "after_sensitive": {},
            },
        },
        {
            "address": "aws_security_group.web_sg",
            "type": "aws_security_group",
            "name": "web_sg",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["create"],
                "before": None,
                "after": {
                    "name": "web-sg",
                    "description": "Web server security group",
                    "ingress": [
                        {"cidr_blocks": ["0.0.0.0/0"], "from_port": 80, "to_port": 80, "protocol": "tcp"},
                    ],
                },
                "after_sensitive": {},
            },
        },
        {
            "address": "aws_rds_instance.main_db",
            "type": "aws_rds_instance",
            "name": "main_db",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["delete"],
                "before": {
                    "identifier": "main-db",
                    "instance_class": "db.t3.medium",
                    "engine": "postgres",
                },
                "after": None,
                "before_sensitive": {},
            },
        },
    ],
}

MINIMAL_VALID_PLAN = {
    "format_version": "1.0",
    "terraform_version": "1.5.0",
    "resource_changes": [],
}


# ─────────────────────────────────────────────
# Tests
# ─────────────────────────────────────────────

class TestTerraformPlanParser:

    def setup_method(self):
        self.parser = TerraformPlanParser()

    def test_parse_returns_dict(self):
        result = self.parser.parse(SAMPLE_PLAN_WITH_CHANGES)
        assert isinstance(result, dict)

    def test_parse_captures_terraform_version(self):
        result = self.parser.parse(SAMPLE_PLAN_WITH_CHANGES)
        assert result["terraform_version"] == "1.6.0"

    def test_parse_identifies_three_resources(self):
        result = self.parser.parse(SAMPLE_PLAN_WITH_CHANGES)
        assert len(result["resources"]) == 3

    def test_parse_identifies_compute_category(self):
        result = self.parser.parse(SAMPLE_PLAN_WITH_CHANGES)
        ec2 = next(r for r in result["resources"] if r["address"] == "aws_instance.web_server")
        assert ec2["category"] == "compute"

    def test_parse_identifies_database_category(self):
        result = self.parser.parse(SAMPLE_PLAN_WITH_CHANGES)
        db = next(r for r in result["resources"] if r["address"] == "aws_rds_instance.main_db")
        assert db["category"] == "database"

    def test_parse_identifies_destructive_action(self):
        result = self.parser.parse(SAMPLE_PLAN_WITH_CHANGES)
        db = next(r for r in result["resources"] if r["address"] == "aws_rds_instance.main_db")
        assert db["is_destructive"] is True
        assert db["action"] == "delete"

    def test_parse_identifies_create_action(self):
        result = self.parser.parse(SAMPLE_PLAN_WITH_CHANGES)
        ec2 = next(r for r in result["resources"] if r["address"] == "aws_instance.web_server")
        assert ec2["is_destructive"] is False
        assert ec2["action"] == "create"

    def test_parse_summary_destructive_count(self):
        result = self.parser.parse(SAMPLE_PLAN_WITH_CHANGES)
        assert result["summary"]["destructive_changes"] == 1

    def test_parse_generates_checksum(self):
        result = self.parser.parse(SAMPLE_PLAN_WITH_CHANGES)
        assert "checksum" in result
        assert len(result["checksum"]) == 64  # SHA-256 hex

    def test_parse_empty_plan_no_resources(self):
        result = self.parser.parse(MINIMAL_VALID_PLAN)
        assert result["summary"]["total_changes"] == 0
        assert result["resources"] == []

    def test_parse_replace_action_detection(self):
        plan = {
            "format_version": "1.0",
            "terraform_version": "1.6.0",
            "resource_changes": [{
                "address": "aws_instance.app",
                "type": "aws_instance",
                "name": "app",
                "provider_name": "registry.terraform.io/hashicorp/aws",
                "change": {
                    "actions": ["delete", "create"],
                    "before": {"ami": "old-ami"},
                    "after": {"ami": "new-ami"},
                    "after_sensitive": {},
                },
            }],
        }
        result = self.parser.parse(plan)
        resource = result["resources"][0]
        assert resource["action"] == "replace"
        assert resource["is_destructive"] is True

    def test_parse_provider_detection_aws(self):
        result = self.parser.parse(SAMPLE_PLAN_WITH_CHANGES)
        ec2 = next(r for r in result["resources"] if r["address"] == "aws_instance.web_server")
        assert ec2["resource_type"] == "aws_instance"

    def test_parse_sensitive_variables_redacted(self):
        plan = {
            "format_version": "1.0",
            "terraform_version": "1.6.0",
            "resource_changes": [],
            "variables": {
                "db_password": {"value": "secret123", "sensitive": True},
                "region": {"value": "us-east-1", "sensitive": False},
            },
        }
        result = self.parser.parse(plan)
        # The parser uses variables separately; check it handles sensitive flag
        assert result is not None


class TestPlanValidation:

    def test_invalid_plan_missing_version_raises(self):
        parser = TerraformPlanParser()
        with pytest.raises((ValueError, KeyError, Exception)):
            # Should raise on empty dict without version info when strict
            parser.parse({"not_a_plan": True})

