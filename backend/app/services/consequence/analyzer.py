"""
ATLAS — Consequence Analysis Engine (Module 3 & Module 9 Rules)
Analyzes a parsed Terraform change and produces evidence-backed risk, security,
and resilience debt findings linked directly to dependency graph blast radius & cost estimates.

Architecture principles:
- Every finding has category, severity, evidence, confidence, and recommended action.
- Findings are deterministic and rule-based — no AI hallucination.
- Evaluates: High Availability, Data Durability, Security Posture, Financial Impact,
  Dependency Impact, and Resilience Impact.
- Standardized Risk Scoring:
  CRITICAL >= 60, HIGH >= 30, MEDIUM >= 15, LOW >= 5, INFO < 5
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.policy import get_active_policy
from app.models import (
    ChangeAssessment,
    ChangeRequest,
    DebtStatus,
    ResilienceDebt,
    RiskFinding,
    RiskLevel,
    SecurityFinding,
    Severity,
    TenantPlatformSetting,
)
from app.services.cost.cost_engine import CostIntelligenceEngine
from app.services.graph.dependency_graph import DependencyGraphEngine

logger = get_logger(__name__)


# Standardized Risk scoring weights
SEVERITY_SCORES = {
    Severity.CRITICAL: 60,
    Severity.HIGH: 30,
    Severity.MEDIUM: 15,
    Severity.LOW: 5,
    Severity.INFO: 0,
}

RISK_THRESHOLDS = get_active_policy().thresholds_dict


def score_to_level(score: float) -> RiskLevel:
    return RiskLevel(get_active_policy().score_to_level_name(score))


def _get_effective_after(resource: dict, key: str) -> Any:
    """Safely obtain the proposed attribute value from after_config or changes diff."""
    after_cfg = resource.get("after_config") or {}
    if isinstance(after_cfg, dict) and key in after_cfg:
        return after_cfg.get(key)
    changes = resource.get("changes") or {}
    if isinstance(changes.get(key), dict):
        return changes[key].get("after")
    return None


def _get_effective_before(resource: dict, key: str) -> Any:
    before_cfg = resource.get("before_config") or {}
    if isinstance(before_cfg, dict) and key in before_cfg:
        return before_cfg.get(key)
    changes = resource.get("changes") or {}
    if isinstance(changes.get(key), dict):
        return changes[key].get("before")
    return None


def _parse_iam_policy_doc(raw_policy: Any) -> dict | None:
    if isinstance(raw_policy, dict):
        return raw_policy
    if isinstance(raw_policy, str) and raw_policy.strip().startswith("{"):
        try:
            return json.loads(raw_policy)
        except Exception:
            return None
    return None


class ConsequenceAnalyzer:
    """
    Analyzes change requests and produces:
    - ChangeAssessment with risk score, dependency graph, and blast radius
    - RiskFinding records across all 6 consequence categories
    - SecurityFinding records with evidence (`SEC-001` through `SEC-005`)
    - ResilienceDebt records for architectural weaknesses
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.graph_engine = DependencyGraphEngine()
        self.cost_engine = CostIntelligenceEngine()

    async def analyze(self, change: ChangeRequest) -> ChangeAssessment:
        """
        Run full consequence analysis for a change request.
        Persists all findings to the database.
        """
        parsed = change.parsed_changes or {}
        resources = parsed.get("resources", [])

        logger.info(
            "consequence_analysis_start",
            change_id=str(change.id),
            resource_count=len(resources),
        )

        # ── 1. Build dependency graph & blast radius (Module 02) ──────────────
        graph_data, blast_radius = self.graph_engine.build_from_parsed_resources(resources)

        # ── 2. Run pre-deployment cost analysis (Module 08) ───────────────────
        plan_region = None
        variables = parsed.get("variables")
        if isinstance(variables, dict):
            reg_var = variables.get("region")
            if isinstance(reg_var, dict) and isinstance(reg_var.get("value"), str) and reg_var["value"].strip():
                plan_region = reg_var["value"].strip().lower()

        tenant_region = None
        tenant_id = getattr(change, "tenant_id", None)
        if tenant_id and self.db is not None:
            setting_row = (
                await self.db.execute(
                    select(TenantPlatformSetting).where(TenantPlatformSetting.tenant_id == tenant_id)
                )
            ).scalar_one_or_none()
            if setting_row and setting_row.default_region:
                tenant_region = setting_row.default_region.strip().lower()

        effective_region = plan_region or tenant_region or get_settings().AWS_DEFAULT_REGION or "us-east-1"
        cost_report = self.cost_engine.analyze_plan_cost(resources, region=effective_region)

        # ── 3. Run deterministic per-resource & cross-resource checks ─────────
        risk_findings: list[dict] = []
        security_findings: list[dict] = []
        debt_items: list[dict] = []

        # Track helper S3 resources across the whole plan by explicit bucket name AND Terraform dependency target address
        s3_encryption_configs: set[str] = set()
        s3_public_blocks: dict[str, dict[str, Any]] = {}
        for r in resources:
            if r.get("action") == "delete":
                continue
            rt = r.get("resource_type")
            ac = r.get("after_config") if isinstance(r.get("after_config"), dict) else {}
            dep_targets = [
                dep.get("target")
                for dep in (r.get("dependencies") or [])
                if isinstance(dep, dict) and isinstance(dep.get("target"), str)
            ]
            if rt == "aws_s3_bucket_server_side_encryption_configuration":
                if ac.get("bucket"):
                    s3_encryption_configs.add(str(ac["bucket"]))
                for tgt in dep_targets:
                    s3_encryption_configs.add(tgt)
            elif rt == "aws_s3_bucket_public_access_block":
                if ac.get("bucket"):
                    s3_public_blocks[str(ac["bucket"])] = ac
                for tgt in dep_targets:
                    s3_public_blocks[tgt] = ac

        for resource in resources:
            findings = self._analyze_resource(
                resource=resource,
                graph_data=graph_data,
                blast_radius=blast_radius,
                s3_encryption_configs=s3_encryption_configs,
                s3_public_blocks=s3_public_blocks,
            )
            risk_findings.extend(findings.get("risk", []))
            security_findings.extend(findings.get("security", []))
            debt_items.extend(findings.get("debt", []))

        # Plan-level, Dependency Impact, and Financial Impact checks
        plan_findings = self._analyze_plan(parsed, graph_data, blast_radius, cost_report)
        risk_findings.extend(plan_findings.get("risk", []))
        security_findings.extend(plan_findings.get("security", []))

        # Deduplicate security findings by (check_id, affected_resources) BEFORE scoring/mirroring
        rank_map = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
        dedup_map: dict[tuple[str, tuple[str, ...]], dict] = {}
        for sf in security_findings:
            res_tuple = tuple(sorted(sf.get("affected_resources", []) or []))
            key = (str(sf.get("check_id", "")), res_tuple)
            ev = dict(sf.get("evidence", {}) or {})
            ev.setdefault("detection_source", "terraform_plan")
            ev.setdefault("confidence", sf.get("confidence", 0.9))
            ev.setdefault("potential_impact", sf.get("description", ""))
            sf["evidence"] = ev
            if key not in dedup_map:
                dedup_map[key] = sf
            else:
                existing = dedup_map[key]
                existing_ev = existing["evidence"]
                ports = []
                for src_ev in (existing_ev, ev):
                    p = src_ev.get("port")
                    if p and str(p) not in ports:
                        ports.append(str(p))
                if len(ports) > 1:
                    existing_ev["port"] = ", ".join(ports)
                if rank_map.get(sf["severity"], 0) > rank_map.get(existing["severity"], 0):
                    existing["severity"] = sf["severity"]
        security_findings = list(dedup_map.values())

        # Mirror every SecurityFinding into risk_findings under 'security_posture' so assessments and Passports stay consistent
        for sf in security_findings:
            ev = dict(sf.get("evidence", {}) or {})
            conf = float(ev.get("confidence", sf.get("confidence", 0.9)))
            risk_findings.append({
                "category": "security_posture",
                "severity": sf["severity"],
                "title": f"[{sf['check_id']}] {sf['title']}",
                "description": sf["description"],
                "evidence": ev,
                "affected_resources": sf.get("affected_resources", []),
                "confidence": conf,
                "recommended_action": sf["remediation"],
            })

        # ── 4. Calculate capped risk score & standardized level ───────────────
        raw_score = sum(SEVERITY_SCORES.get(Severity(f["severity"]), 0) for f in risk_findings)
        risk_score = min(float(raw_score), 100.0)
        risk_level = score_to_level(risk_score)

        # ── 5. Build assessment summary ───────────────────────────────────────
        summary = {
            "total_resources_changed": parsed.get("summary", {}).get("total_changes", 0),
            "destructive_changes": parsed.get("summary", {}).get("destructive_changes", 0),
            "risk_score": risk_score,
            "risk_level": risk_level.value,
            "thresholds": RISK_THRESHOLDS,
            "finding_counts": {
                "critical": sum(1 for f in risk_findings if f["severity"] == "critical"),
                "high": sum(1 for f in risk_findings if f["severity"] == "high"),
                "medium": sum(1 for f in risk_findings if f["severity"] == "medium"),
                "low": sum(1 for f in risk_findings if f["severity"] == "low"),
            },
            "security_finding_count": len(security_findings),
            "resilience_debt_count": len(debt_items),
            "estimated_monthly_delta_usd": cost_report.monthly_net_delta,
            "analysis_method": "deterministic_rule_based",
            "analysis_note": (
                "All findings are derived deterministically from the parsed Terraform plan, "
                "dependency graph blast radius, and reference cost catalog. Rules are explainable "
                "and do not replace a full enterprise cloud security scanner."
            ),
        }

        # ── 6. Persist assessment & child records ─────────────────────────────
        assessment = ChangeAssessment(
            change_request_id=change.id,
            dependency_graph=graph_data,
            blast_radius=blast_radius,
            risk_score=risk_score,
            risk_level=risk_level,
            summary=summary,
            assessed_at=datetime.now(UTC),
        )
        self.db.add(assessment)
        await self.db.flush()

        for f in risk_findings:
            self.db.add(RiskFinding(
                assessment_id=assessment.id,
                category=f["category"],
                severity=Severity(f["severity"]),
                title=f["title"],
                description=f["description"],
                evidence=f.get("evidence", {}),
                affected_resources=f.get("affected_resources", []),
                confidence=f.get("confidence", 0.7),
                recommended_action=f["recommended_action"],
            ))

        for sf in security_findings:
            self.db.add(SecurityFinding(
                tenant_id=change.tenant_id,
                change_request_id=change.id,
                check_id=sf["check_id"],
                title=sf["title"],
                description=sf["description"],
                severity=Severity(sf["severity"]),
                affected_resources=sf.get("affected_resources", []),
                evidence=sf.get("evidence", {}),
                remediation=sf["remediation"],
            ))

        for di in debt_items:
            self.db.add(ResilienceDebt(
                tenant_id=change.tenant_id,
                change_request_id=change.id,
                title=di["title"],
                description=di["description"],
                severity=Severity(di["severity"]),
                evidence=di.get("evidence", {}),
                affected_resources=di.get("affected_resources", []),
                suggested_remediation=di["suggested_remediation"],
                status=DebtStatus.OPEN,
            ))

        await self.db.commit()

        logger.info(
            "consequence_analysis_complete",
            change_id=str(change.id),
            risk_score=risk_score,
            risk_level=risk_level.value,
            findings=len(risk_findings),
            security_findings=len(security_findings),
        )

        return assessment

    def _analyze_resource(
        self,
        resource: dict,
        graph_data: dict,
        blast_radius: dict,
        s3_encryption_configs: set,
        s3_public_blocks: dict,
    ) -> dict:
        """Run deterministic per-resource checks across availability, durability, security, and debt."""
        risk: list[dict] = []
        security: list[dict] = []
        debt: list[dict] = []

        action = resource.get("action", "no-op")
        resource_type = resource.get("resource_type", "")
        address = resource.get("address", "")

        spof_list = set(graph_data.get("single_points_of_failure", []))
        res_blast = blast_radius.get(address, {})
        total_affected = res_blast.get("total_affected", 0)
        direct_deps = res_blast.get("direct_dependents", [])

        # ── 1. High Availability & Dependency Impact on Destructive Changes ───
        if action in ("delete", "replace"):
            impacted = [address] + res_blast.get("affected_resources", [])[:10]
            sev = "high" if total_affected == 0 else "critical"
            risk.append({
                "category": "high_availability",
                "severity": sev,
                "title": f"Destructive {action} planned for {address}",
                "description": (
                    f"Resource '{address}' ({resource_type}) will be {action}d. "
                    + (
                        f"Dependency graph shows {total_affected} dependent resource(s) may lose connectivity or fail."
                        if total_affected > 0
                        else "This causes temporary unavailability for this resource during the transition."
                    )
                ),
                "evidence": {
                    "action": action,
                    "resource_type": resource_type,
                    "address": address,
                    "direct_dependents": direct_deps,
                    "blast_radius_count": total_affected,
                    "is_spof": address in spof_list,
                    "why_it_matters": "Replacing or deleting live resources disrupts active traffic unless a standby exists.",
                },
                "affected_resources": impacted,
                "confidence": 0.95,
                "recommended_action": (
                    "Verify fallback capacity or blue/green routing, test backups, and apply within an approved maintenance window."
                ),
            })

            if address in spof_list and total_affected > 0:
                debt.append({
                    "title": f"Single Point of Failure impacted: {address}",
                    "description": f"Topological articulation point '{address}' is scheduled for {action} with {total_affected} dependent resource(s).",
                    "severity": "high",
                    "affected_resources": [address] + direct_deps,
                    "suggested_remediation": "Introduce Multi-AZ or redundant failover paths before applying destructive edits.",
                    "evidence": {"direct_dependents": direct_deps, "blast_radius": total_affected},
                })

        # ── 2. Database Checks (Data Durability + High Availability) ──────────
        if resource_type in ("aws_rds_instance", "aws_rds_cluster", "aws_dynamodb_table"):
            if action in ("delete", "replace"):
                skip_final = _get_effective_before(resource, "skip_final_snapshot")
                risk.append({
                    "category": "data_durability",
                    "severity": "critical",
                    "title": f"Database deletion/replacement risk: {address}",
                    "description": (
                        f"Database '{address}' ({resource_type}) is scheduled for {action}. "
                        "Stored application data can be permanently lost unless final snapshots and restore tests are verified."
                    ),
                    "evidence": {
                        "resource_type": resource_type,
                        "action": action,
                        "skip_final_snapshot": skip_final,
                        "why_it_matters": "Dropping or recreating a database destroys stateful data volumes.",
                    },
                    "affected_resources": [address],
                    "confidence": 0.99,
                    "recommended_action": (
                        "Ensure skip_final_snapshot = false, verify final_snapshot_identifier, and confirm restore rehearsal."
                    ),
                })
                debt.append({
                    "title": f"Unverified database backup before {action}: {address}",
                    "description": f"Database {action} detected without verified snapshot & restore evidence.",
                    "severity": "critical",
                    "affected_resources": [address],
                    "suggested_remediation": "Verify automated snapshots and execute restore validation before deploying.",
                    "evidence": {"resource_type": resource_type, "action": action},
                })

            if action in ("create", "update", "replace"):
                multi_az = _get_effective_after(resource, "multi_az")
                if multi_az is False:
                    risk.append({
                        "category": "high_availability",
                        "severity": "medium",
                        "title": f"Single-AZ database configuration: {address}",
                        "description": (
                            f"Database '{address}' has multi_az = false. An Availability Zone outage or maintenance event will cause downtime."
                        ),
                        "evidence": {
                            "resource_type": resource_type,
                            "multi_az": False,
                            "why_it_matters": "Multi-AZ keeps a synchronous standby replica in a separate datacenter.",
                        },
                        "affected_resources": [address],
                        "confidence": 0.92,
                        "recommended_action": "Enable multi_az = true for production databases requiring high availability.",
                    })
                    debt.append({
                        "title": f"Missing Multi-AZ redundancy: {address}",
                        "description": "Database provisioned in a single Availability Zone.",
                        "severity": "medium",
                        "affected_resources": [address],
                        "suggested_remediation": "Enable multi_az = true on RDS instance.",
                        "evidence": {"multi_az": False},
                    })

                storage_encrypted = _get_effective_after(resource, "storage_encrypted")
                if storage_encrypted is False or (action == "create" and storage_encrypted is None and resource_type != "aws_dynamodb_table"):
                    security.append({
                        "check_id": "SEC-003",
                        "title": f"Database encryption at rest not enabled: {address}",
                        "description": f"RDS database '{address}' does not specify storage_encrypted = true.",
                        "severity": "high",
                        "affected_resources": [address],
                        "evidence": {
                            "storage_encrypted": storage_encrypted,
                            "why_it_matters": "Unencrypted database storage exposes sensitive records if snapshots or volumes leak.",
                        },
                        "remediation": "Set storage_encrypted = true and attach a customer-managed KMS key.",
                    })

                publicly_accessible = _get_effective_after(resource, "publicly_accessible")
                if publicly_accessible is True:
                    security.append({
                        "check_id": "SEC-005",
                        "title": f"Database exposed publicly (publicly_accessible = true): {address}",
                        "description": f"Database '{address}' assigns a public IP endpoint, increasing internet attack surface.",
                        "severity": "critical",
                        "affected_resources": [address],
                        "evidence": {
                            "publicly_accessible": True,
                            "why_it_matters": "Production databases should live inside private subnets unreachable from the public internet.",
                        },
                        "remediation": "Set publicly_accessible = false and place the DB in private subnets.",
                    })

        # ── 3. Security Group Checks (SEC-001) on create, update, replace ─────
        if resource_type == "aws_security_group" and action in ("create", "update", "replace"):
            ingress_rules = _get_effective_after(resource, "ingress") or []
            if isinstance(ingress_rules, list):
                for rule in ingress_rules:
                    if not isinstance(rule, dict):
                        continue
                    cidrs = (rule.get("cidr_blocks") or []) + (rule.get("ipv6_cidr_blocks") or [])
                    if "0.0.0.0/0" in cidrs or "::/0" in cidrs:
                        raw_from = rule.get("from_port")
                        raw_to = rule.get("to_port")
                        from_port = raw_from if isinstance(raw_from, int) and not isinstance(raw_from, bool) else None
                        to_port = raw_to if isinstance(raw_to, int) and not isinstance(raw_to, bool) else None
                        proto = str(rule.get("protocol", "-1")).lower()
                        admin_ports = {22, 3389, 5432, 3306, 27017, 6379}
                        is_critical_port = (
                            proto == "-1"
                            or (
                                from_port is not None
                                and to_port is not None
                                and (
                                    (from_port == 0 and to_port >= 65535)
                                    or any(from_port <= p <= to_port for p in admin_ports)
                                )
                            )
                            or (from_port in admin_ports)
                            or (to_port in admin_ports)
                        )
                        port_label = (
                            f"{from_port}-{to_port}"
                            if from_port is not None and to_port is not None and from_port != to_port
                            else str(from_port if from_port is not None else (to_port if to_port is not None else "all"))
                        )
                        sec_sev = "critical" if is_critical_port else "high"
                        security.append({
                            "check_id": "SEC-001",
                            "title": f"Unrestricted public ingress ({'0.0.0.0/0' if '0.0.0.0/0' in cidrs else '::/0'}) in {address}",
                            "description": (
                                f"Security group '{address}' permits inbound {proto.upper()} traffic on port(s) {port_label} "
                                "from the entire internet."
                            ),
                            "severity": sec_sev,
                            "affected_resources": [address],
                            "evidence": {
                                "cidr_blocks": cidrs,
                                "port": port_label,
                                "protocol": proto.upper(),
                                "rule": rule,
                                "why_it_matters": "Open CIDR blocks allow automated bots worldwide to probe sensitive ports.",
                            },
                            "remediation": (
                                "Restrict ingress cidr_blocks to corporate VPN/bastion CIDRs or reference an upstream Load Balancer security group."
                            ),
                        })

        # ── 4. IAM Least-Privilege Checks (SEC-002) ──────────────────────────
        if resource_type in ("aws_iam_role", "aws_iam_policy", "aws_iam_role_policy") and action in ("create", "update", "replace"):
            policy_candidates: list[Any] = [
                _get_effective_after(resource, "policy"),
                _get_effective_after(resource, "assume_role_policy"),
            ]
            inline_policies = _get_effective_after(resource, "inline_policy")
            if isinstance(inline_policies, list):
                for ip in inline_policies:
                    if isinstance(ip, dict) and ip.get("policy"):
                        policy_candidates.append(ip.get("policy"))

            has_wildcard = False
            wildcard_stmts = []
            for raw_pol in policy_candidates:
                doc = _parse_iam_policy_doc(raw_pol)
                if doc and isinstance(doc.get("Statement"), list):
                    for stmt in doc["Statement"]:
                        if not isinstance(stmt, dict):
                            continue
                        act = stmt.get("Action")
                        res = stmt.get("Resource")
                        eff = stmt.get("Effect", "Allow")
                        if eff == "Allow" and (
                            act == "*"
                            or (isinstance(act, list) and "*" in act)
                            or res == "*"
                            or (isinstance(res, list) and "*" in res)
                        ):
                            has_wildcard = True
                            wildcard_stmts.append(stmt)

            managed_arns = _get_effective_after(resource, "managed_policy_arns")
            if isinstance(managed_arns, list) and any(
                str(a).endswith("/AdministratorAccess") or str(a).endswith("/PowerUserAccess")
                for a in managed_arns
            ):
                has_wildcard = True
                wildcard_stmts.append({"managed_policy_arns": managed_arns})

            if has_wildcard:
                security.append({
                    "check_id": "SEC-002",
                    "title": f"Overly permissive wildcard IAM policy in {address}",
                    "description": (
                        f"IAM resource '{address}' grants wildcard ('*') Action/Resource or broad managed policy permissions, violating least privilege."
                    ),
                    "severity": "high",
                    "affected_resources": [address],
                    "evidence": {
                        "resource_type": resource_type,
                        "action": action,
                        "wildcard_statements": wildcard_stmts,
                        "why_it_matters": "Wildcard IAM privileges allow lateral movement across your AWS account if credentials leak.",
                    },
                    "remediation": "Scope IAM Actions (e.g. s3:GetObject) and Resource ARNs to only the minimum required resources.",
                })

        # ── 5. Storage Encryption & Public S3 Exposure (SEC-003 & SEC-004) ────
        if resource_type == "aws_ebs_volume" and action in ("create", "update", "replace"):
            encrypted = _get_effective_after(resource, "encrypted")
            if encrypted is not True:
                security.append({
                    "check_id": "SEC-003",
                    "title": f"Unencrypted EBS volume configured: {address}",
                    "description": f"EBS volume '{address}' does not enforce encrypted = true.",
                    "severity": "high",
                    "affected_resources": [address],
                    "evidence": {
                        "encrypted": encrypted,
                        "why_it_matters": "Unencrypted block storage risks data exposure if snapshots are shared or discarded.",
                    },
                    "remediation": "Set encrypted = true on aws_ebs_volume and specify kms_key_id.",
                })

        if resource_type == "aws_s3_bucket" and action in ("create", "update", "replace"):
            acl = _get_effective_after(resource, "acl")
            bucket_name = _get_effective_after(resource, "bucket")
            sse_inline = _get_effective_after(resource, "server_side_encryption_configuration")
            if acl in ("public-read", "public-read-write", "authenticated-read"):
                security.append({
                    "check_id": "SEC-004",
                    "title": f"Public S3 bucket ACL ('{acl}') detected: {address}",
                    "description": f"S3 bucket '{address}' configures ACL '{acl}', allowing public/broad external access.",
                    "severity": "critical",
                    "affected_resources": [address],
                    "evidence": {
                        "acl": acl,
                        "why_it_matters": "Public S3 buckets are a leading cause of cloud data breaches.",
                    },
                    "remediation": "Remove public ACL, enforce private access, and attach aws_s3_bucket_public_access_block with all 4 blocks enabled.",
                })

            has_sse = bool(sse_inline) or (address in s3_encryption_configs) or (bool(bucket_name) and str(bucket_name) in s3_encryption_configs)
            if not has_sse:
                security.append({
                    "check_id": "SEC-003",
                    "title": f"S3 bucket missing explicit encryption configuration: {address}",
                    "description": f"S3 bucket '{address}' has no explicit server_side_encryption_configuration or KMS rule in this plan.",
                    "severity": "medium",
                    "affected_resources": [address],
                    "evidence": {
                        "bucket": bucket_name,
                        "why_it_matters": "Explicit SSE-KMS/AES256 ensures encryption compliance is codified in Terraform.",
                    },
                    "remediation": "Add an aws_s3_bucket_server_side_encryption_configuration resource for this bucket.",
                })

            pab = s3_public_blocks.get(address) or (s3_public_blocks.get(str(bucket_name)) if bucket_name else None)
            if pab and any(pab.get(k) is False for k in ("block_public_acls", "block_public_policy", "ignore_public_acls", "restrict_public_buckets")):
                security.append({
                    "check_id": "SEC-004",
                    "title": f"S3 Public Access Block disabled on bucket: {address}",
                    "description": f"S3 bucket '{bucket_name}' has public access block flags set to false.",
                    "severity": "critical",
                    "affected_resources": [address],
                    "evidence": {"public_access_block": pab},
                    "remediation": "Set block_public_acls, block_public_policy, ignore_public_acls, and restrict_public_buckets to true.",
                })

        # ── 6. Compute Monitoring Debt (Resilience Impact) ────────────────────
        if resource_type == "aws_instance" and action in ("create", "replace"):
            monitoring = _get_effective_after(resource, "monitoring")
            if monitoring is not True:
                debt.append({
                    "title": f"Detailed monitoring not enabled on {address}",
                    "description": "New EC2 instance uses basic 5-minute CloudWatch metrics instead of 1-minute detailed monitoring.",
                    "severity": "low",
                    "affected_resources": [address],
                    "suggested_remediation": "Set monitoring = true to accelerate anomaly detection (MTTD).",
                    "evidence": {"resource_type": resource_type, "monitoring": monitoring},
                })

        return {"risk": risk, "security": security, "debt": debt}

    def _analyze_plan(
        self,
        plan: dict,
        graph_data: dict,
        blast_radius: dict,
        cost_report: Any,
    ) -> dict:
        """Run plan-level checks for dependency impact, financial impact, and change scope."""
        risk: list[dict] = []
        security: list[dict] = []

        summary = plan.get("summary", {})
        destructive = summary.get("destructive_changes", 0)
        total = summary.get("total_changes", 0)

        # Dependency Impact: Flag changed resources with cascading downstream blast radius
        for addr, b_entry in blast_radius.items():
            affected_count = b_entry.get("total_affected", 0)
            if affected_count > 0:
                crit_affected = b_entry.get("critical_resources_affected", [])
                sev = "high" if crit_affected or affected_count >= 3 else "medium"
                risk.append({
                    "category": "dependency_impact",
                    "severity": sev,
                    "title": f"Cascading dependency blast radius from {addr} ({affected_count} affected)",
                    "description": (
                        f"Modifying '{addr}' propagates through the dependency graph to {affected_count} downstream resource(s): "
                        f"{', '.join(b_entry.get('affected_resources', [])[:5])}."
                    ),
                    "evidence": {
                        "source_resource": addr,
                        "direct_dependents": b_entry.get("direct_dependents", []),
                        "total_affected": affected_count,
                        "critical_resources_affected": crit_affected,
                        "why_it_matters": "Downstream services rely on this resource; changing or interrupting it can trigger cascading failures.",
                    },
                    "affected_resources": [addr] + b_entry.get("affected_resources", [])[:10],
                    "confidence": 0.90,
                    "recommended_action": "Verify health checks, connection retries, and stage rollout starting with dependent workloads.",
                })

        # Financial Impact: Surface significant monthly cost spikes from Module 08
        if cost_report.monthly_net_delta >= 500.0:
            risk.append({
                "category": "financial_impact",
                "severity": "high",
                "title": f"Significant monthly cost increase (+${cost_report.monthly_net_delta:.2f}/mo)",
                "description": (
                    f"Estimated monthly cloud spend rises from ${cost_report.total_monthly_before:.2f} to "
                    f"${cost_report.total_monthly_after:.2f} ({cost_report.percentage_change:+.1f}%) based on static reference pricing."
                ),
                "evidence": {
                    "total_monthly_before": cost_report.total_monthly_before,
                    "total_monthly_after": cost_report.total_monthly_after,
                    "monthly_net_delta": cost_report.monthly_net_delta,
                    "pricing_source": cost_report.pricing_source,
                    "why_it_matters": "Unreviewed compute or Multi-AZ upgrades can create sustained monthly budget overruns.",
                },
                "affected_resources": [i.address for i in cost_report.items if i.monthly_delta > 0],
                "confidence": 0.85,
                "recommended_action": "Confirm budget approval and evaluate smaller instance tiers in the Scenario Simulator.",
            })
        elif cost_report.monthly_net_delta >= 100.0:
            risk.append({
                "category": "financial_impact",
                "severity": "medium",
                "title": f"Moderate monthly cost increase (+${cost_report.monthly_net_delta:.2f}/mo)",
                "description": (
                    f"Estimated monthly expenditure increases by ${cost_report.monthly_net_delta:.2f}/month "
                    f"({cost_report.percentage_change:+.1f}%) using {cost_report.region} static reference rates."
                ),
                "evidence": {
                    "monthly_net_delta": cost_report.monthly_net_delta,
                    "pricing_source": cost_report.pricing_source,
                },
                "affected_resources": [i.address for i in cost_report.items if i.monthly_delta > 0],
                "confidence": 0.85,
                "recommended_action": "Review cost breakdown and right-sizing recommendations.",
            })

        # Change Management: High destructive change ratio
        if total > 0 and (destructive / total) > 0.5:
            risk.append({
                "category": "resilience_impact",
                "severity": "high",
                "title": "High proportion of destructive changes",
                "description": (
                    f"{destructive} of {total} changes are destructive (delete or replace). "
                    "Large-scale destructive modifications elevate systemic outage risk."
                ),
                "evidence": {
                    "destructive_changes": destructive,
                    "total_changes": total,
                    "ratio": round(destructive / total, 2),
                },
                "affected_resources": [],
                "confidence": 0.9,
                "recommended_action": "Split this Terraform plan into smaller incremental deployments with rollback checkpoints.",
            })

        # Safe no-op plan informational finding
        if total == 0:
            risk.append({
                "category": "resilience_impact",
                "severity": "info",
                "title": "No infrastructure modifications detected",
                "description": "The Terraform plan proposes zero create, update, delete, or replace changes.",
                "evidence": {"total_changes": 0},
                "affected_resources": [],
                "confidence": 1.0,
                "recommended_action": "No action needed unless changes were expected.",
            })

        return {"risk": risk, "security": security}
