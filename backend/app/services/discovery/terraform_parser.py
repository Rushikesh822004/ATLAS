"""
ATLAS — Terraform Plan Parser (Module 1)
Parses Terraform plan JSON produced by `terraform show -json <planfile>`.

This parser accepts ONLY legitimate Terraform plan output.
It NEVER executes Terraform or shell commands (including terraform apply).
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field
from typing import Any

from app.core.config import get_settings

# Terraform resource type → ATLAS resource category mapping
RESOURCE_CATEGORY_MAP = {
    "aws_instance": "compute",
    "aws_autoscaling_group": "compute",
    "aws_launch_template": "compute",
    "aws_lambda_function": "compute",
    "aws_ecs_service": "compute",
    "aws_ecs_cluster": "compute",
    "aws_rds_instance": "database",
    "aws_rds_cluster": "database",
    "aws_db_subnet_group": "database",
    "aws_dynamodb_table": "database",
    "aws_elasticache_cluster": "cache",
    "aws_s3_bucket": "storage",
    "aws_s3_bucket_public_access_block": "security",
    "aws_s3_bucket_server_side_encryption_configuration": "security",
    "aws_efs_file_system": "storage",
    "aws_ebs_volume": "storage",
    "aws_vpc": "network",
    "aws_subnet": "network",
    "aws_route_table": "network",
    "aws_route": "network",
    "aws_route_table_association": "network",
    "aws_internet_gateway": "network",
    "aws_nat_gateway": "network",
    "aws_eip": "network",
    "aws_security_group": "security",
    "aws_iam_role": "identity",
    "aws_iam_policy": "identity",
    "aws_iam_role_policy": "identity",
    "aws_iam_role_policy_attachment": "identity",
    "aws_lb": "load_balancer",
    "aws_alb": "load_balancer",
    "aws_elb": "load_balancer",
    "aws_lb_target_group": "load_balancer",
    "aws_lb_listener": "load_balancer",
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
    action: str                    # create | update | delete | replace | read | no-op
    category: str
    before_config: dict | None
    after_config: dict | None
    changes: dict                  # attribute-level diff
    is_destructive: bool
    is_sensitive: bool             # contains sensitive attributes
    action_reason: str | None = None
    replace_paths: list = field(default_factory=list)
    after_unknown: dict = field(default_factory=dict)
    dependencies: list[dict] = field(default_factory=list)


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
    raw_content_hmac: str = ""
    redacted_checksum: str = ""

    @property
    def total_changes(self) -> int:
        return len([r for r in self.resources if r.action not in ("no-op", "read")])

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
            "raw_content_hmac": self.raw_content_hmac,
            "redacted_checksum": self.redacted_checksum,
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
                    "action_reason": r.action_reason,
                    "replace_paths": r.replace_paths,
                    "category": r.category,
                    "is_destructive": r.is_destructive,
                    "is_sensitive": r.is_sensitive,
                    "before_config": r.before_config,
                    "after_config": r.after_config,
                    "after_unknown": r.after_unknown,
                    "dependencies": r.dependencies,
                    "changes": r.changes,
                }
                for r in self.resources
            ],
            "variables": self.variables,
            "output_changes": self.output_changes,
        }


SENSITIVE_KEY_PATTERNS = (
    "password",
    "secret",
    "private_key",
    "token",
    "credential",
    "auth_token",
    "master_key",
    "api_key",
    "access_key",
    "secret_key",
    "encryption_key",
    "signing_key",
    "ssh_key",
    "privkey",
    "passphrase",
    "cert_private",
)


def _apply_sensitive_mask_tree(value: Any, sensitive_tree: Any) -> Any:
    """Apply Terraform's before_sensitive / after_sensitive boolean masks recursively."""
    if sensitive_tree is True:
        return "(sensitive)"
    if isinstance(value, dict) and isinstance(sensitive_tree, dict):
        result = {}
        for k, v in value.items():
            if k in sensitive_tree:
                result[k] = _apply_sensitive_mask_tree(v, sensitive_tree[k])
            else:
                result[k] = v
        return result
    if isinstance(value, list) and isinstance(sensitive_tree, list):
        out = []
        for idx, item in enumerate(value):
            mask = sensitive_tree[idx] if idx < len(sensitive_tree) else False
            out.append(_apply_sensitive_mask_tree(item, mask))
        return out
    return value


def sanitize_sensitive_data(value: Any, sensitive_tree: Any = None) -> Any:
    """Recursively sanitize sensitive values and keys across configurations, modules, and child_modules."""
    if sensitive_tree is not None:
        value = _apply_sensitive_mask_tree(value, sensitive_tree)

    if isinstance(value, dict):
        if value.get("__sensitive__") is True or value.get("sensitive") is True:
            return "(sensitive)"
        sanitized = {}
        for k, v in value.items():
            lower_k = str(k).lower()
            if any(s in lower_k for s in SENSITIVE_KEY_PATTERNS):
                sanitized[k] = "(sensitive)"
            else:
                sanitized[k] = sanitize_sensitive_data(v)
        return sanitized
    elif isinstance(value, list):
        return [sanitize_sensitive_data(item) for item in value]
    elif isinstance(value, str):
        if value.strip().startswith("-----BEGIN ") and "KEY" in value:
            return "(sensitive)"
        return value
    return value


class TerraformPlanParser:
    """
    Parses Terraform plan JSON output.

    Supports the Terraform plan JSON format produced by:
      terraform plan -out=tfplan
      terraform show -json tfplan
    """

    SUPPORTED_FORMAT_VERSIONS = {"0.1", "0.2", "1.0", "1.1", "1.2"}

    def __init__(self):
        self.settings = get_settings()

    def validate_plan_structure(self, plan_json: Any) -> None:
        """Validate that the uploaded document is valid Terraform plan JSON."""
        if not isinstance(plan_json, dict):
            raise ValueError(
                "Uploaded plan must be a JSON object. Export your plan using `terraform show -json tfplan`."
            )
        if "format_version" not in plan_json and "terraform_version" not in plan_json:
            raise ValueError(
                "Missing 'format_version' or 'terraform_version'. "
                "ATLAS parses JSON generated by `terraform show -json <planfile>`, not raw .tf HCL files."
            )
        if "resource_changes" not in plan_json and "planned_values" not in plan_json:
            raise ValueError(
                "Plan JSON does not contain 'resource_changes' or 'planned_values'. "
                "Ensure you exported a complete Terraform plan with `terraform show -json tfplan`."
            )

    def compute_raw_hmac(self, plan_json: dict) -> str:
        """Compute HMAC-SHA256 over raw plan JSON using ATLAS_IDEMPOTENCY_SECRET."""
        raw_bytes = json.dumps(plan_json, sort_keys=True).encode("utf-8")
        secret = self.settings.ATLAS_IDEMPOTENCY_SECRET.encode("utf-8")
        return hmac.new(secret, raw_bytes, hashlib.sha256).hexdigest()

    def parse(self, plan_json: dict) -> dict:
        """
        Parse a Terraform plan JSON document.
        Returns a dict suitable for storage in the database (ParsedPlan.to_dict()).
        """
        self.validate_plan_structure(plan_json)
        parsed = self._parse_internal(plan_json)
        return parsed.to_dict()

    def _parse_internal(self, plan_json: dict) -> ParsedPlan:
        format_version = str(plan_json.get("format_version", "1.0"))
        terraform_version = str(plan_json.get("terraform_version", "unknown"))

        # Extract configuration-level explicit references & depends_on
        config_deps = self._extract_configuration_dependencies(plan_json.get("configuration", {}))

        resources: list[ParsedResource] = []

        # Parse resource changes (primary section)
        for change in plan_json.get("resource_changes", []):
            parsed = self._parse_resource_change(change)
            if parsed:
                resources.append(parsed)

        # Parse root module resources (alternative / planned_values format)
        if not resources and "planned_values" in plan_json:
            resources = self._parse_planned_values(plan_json.get("planned_values", {}))

        # Populate explicit dependencies from configuration + attribute matching
        self._resolve_explicit_dependencies(resources, config_deps)

        # Compute dual digests
        raw_hmac = self.compute_raw_hmac(plan_json)

        # Sanitize variables and outputs
        variables = self._extract_variables(plan_json)
        output_changes = sanitize_sensitive_data(plan_json.get("output_changes", {}))

        # Compute sanitized plan checksum
        sanitized_dict = {
            "format_version": format_version,
            "terraform_version": terraform_version,
            "variables": variables,
            "output_changes": output_changes,
            "resources": [
                {
                    "address": r.address,
                    "resource_type": r.resource_type,
                    "action": r.action,
                    "before_config": r.before_config,
                    "after_config": r.after_config,
                    "changes": r.changes,
                }
                for r in resources
            ],
        }
        sanitized_bytes = json.dumps(sanitized_dict, sort_keys=True).encode("utf-8")
        redacted_checksum = hashlib.sha256(sanitized_bytes).hexdigest()

        return ParsedPlan(
            format_version=format_version,
            terraform_version=terraform_version,
            resources=resources,
            variables=variables,
            output_changes=output_changes,
            resource_drift=plan_json.get("resource_drift", []),
            checksum=redacted_checksum,
            raw_content_hmac=raw_hmac,
            redacted_checksum=redacted_checksum,
        )

    def _parse_resource_change(self, change: dict) -> ParsedResource | None:
        """Parse a single resource_changes entry."""
        address = change.get("address", "")
        resource_type = change.get("type", "")
        resource_name = change.get("name", "")
        provider = self._extract_provider(change.get("provider_name", ""), resource_type)

        action_reason = change.get("action_reason")
        change_detail = change.get("change", {})
        if not action_reason:
            action_reason = change_detail.get("action_reason")

        replace_paths = change_detail.get("replace_paths", []) or []
        after_unknown = change_detail.get("after_unknown", {}) or {}
        if not isinstance(after_unknown, dict):
            after_unknown = {"__unknown__": bool(after_unknown)}

        actions = change_detail.get("actions", ["no-op"])

        actions_set = set(actions)
        if "delete" in actions_set and "create" in actions_set:
            action = "replace"
        elif "delete" in actions_set:
            action = "delete"
        elif "create" in actions_set:
            action = "create"
        elif "update" in actions_set:
            action = "update"
        elif "read" in actions_set:
            action = "read"
        elif actions:
            action = actions[0]
        else:
            action = "no-op"

        raw_before = change_detail.get("before")
        raw_after = change_detail.get("after")
        before_sensitive = change_detail.get("before_sensitive")
        after_sensitive = change_detail.get("after_sensitive")

        before = sanitize_sensitive_data(raw_before, before_sensitive)
        after = sanitize_sensitive_data(raw_after, after_sensitive)

        # Compute attribute-level diff using sanitized dicts
        changes = self._compute_diff(before, after)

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
            action_reason=action_reason,
            replace_paths=replace_paths,
            after_unknown=after_unknown,
        )

    def _parse_planned_values(self, planned_values: dict) -> list[ParsedResource]:
        """Fallback parser for plans without resource_changes section, walking modules recursively."""
        resources = []
        root_module = planned_values.get("root_module", {})

        def walk_module(mod: dict):
            for resource in mod.get("resources", []):
                resource_type = resource.get("type", "")
                vals = sanitize_sensitive_data(resource.get("values", {}), resource.get("sensitive_values"))
                resources.append(ParsedResource(
                    address=resource.get("address", ""),
                    resource_type=resource_type,
                    resource_name=resource.get("name", ""),
                    provider=self._extract_provider(resource.get("provider_name", ""), resource_type),
                    action="create",
                    category=RESOURCE_CATEGORY_MAP.get(resource_type, "other"),
                    before_config=None,
                    after_config=vals,
                    changes={"_action": "created", "attributes": list(vals.keys()) if isinstance(vals, dict) else []},
                    is_destructive=False,
                    is_sensitive=bool(resource.get("sensitive_values")),
                ))
            for child in mod.get("child_modules", []):
                walk_module(child)

        walk_module(root_module)
        return resources

    def _extract_configuration_dependencies(self, configuration: dict) -> dict[str, list[dict]]:
        """
        Parse explicit references and `depends_on` from Terraform plan `configuration.root_module`.
        Returns mapping: source_address -> list of {"target": addr, "source": "terraform_expression" | "depends_on", "attribute": str}
        """
        deps_by_addr: dict[str, list[dict]] = {}
        if not isinstance(configuration, dict):
            return deps_by_addr

        def collect_expr_refs(expr: Any, attr_path: str, prefix: str, out: list[dict]):
            if isinstance(expr, dict):
                refs = expr.get("references", [])
                if isinstance(refs, list):
                    for ref in refs:
                        if isinstance(ref, str) and "." in ref:
                            parts = ref.split(".")
                            if len(parts) >= 2 and not ref.startswith(("var.", "local.", "path.", "data.", "each.", "count.")):
                                base_addr = f"{parts[0]}.{parts[1]}"
                                target = f"{prefix}.{base_addr}" if prefix else base_addr
                                out.append({"target": target, "source": "terraform_expression", "attribute": attr_path})
                for k, v in expr.items():
                    if k != "references":
                        collect_expr_refs(v, attr_path, prefix, out)
            elif isinstance(expr, list):
                for item in expr:
                    collect_expr_refs(item, attr_path, prefix, out)

        def walk_config_module(mod: dict, prefix: str = ""):
            if not isinstance(mod, dict):
                return
            for res in mod.get("resources", []):
                raw_addr = res.get("address", "")
                full_addr = f"{prefix}.{raw_addr}" if prefix and not raw_addr.startswith("module.") else raw_addr
                if not full_addr:
                    continue
                found: list[dict] = []
                for dep_ref in res.get("depends_on", []) or []:
                    if isinstance(dep_ref, str):
                        target = f"{prefix}.{dep_ref}" if prefix and not dep_ref.startswith("module.") else dep_ref
                        found.append({"target": target, "source": "depends_on", "attribute": "depends_on"})
                expressions = res.get("expressions", {}) or {}
                if isinstance(expressions, dict):
                    for attr_name, expr_val in expressions.items():
                        collect_expr_refs(expr_val, attr_name, prefix, found)
                if found:
                    deps_by_addr[full_addr] = found

            module_calls = mod.get("module_calls", {}) or {}
            if isinstance(module_calls, dict):
                for call_name, call_obj in module_calls.items():
                    child_mod = call_obj.get("module", {})
                    child_prefix = f"{prefix}.module.{call_name}" if prefix else f"module.{call_name}"
                    walk_config_module(child_mod, child_prefix)

        walk_config_module(configuration.get("root_module", {}))
        return deps_by_addr

    def _resolve_explicit_dependencies(
        self,
        resources: list[ParsedResource],
        config_deps: dict[str, list[dict]],
    ) -> None:
        """
        Resolve explicit dependencies per resource from Terraform configuration expressions
        and direct resource attribute ID/name matches (e.g., vpc_id, subnet_id, bucket, role).
        """
        addr_set = {r.address for r in resources}
        identifier_index: dict[str, str] = {}
        for r in resources:
            cfg = r.after_config or r.before_config or {}
            if not isinstance(cfg, dict):
                continue
            for key in ("id", "arn", "name", "bucket", "identifier", "vpc_id"):
                val = cfg.get(key)
                if isinstance(val, str) and val and val != "(sensitive)":
                    if key == "vpc_id" and r.resource_type != "aws_vpc":
                        continue
                    identifier_index[val] = r.address

        ref_attrs = (
            "vpc_id",
            "subnet_id",
            "subnet_ids",
            "subnets",
            "vpc_security_group_ids",
            "security_groups",
            "route_table_id",
            "gateway_id",
            "nat_gateway_id",
            "db_subnet_group_name",
            "iam_instance_profile",
            "role",
            "bucket",
            "load_balancers",
            "target_group_arns",
            "target_group_arn",
            "lb_arn",
            "kms_key_id",
        )

        for r in resources:
            seen_targets: set[str] = set()
            resolved: list[dict] = []

            for item in config_deps.get(r.address, []):
                tgt = item["target"]
                if tgt in addr_set and tgt != r.address and tgt not in seen_targets:
                    seen_targets.add(tgt)
                    resolved.append(item)

            cfg = r.after_config or r.before_config or {}
            if isinstance(cfg, dict):
                for attr in ref_attrs:
                    val = cfg.get(attr)
                    candidates = val if isinstance(val, list) else [val]
                    for c in candidates:
                        if isinstance(c, str) and c in identifier_index:
                            tgt = identifier_index[c]
                            if tgt != r.address and tgt not in seen_targets:
                                seen_targets.add(tgt)
                                resolved.append({
                                    "target": tgt,
                                    "source": "attribute_reference",
                                    "attribute": attr,
                                })

            r.dependencies = resolved

    def _compute_diff(self, before: dict | None, after: dict | None) -> dict:
        """Compute attribute-level changes between sanitized before and after states."""
        if before is None and after is not None:
            return {"_action": "created", "attributes": list(after.keys())}
        if before is not None and after is None:
            return {"_action": "deleted", "attributes": list(before.keys())}
        if before is None or after is None:
            return {}

        diff: dict = {}
        for key in set(list(before.keys()) + list(after.keys())):
            b_val = before.get(key)
            a_val = after.get(key)
            if b_val != a_val:
                lower_k = str(key).lower()
                if any(s in lower_k for s in SENSITIVE_KEY_PATTERNS):
                    diff[key] = {"before": "(sensitive)", "after": "(sensitive)"}
                else:
                    diff[key] = {"before": b_val, "after": a_val}

        return diff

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
                if value.get("sensitive"):
                    variables[name] = "(sensitive)"
                else:
                    variables[name] = sanitize_sensitive_data(value.get("value"))
            else:
                variables[name] = sanitize_sensitive_data(value)
        return variables
