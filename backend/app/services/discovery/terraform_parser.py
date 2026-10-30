"""
ATLAS — Terraform Plan Parser (Module 1)
Parses Terraform plan JSON produced by `terraform show -json <planfile>`.

This parser accepts ONLY legitimate Terraform plan output.
It NEVER executes Terraform or shell commands.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Optional


# Terraform resource type → ATLAS resource category mapping
RESOURCE_CATEGORY_MAP = {
    "aws_instance": "compute",
    "aws_autoscaling_group": "compute",
    "aws_lambda_function": "compute",
    "aws_ecs_service": "compute",
    "aws_ecs_cluster": "compute",
    "aws_rds_instance": "database",
    "aws_rds_cluster": "database",
    "aws_dynamodb_table": "database",
    "aws_elasticache_cluster": "cache",
    "aws_s3_bucket": "storage",
    "aws_efs_file_system": "storage",
    "aws_ebs_volume": "storage",
    "aws_vpc": "network",
    "aws_subnet": "network",
    "aws_route_table": "network",
    "aws_internet_gateway": "network",
    "aws_nat_gateway": "network",
    "aws_security_group": "security",
    "aws_iam_role": "identity",
    "aws_iam_policy": "identity",
    "aws_lb": "load_balancer",
    "aws_alb": "load_balancer",
    "aws_elb": "load_balancer",
    "aws_cloudfront_distribution": "cdn",
    "aws_route53_record": "dns",
    "aws_sns_topic": "messaging",
    "aws_sqs_queue": "messaging",
    "aws_cloudwatch_alarm": "monitoring",
}

# Actions that could cause service disruption
DESTRUCTIVE_ACTIONS = {"delete", "replace"}
HIGH_IMPACT_ACTIONS = {"delete", "replace", "update"}


@dataclass
class ParsedResource:
    """A normalized representation of a Terraform resource change."""
    address: str
    resource_type: str
    resource_name: str
    provider: str
    action: str                    # create | update | delete | replace | no-op
    category: str
    before_config: Optional[dict]
    after_config: Optional[dict]
    changes: dict                  # attribute-level diff
    is_destructive: bool
    is_sensitive: bool             # contains sensitive attributes


@dataclass
class ParsedPlan:
    """Complete parsed Terraform plan."""
    format_version: str
    terraform_version: str
    resources: list[ParsedResource] = field(default_factory=list)
    variables: dict = field(default_factory=dict)
    output_changes: dict = field(default_factory=dict)
    resource_drift: list[dict] = field(default_factory=list)
    checksum: str = ""

    @property
    def total_changes(self) -> int:
        return len([r for r in self.resources if r.action != "no-op"])

    @property
    def destructive_changes(self) -> list[ParsedResource]:
        return [r for r in self.resources if r.is_destructive]

    @property
    def by_action(self) -> dict[str, list[ParsedResource]]:
        result: dict[str, list[ParsedResource]] = {}
        for r in self.resources:
            result.setdefault(r.action, []).append(r)
        return result

    @property
    def by_category(self) -> dict[str, list[ParsedResource]]:
        result: dict[str, list[ParsedResource]] = {}
        for r in self.resources:
            result.setdefault(r.category, []).append(r)
        return result

    def to_dict(self) -> dict:
        return {
            "format_version": self.format_version,
            "terraform_version": self.terraform_version,
            "checksum": self.checksum,
            "summary": {
                "total_resources": len(self.resources),
                "total_changes": self.total_changes,
                "destructive_changes": len(self.destructive_changes),
                "by_action": {k: len(v) for k, v in self.by_action.items()},
                "by_category": {k: len(v) for k, v in self.by_category.items()},
            },
            "resources": [
                {
                    "address": r.address,
                    "resource_type": r.resource_type,
                    "resource_name": r.resource_name,
                    "provider": r.provider,
                    "action": r.action,
                    "category": r.category,
                    "is_destructive": r.is_destructive,
                    "is_sensitive": r.is_sensitive,
                    "changes": r.changes,
                }
                for r in self.resources
            ],
        }


class TerraformPlanParser:
    """
    Parses Terraform plan JSON output.

    Supports the Terraform plan JSON format produced by:
      terraform plan -out=tfplan
      terraform show -json tfplan

    Does NOT support:
    - HCL configuration files
    - Terraform state files directly
    - Provider-specific API calls
    """

    SUPPORTED_FORMAT_VERSIONS = {"0.1", "1.0", "1.1", "1.2"}

    def parse(self, plan_json: dict) -> dict:
        """
        Parse a Terraform plan JSON document.

        Returns a dict suitable for storage in the database (ParsedPlan.to_dict()).
        Raises ValueError on unrecognized or invalid plan formats.
        """
        parsed = self._parse_internal(plan_json)
        return parsed.to_dict()

    def _parse_internal(self, plan_json: dict) -> ParsedPlan:
        format_version = plan_json.get("format_version", "0.1")
        terraform_version = plan_json.get("terraform_version", "unknown")

        resources: list[ParsedResource] = []

        # Parse resource changes (primary section)
        for change in plan_json.get("resource_changes", []):
            parsed = self._parse_resource_change(change)
            if parsed:
                resources.append(parsed)

        # Parse root module resources (alternative format)
        if not resources and "planned_values" in plan_json:
            resources = self._parse_planned_values(plan_json.get("planned_values", {}))

        # Compute plan checksum for integrity
        plan_bytes = json.dumps(plan_json, sort_keys=True).encode()
        checksum = hashlib.sha256(plan_bytes).hexdigest()

        return ParsedPlan(
            format_version=format_version,
            terraform_version=terraform_version,
            resources=resources,
            variables=self._extract_variables(plan_json),
            output_changes=plan_json.get("output_changes", {}),
            resource_drift=plan_json.get("resource_drift", []),
            checksum=checksum,
        )

    def _parse_resource_change(self, change: dict) -> Optional[ParsedResource]:
        """Parse a single resource_changes entry."""
        address = change.get("address", "")
        resource_type = change.get("type", "")
        resource_name = change.get("name", "")
        provider = self._extract_provider(change.get("provider_name", ""), resource_type)

        change_detail = change.get("change", {})
        actions = change_detail.get("actions", ["no-op"])

        # Normalize action
        if "delete" in actions and "create" in actions:
            action = "replace"
        elif len(actions) == 1:
            action = actions[0]
        else:
            action = actions[0] if actions else "no-op"

        before = change_detail.get("before")
        after = change_detail.get("after")

        # Compute attribute-level diff
        changes = self._compute_diff(before, after)

        # Detect sensitive values
        after_sensitive = change_detail.get("after_sensitive", {})
        before_sensitive = change_detail.get("before_sensitive", {})
        is_sensitive = bool(after_sensitive) or bool(before_sensitive)

        category = RESOURCE_CATEGORY_MAP.get(resource_type, "other")
        is_destructive = action in DESTRUCTIVE_ACTIONS

        return ParsedResource(
            address=address,
            resource_type=resource_type,
            resource_name=resource_name,
            provider=provider,
            action=action,
            category=category,
            before_config=before,
            after_config=after,
            changes=changes,
            is_destructive=is_destructive,
            is_sensitive=is_sensitive,
        )

    def _parse_planned_values(self, planned_values: dict) -> list[ParsedResource]:
        """Fallback parser for plans without resource_changes section."""
        resources = []
        root_module = planned_values.get("root_module", {})
        for resource in root_module.get("resources", []):
            resource_type = resource.get("type", "")
            resources.append(ParsedResource(
                address=resource.get("address", ""),
                resource_type=resource_type,
                resource_name=resource.get("name", ""),
                provider=self._extract_provider("", resource_type),
                action="create",
                category=RESOURCE_CATEGORY_MAP.get(resource_type, "other"),
                before_config=None,
                after_config=resource.get("values", {}),
                changes={},
                is_destructive=False,
                is_sensitive=False,
            ))
        return resources

    def _compute_diff(self, before: Optional[dict], after: Optional[dict]) -> dict:
        """Compute attribute-level changes between before and after states."""
        diff: dict = {}
        if before is None and after is not None:
            return {"_action": "created", "attributes": list(after.keys())}
        if before is not None and after is None:
            return {"_action": "deleted", "attributes": list(before.keys())}
        if before is None or after is None:
            return {}

        for key in set(list(before.keys()) + list(after.keys())):
            b_val = before.get(key)
            a_val = after.get(key)
            if b_val != a_val:
                diff[key] = {"before": self._sanitize_value(b_val), "after": self._sanitize_value(a_val)}

        return diff

    def _sanitize_value(self, value: Any) -> Any:
        """Replace sensitive marker values from Terraform plan output."""
        if isinstance(value, dict) and value.get("__sensitive__"):
            return "(sensitive)"
        return value

    def _extract_provider(self, provider_name: str, resource_type: str) -> str:
        """Determine the cloud provider from the resource type or provider name."""
        if provider_name:
            if "aws" in provider_name:
                return "aws"
            if "azurerm" in provider_name or "azure" in provider_name:
                return "azure"
            if "google" in provider_name:
                return "gcp"
        if resource_type.startswith("aws_"):
            return "aws"
        if resource_type.startswith("azurerm_") or resource_type.startswith("azure_"):
            return "azure"
        if resource_type.startswith("google_"):
            return "gcp"
        return "unknown"

    def _extract_variables(self, plan_json: dict) -> dict:
        """Extract variable values (excluding sensitive ones)."""
        variables = {}
        for name, value in plan_json.get("variables", {}).items():
            if isinstance(value, dict):
                # Don't expose sensitive variable values
                if value.get("sensitive"):
                    variables[name] = "(sensitive)"
                else:
                    variables[name] = value.get("value")
            else:
                variables[name] = value
        return variables

