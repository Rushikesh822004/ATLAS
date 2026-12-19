"""
ATLAS — Built-in Realistic Terraform Demonstration Scenarios (Phase 6)
Provides 5 self-contained, reproducible Terraform plan JSON scenarios (A–E)
requiring ZERO AWS credentials and ZERO Terraform installation.
"""
from __future__ import annotations

from typing import Any


def _base_topology_noops() -> list[dict[str, Any]]:
    """Realistic AWS production baseline (VPC, Subnets, IGW, Route Table, ALB, SGs, EC2, RDS, S3, IAM)."""
    return [
        {
            "address": "aws_vpc.main",
            "type": "aws_vpc",
            "name": "main",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["no-op"],
                "before": {"id": "vpc-prod-001", "cidr_block": "10.0.0.0/16", "enable_dns_hostnames": True},
                "after": {"id": "vpc-prod-001", "cidr_block": "10.0.0.0/16", "enable_dns_hostnames": True},
            },
        },
        {
            "address": "aws_internet_gateway.igw",
            "type": "aws_internet_gateway",
            "name": "igw",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["no-op"],
                "before": {"id": "igw-prod-001", "vpc_id": "vpc-prod-001"},
                "after": {"id": "igw-prod-001", "vpc_id": "vpc-prod-001"},
            },
        },
        {
            "address": "aws_subnet.public_a",
            "type": "aws_subnet",
            "name": "public_a",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["no-op"],
                "before": {"id": "subnet-pub-a", "vpc_id": "vpc-prod-001", "cidr_block": "10.0.1.0/24", "availability_zone": "us-east-1a"},
                "after": {"id": "subnet-pub-a", "vpc_id": "vpc-prod-001", "cidr_block": "10.0.1.0/24", "availability_zone": "us-east-1a"},
            },
        },
        {
            "address": "aws_subnet.private_a",
            "type": "aws_subnet",
            "name": "private_a",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["no-op"],
                "before": {"id": "subnet-priv-a", "vpc_id": "vpc-prod-001", "cidr_block": "10.0.2.0/24", "availability_zone": "us-east-1a"},
                "after": {"id": "subnet-priv-a", "vpc_id": "vpc-prod-001", "cidr_block": "10.0.2.0/24", "availability_zone": "us-east-1a"},
            },
        },
        {
            "address": "aws_route_table.public_rt",
            "type": "aws_route_table",
            "name": "public_rt",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["no-op"],
                "before": {"id": "rtb-pub-001", "vpc_id": "vpc-prod-001", "gateway_id": "igw-prod-001"},
                "after": {"id": "rtb-pub-001", "vpc_id": "vpc-prod-001", "gateway_id": "igw-prod-001"},
            },
        },
        {
            "address": "aws_security_group.alb_sg",
            "type": "aws_security_group",
            "name": "alb_sg",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["no-op"],
                "before": {
                    "id": "sg-alb-001",
                    "name": "alb-sg",
                    "vpc_id": "vpc-prod-001",
                    "ingress": [{"from_port": 443, "to_port": 443, "protocol": "tcp", "cidr_blocks": ["10.0.0.0/16"]}],
                },
                "after": {
                    "id": "sg-alb-001",
                    "name": "alb-sg",
                    "vpc_id": "vpc-prod-001",
                    "ingress": [{"from_port": 443, "to_port": 443, "protocol": "tcp", "cidr_blocks": ["10.0.0.0/16"]}],
                },
            },
        },
        {
            "address": "aws_lb.web_alb",
            "type": "aws_lb",
            "name": "web_alb",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["no-op"],
                "before": {"id": "alb-web-001", "name": "web-alb", "subnet_ids": ["subnet-pub-a"], "security_groups": ["sg-alb-001"]},
                "after": {"id": "alb-web-001", "name": "web-alb", "subnet_ids": ["subnet-pub-a"], "security_groups": ["sg-alb-001"]},
            },
        },
        {
            "address": "aws_iam_role.app_role",
            "type": "aws_iam_role",
            "name": "app_role",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["no-op"],
                "before": {"id": "role-app-001", "name": "atlas-app-role"},
                "after": {"id": "role-app-001", "name": "atlas-app-role"},
            },
        },
        {
            "address": "aws_s3_bucket.app_artifacts",
            "type": "aws_s3_bucket",
            "name": "app_artifacts",
            "provider_name": "registry.terraform.io/hashicorp/aws",
            "change": {
                "actions": ["no-op"],
                "before": {"id": "atlas-app-artifacts", "bucket": "atlas-app-artifacts", "acl": "private"},
                "after": {"id": "atlas-app-artifacts", "bucket": "atlas-app-artifacts", "acl": "private"},
            },
        },
    ]


def _scenario_plan(changes: list[dict[str, Any]], config_resources: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    changed_addrs = {c.get("address") for c in changes}
    base_noops = [b for b in _base_topology_noops() if b.get("address") not in changed_addrs]
    return {
        "format_version": "1.0",
        "terraform_version": "1.6.4",
        "variables": {
            "environment": {"value": "production"},
            "region": {"value": "us-east-1"},
        },
        "resource_changes": base_noops + changes,
        "configuration": {
            "root_module": {
                "resources": config_resources or [
                    {
                        "address": "aws_instance.api_node",
                        "expressions": {
                            "subnet_id": {"references": ["aws_subnet.private_a.id"]},
                            "vpc_security_group_ids": {"references": ["aws_security_group.alb_sg.id"]},
                        },
                        "depends_on": ["aws_rds_instance.primary_db"],
                    },
                    {
                        "address": "aws_rds_instance.primary_db",
                        "expressions": {
                            "subnet_id": {"references": ["aws_subnet.private_a.id"]},
                        },
                    },
                ]
            }
        },
    }


DEMO_SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "scenario-a",
        "code": "Scenario A",
        "title": "Scenario A — Safe Tagging & Monitoring Update",
        "category": "Safe Change",
        "summary": "Updates EC2 detailed monitoring & encryption-compliant EBS tags without touching databases or exposing security groups.",
        "expected_risk": "LOW / INFO",
        "what_changed": "Enables CloudWatch detailed monitoring on aws_instance.api_node and creates an encrypted 20 GB gp3 EBS volume.",
        "terraform_plan": _scenario_plan(
            changes=[
                {
                    "address": "aws_rds_instance.primary_db",
                    "type": "aws_rds_instance",
                    "name": "primary_db",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["no-op"],
                        "before": {"id": "db-prod-01", "instance_class": "db.m5.large", "multi_az": True, "storage_encrypted": True, "subnet_id": "subnet-priv-a"},
                        "after": {"id": "db-prod-01", "instance_class": "db.m5.large", "multi_az": True, "storage_encrypted": True, "subnet_id": "subnet-priv-a"},
                    },
                },
                {
                    "address": "aws_instance.api_node",
                    "type": "aws_instance",
                    "name": "api_node",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["update"],
                        "before": {"id": "i-api-001", "instance_type": "t3.medium", "monitoring": False, "subnet_id": "subnet-priv-a", "tags": {"Env": "prod"}},
                        "after": {"id": "i-api-001", "instance_type": "t3.medium", "monitoring": True, "subnet_id": "subnet-priv-a", "tags": {"Env": "prod", "Monitoring": "detailed"}},
                    },
                },
                {
                    "address": "aws_ebs_volume.app_logs",
                    "type": "aws_ebs_volume",
                    "name": "app_logs",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["create"],
                        "before": None,
                        "after": {"type": "gp3", "size": 20, "encrypted": True, "availability_zone": "us-east-1a"},
                    },
                },
            ]
        ),
    },
    {
        "id": "scenario-b",
        "code": "Scenario B",
        "title": "Scenario B — Dangerous Primary Database Replacement",
        "category": "Data Durability & Dependency Risk",
        "summary": "Replaces the production PostgreSQL RDS instance that the API nodes depend on, risking data loss and cascading outage.",
        "expected_risk": "CRITICAL",
        "what_changed": "Destroys and recreates aws_rds_instance.primary_db (db.m5.large -> db.r5.large) due to immutable parameter changes.",
        "terraform_plan": _scenario_plan(
            changes=[
                {
                    "address": "aws_rds_instance.primary_db",
                    "type": "aws_rds_instance",
                    "name": "primary_db",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "action_reason": "replace_because_cannot_update",
                    "change": {
                        "actions": ["delete", "create"],
                        "before": {"id": "db-prod-01", "identifier": "prod-postgres", "instance_class": "db.m5.large", "multi_az": True, "storage_encrypted": True, "skip_final_snapshot": True, "subnet_id": "subnet-priv-a"},
                        "after": {"id": "db-prod-02", "identifier": "prod-postgres-v2", "instance_class": "db.r5.large", "multi_az": True, "storage_encrypted": True, "subnet_id": "subnet-priv-a"},
                        "replace_paths": [["identifier"]],
                    },
                },
                {
                    "address": "aws_instance.api_node",
                    "type": "aws_instance",
                    "name": "api_node",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["no-op"],
                        "before": {"id": "i-api-001", "instance_type": "t3.large", "subnet_id": "subnet-priv-a"},
                        "after": {"id": "i-api-001", "instance_type": "t3.large", "subnet_id": "subnet-priv-a"},
                    },
                },
            ]
        ),
    },
    {
        "id": "scenario-c",
        "code": "Scenario C",
        "title": "Scenario C — Public Security Group & Storage Exposure",
        "category": "Security Posture Breach",
        "summary": "Opens SSH (port 22) and PostgreSQL (port 5432) to 0.0.0.0/0, configures a wildcard IAM policy, and exposes an S3 bucket.",
        "expected_risk": "CRITICAL",
        "what_changed": "Creates aws_security_group.exposed_ssh_sg with 0.0.0.0/0 on port 22 & 5432, adds wildcard IAM policy, and creates public-read S3 bucket.",
        "terraform_plan": _scenario_plan(
            changes=[
                {
                    "address": "aws_security_group.exposed_ssh_sg",
                    "type": "aws_security_group",
                    "name": "exposed_ssh_sg",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["create"],
                        "before": None,
                        "after": {
                            "name": "exposed-admin-sg",
                            "vpc_id": "vpc-prod-001",
                            "ingress": [
                                {"from_port": 22, "to_port": 22, "protocol": "tcp", "cidr_blocks": ["0.0.0.0/0"]},
                                {"from_port": 5432, "to_port": 5432, "protocol": "tcp", "cidr_blocks": ["0.0.0.0/0"]},
                            ],
                        },
                    },
                },
                {
                    "address": "aws_iam_policy.overpermissive_admin",
                    "type": "aws_iam_policy",
                    "name": "overpermissive_admin",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["create"],
                        "before": None,
                        "after": {
                            "name": "overpermissive-policy",
                            "policy": '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"*","Resource":"*"}]}',
                        },
                    },
                },
                {
                    "address": "aws_s3_bucket.public_exports",
                    "type": "aws_s3_bucket",
                    "name": "public_exports",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["create"],
                        "before": None,
                        "after": {"bucket": "atlas-public-exports", "acl": "public-read"},
                    },
                },
            ]
        ),
    },
    {
        "id": "scenario-d",
        "code": "Scenario D",
        "title": "Scenario D — Availability Risk (Single Point of Failure Removal)",
        "category": "High Availability Risk",
        "summary": "Deletes the Application Load Balancer and downgrades RDS to Single-AZ, leaving downstream compute unreachable.",
        "expected_risk": "CRITICAL",
        "what_changed": "Deletes aws_lb.web_alb and disables multi_az on aws_rds_instance.primary_db.",
        "terraform_plan": _scenario_plan(
            changes=[
                {
                    "address": "aws_lb.web_alb",
                    "type": "aws_lb",
                    "name": "web_alb",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["delete"],
                        "before": {"id": "alb-web-001", "name": "web-alb", "subnet_ids": ["subnet-pub-a"]},
                        "after": None,
                    },
                },
                {
                    "address": "aws_rds_instance.primary_db",
                    "type": "aws_rds_instance",
                    "name": "primary_db",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["update"],
                        "before": {"id": "db-prod-01", "instance_class": "db.m5.large", "multi_az": True, "storage_encrypted": True, "subnet_id": "subnet-priv-a"},
                        "after": {"id": "db-prod-01", "instance_class": "db.m5.large", "multi_az": False, "storage_encrypted": True, "subnet_id": "subnet-priv-a"},
                    },
                },
                {
                    "address": "aws_instance.api_node",
                    "type": "aws_instance",
                    "name": "api_node",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["no-op"],
                        "before": {"id": "i-api-001", "instance_type": "t3.medium", "subnet_id": "subnet-priv-a"},
                        "after": {"id": "i-api-001", "instance_type": "t3.medium", "subnet_id": "subnet-priv-a"},
                    },
                },
            ],
            config_resources=[
                {
                    "address": "aws_instance.api_node",
                    "expressions": {
                        "subnet_id": {"references": ["aws_subnet.private_a.id"]},
                        "load_balancers": {"references": ["aws_lb.web_alb.id"]},
                    },
                },
                {
                    "address": "aws_rds_instance.primary_db",
                    "expressions": {"subnet_id": {"references": ["aws_subnet.private_a.id"]}},
                },
            ],
        ),
    },
    {
        "id": "scenario-e",
        "code": "Scenario E",
        "title": "Scenario E — High Compute & Database Cost Expansion",
        "category": "Financial Impact",
        "summary": "Provisions 3x r6i.xlarge compute nodes, a 1000 GB io2 EBS volume, and Multi-AZ db.m5.xlarge (+$950+/mo spike alert).",
        "expected_risk": "HIGH",
        "what_changed": "Adds 3x r6i.xlarge EC2 nodes, creates 1 TB io2 storage, and scales RDS to db.m5.xlarge Multi-AZ.",
        "terraform_plan": _scenario_plan(
            changes=[
                {
                    "address": "aws_instance.analytics_worker_1",
                    "type": "aws_instance",
                    "name": "analytics_worker_1",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {"actions": ["create"], "before": None, "after": {"instance_type": "r6i.xlarge", "monitoring": True, "subnet_id": "subnet-priv-a"}},
                },
                {
                    "address": "aws_instance.analytics_worker_2",
                    "type": "aws_instance",
                    "name": "analytics_worker_2",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {"actions": ["create"], "before": None, "after": {"instance_type": "r6i.xlarge", "monitoring": True, "subnet_id": "subnet-priv-a"}},
                },
                {
                    "address": "aws_instance.analytics_worker_3",
                    "type": "aws_instance",
                    "name": "analytics_worker_3",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {"actions": ["create"], "before": None, "after": {"instance_type": "r6i.xlarge", "monitoring": True, "subnet_id": "subnet-priv-a"}},
                },
                {
                    "address": "aws_ebs_volume.high_iops_pool",
                    "type": "aws_ebs_volume",
                    "name": "high_iops_pool",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {"actions": ["create"], "before": None, "after": {"type": "io2", "size": 1000, "encrypted": True}},
                },
                {
                    "address": "aws_rds_instance.primary_db",
                    "type": "aws_rds_instance",
                    "name": "primary_db",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "change": {
                        "actions": ["update"],
                        "before": {"id": "db-prod-01", "instance_class": "db.m5.large", "multi_az": False, "storage_encrypted": True},
                        "after": {"id": "db-prod-01", "instance_class": "db.m5.xlarge", "multi_az": True, "storage_encrypted": True},
                    },
                },
            ]
        ),
    },
]
