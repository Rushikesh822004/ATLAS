"""
ATLAS — Consequence Analysis Engine (Module 3)
Analyzes a parsed Terraform change and produces evidence-backed risk findings.

Architecture principles:
- Every finding has category, severity, evidence, confidence, and recommended action.
- Findings are deterministic and rule-based — no AI hallucination.
- The engine never claims a finding is certain when it is an estimate.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models import (
    ChangeAssessment,
    ChangeRequest,
    RiskFinding,
    Severity,
    RiskLevel,
    ResilienceDebt,
    SecurityFinding,
    DebtStatus,
)
from app.services.graph.dependency_graph import DependencyGraphEngine

if TYPE_CHECKING:
    pass

logger = get_logger(__name__)


# ─────────────────────────────────────────────
# Risk scoring weights
# ─────────────────────────────────────────────
SEVERITY_SCORES = {
    Severity.CRITICAL: 40,
    Severity.HIGH: 20,
    Severity.MEDIUM: 10,
    Severity.LOW: 3,
    Severity.INFO: 0,
}


def score_to_level(score: float) -> RiskLevel:
    if score >= 60:
        return RiskLevel.CRITICAL
    if score >= 30:
        return RiskLevel.HIGH
    if score >= 15:
        return RiskLevel.MEDIUM
    if score >= 5:
        return RiskLevel.LOW
    return RiskLevel.INFO


class ConsequenceAnalyzer:
    """
    Analyzes change requests and produces:
    - ChangeAssessment with risk score and blast radius
    - RiskFinding records with evidence
    - SecurityFinding records
    - ResilienceDebt records
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.graph_engine = DependencyGraphEngine()

    async def analyze(self, change: ChangeRequest) -> ChangeAssessment:
        """
        Run full consequence analysis for a change request.
        Persists all findings to the database.
        """
        parsed = change.parsed_changes
        resources = parsed.get("resources", [])

        logger.info(
            "consequence_analysis_start",
            change_id=str(change.id),
            resource_count=len(resources),
        )

        # ── Build dependency graph ────────────────────────────────────────────
        graph_data, blast_radius = self.graph_engine.build_from_parsed_resources(resources)

        # ── Run rule-based checks ─────────────────────────────────────────────
        risk_findings: list[dict] = []
        security_findings: list[dict] = []
        debt_items: list[dict] = []

        for resource in resources:
            findings = self._analyze_resource(resource, parsed)
            risk_findings.extend(findings.get("risk", []))
            security_findings.extend(findings.get("security", []))
            debt_items.extend(findings.get("debt", []))

        # Global plan-level checks
        plan_findings = self._analyze_plan(parsed)
        risk_findings.extend(plan_findings.get("risk", []))
        security_findings.extend(plan_findings.get("security", []))

        # ── Calculate risk score ──────────────────────────────────────────────
        risk_score = sum(SEVERITY_SCORES.get(Severity(f["severity"]), 0) for f in risk_findings)
        risk_level = score_to_level(risk_score)

        # ── Build assessment summary ──────────────────────────────────────────
        summary = {
            "total_resources_changed": parsed.get("summary", {}).get("total_changes", 0),
            "destructive_changes": parsed.get("summary", {}).get("destructive_changes", 0),
            "risk_score": risk_score,
            "risk_level": risk_level.value,
            "finding_counts": {
                "critical": sum(1 for f in risk_findings if f["severity"] == "critical"),
                "high": sum(1 for f in risk_findings if f["severity"] == "high"),
                "medium": sum(1 for f in risk_findings if f["severity"] == "medium"),
                "low": sum(1 for f in risk_findings if f["severity"] == "low"),
            },
            "security_finding_count": len(security_findings),
            "resilience_debt_count": len(debt_items),
            "analysis_method": "deterministic_rule_based",
            "analysis_note": "All findings are based on deterministic rules applied to the Terraform plan. Confidence values indicate the certainty of each finding based on available evidence.",
        }

        # ── Persist assessment ────────────────────────────────────────────────
        assessment = ChangeAssessment(
            change_request_id=change.id,
            dependency_graph=graph_data,
            blast_radius=blast_radius,
            risk_score=min(risk_score, 100.0),
            risk_level=risk_level,
            summary=summary,
            assessed_at=datetime.now(timezone.utc),
        )
        self.db.add(assessment)
        await self.db.flush()  # Get assessment.id

        # ── Persist risk findings ─────────────────────────────────────────────
        for f in risk_findings:
            finding = RiskFinding(
                assessment_id=assessment.id,
                category=f["category"],
                severity=Severity(f["severity"]),
                title=f["title"],
                description=f["description"],
                evidence=f.get("evidence", {}),
                affected_resources=f.get("affected_resources", []),
                confidence=f.get("confidence", 0.7),
                recommended_action=f["recommended_action"],
            )
            self.db.add(finding)

        # ── Persist security findings ─────────────────────────────────────────
        for sf in security_findings:
            finding = SecurityFinding(
                change_request_id=change.id,
                check_id=sf["check_id"],
                title=sf["title"],
                description=sf["description"],
                severity=Severity(sf["severity"]),
                affected_resources=sf.get("affected_resources", []),
                evidence=sf.get("evidence", {}),
                remediation=sf["remediation"],
            )
            self.db.add(finding)

        # ── Persist resilience debt ───────────────────────────────────────────
        for di in debt_items:
            debt = ResilienceDebt(
                change_request_id=change.id,
                title=di["title"],
                description=di["description"],
                severity=Severity(di["severity"]),
                evidence=di.get("evidence", {}),
                affected_resources=di.get("affected_resources", []),
                suggested_remediation=di["suggested_remediation"],
                status=DebtStatus.OPEN,
            )
            self.db.add(debt)

        await self.db.commit()

        logger.info(
            "consequence_analysis_complete",
            change_id=str(change.id),
            risk_score=risk_score,
            risk_level=risk_level.value,
            findings=len(risk_findings),
        )

        return assessment

    def _analyze_resource(self, resource: dict, plan: dict) -> dict:
        """Run per-resource checks. Returns categorized findings."""
        risk = []
        security = []
        debt = []

        action = resource.get("action", "no-op")
        resource_type = resource.get("resource_type", "")
        address = resource.get("address", "")
        after = resource.get("changes", {})

        # ── Destructive change detection ──────────────────────────────────────
        if action in ("delete", "replace"):
            risk.append({
                "category": "availability",
                "severity": "high",
                "title": f"Destructive change to {address}",
                "description": (
                    f"Resource '{address}' will be {action}d. "
                    "This will cause a period of unavailability for this resource "
                    "and all resources that depend on it."
                ),
                "evidence": {
                    "action": action,
                    "resource_type": resource_type,
                    "address": address,
                },
                "affected_resources": [address],
                "confidence": 0.95,
                "recommended_action": (
                    "Verify that dependent services have fallback mechanisms. "
                    "Schedule the change during a maintenance window. "
                    "Ensure backup and restore procedures are tested."
                ),
            })

        # ── Database-specific checks ──────────────────────────────────────────
        if resource_type in ("aws_rds_instance", "aws_rds_cluster", "aws_dynamodb_table"):
            if action in ("delete", "replace"):
                risk.append({
                    "category": "data_integrity",
                    "severity": "critical",
                    "title": f"Database resource deletion: {address}",
                    "description": (
                        f"A database resource ({resource_type}) is scheduled for {action}. "
                        "Data loss is possible if the final snapshot is not verified."
                    ),
                    "evidence": {"resource_type": resource_type, "action": action},
                    "affected_resources": [address],
                    "confidence": 0.99,
                    "recommended_action": (
                        "Verify final_snapshot_identifier is set. "
                        "Confirm backup retention period. "
                        "Test restore from backup before proceeding."
                    ),
                })
                debt.append({
                    "title": f"Unverified database backup before deletion: {address}",
                    "description": "Database deletion detected without confirmed backup verification.",
                    "severity": "critical",
                    "affected_resources": [address],
                    "suggested_remediation": "Verify backup exists and is restorable before proceeding.",
                    "evidence": {"resource_type": resource_type},
                })

            # Check multi-AZ for production databases
            after_config = resource.get("changes", {})
            if action in ("create", "replace"):
                risk.append({
                    "category": "reliability",
                    "severity": "medium",
                    "title": f"Verify Multi-AZ configuration for {address}",
                    "description": (
                        "New database instance detected. "
                        "Verify that Multi-AZ is enabled for production workloads."
                    ),
                    "evidence": {"resource_type": resource_type},
                    "affected_resources": [address],
                    "confidence": 0.6,
                    "recommended_action": "Set multi_az = true for production RDS instances.",
                })

        # ── Security group checks ─────────────────────────────────────────────
        if resource_type == "aws_security_group":
            changes = resource.get("changes", {})
            after_config = changes.get("ingress", {}).get("after", [])
            if isinstance(after_config, list):
                for rule in after_config:
                    if isinstance(rule, dict):
                        cidr = rule.get("cidr_blocks", [])
                        if "0.0.0.0/0" in cidr or "::/0" in cidr:
                            security.append({
                                "check_id": "SEC-001",
                                "title": f"Unrestricted inbound access in {address}",
                                "description": (
                                    f"Security group '{address}' allows inbound traffic from "
                                    "0.0.0.0/0 (all IPv4) or ::/0 (all IPv6). "
                                    "This exposes the resource to the public internet."
                                ),
                                "severity": "high",
                                "affected_resources": [address],
                                "evidence": {"cidr_blocks": cidr, "rule": rule},
                                "remediation": (
                                    "Restrict inbound rules to specific trusted CIDR ranges. "
                                    "Use VPC endpoints where possible to avoid public exposure."
                                ),
                            })

        # ── IAM checks ────────────────────────────────────────────────────────
        if resource_type in ("aws_iam_role", "aws_iam_policy"):
            if action in ("create", "update"):
                security.append({
                    "check_id": "SEC-002",
                    "title": f"IAM change requires review: {address}",
                    "description": (
                        f"IAM resource '{address}' is being {action}d. "
                        "Review the policy document to ensure least-privilege principles are maintained."
                    ),
                    "severity": "medium",
                    "affected_resources": [address],
                    "evidence": {"resource_type": resource_type, "action": action},
                    "remediation": (
                        "Review the IAM policy for wildcard actions (e.g., '*'). "
                        "Use IAM Access Analyzer to validate the policy. "
                        "Apply least-privilege principles."
                    ),
                })

        # ── Compute instance checks ───────────────────────────────────────────
        if resource_type == "aws_instance":
            if action in ("create", "replace"):
                debt.append({
                    "title": f"Verify instance monitoring for {address}",
                    "description": "New EC2 instance should have detailed monitoring enabled.",
                    "severity": "low",
                    "affected_resources": [address],
                    "suggested_remediation": "Enable detailed CloudWatch monitoring (monitoring { enabled = true }).",
                    "evidence": {"resource_type": resource_type},
                })

        return {"risk": risk, "security": security, "debt": debt}

    def _analyze_plan(self, plan: dict) -> dict:
        """Run plan-level (cross-resource) checks."""
        risk = []
        security = []

        summary = plan.get("summary", {})
        destructive = summary.get("destructive_changes", 0)
        total = summary.get("total_changes", 0)

        # High destructive change ratio
        if total > 0 and (destructive / total) > 0.5:
            risk.append({
                "category": "change_management",
                "severity": "high",
                "title": "High proportion of destructive changes",
                "description": (
                    f"{destructive} of {total} changes are destructive (delete or replace). "
                    "Large-scale destructive changes increase the risk of cascading failures."
                ),
                "evidence": {
                    "destructive_changes": destructive,
                    "total_changes": total,
                    "ratio": round(destructive / total, 2),
                },
                "affected_resources": [],
                "confidence": 0.9,
                "recommended_action": (
                    "Consider breaking this change into smaller, incremental deployments. "
                    "Verify rollback procedures before proceeding."
                ),
            })

        # No changes detected
        if total == 0:
            risk.append({
                "category": "change_management",
                "severity": "info",
                "title": "No infrastructure changes detected",
                "description": "The Terraform plan contains no resource changes (no-op plan).",
                "evidence": {"total_changes": 0},
                "affected_resources": [],
                "confidence": 1.0,
                "recommended_action": "Verify the correct plan file was uploaded.",
            })

        return {"risk": risk, "security": security}

