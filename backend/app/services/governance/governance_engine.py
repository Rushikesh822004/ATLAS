"""
ATLAS — Deployment Governance Engine (Module 12)
Enforces multi-engineer approval policies and pre-deployment eligibility checks.

Core Rule:
A human must explicitly approve sensitive or destructive actions.
An AI agent or automated script must NEVER bypass approval controls.
ATLAS authorizes deployment readiness; it never runs `terraform apply`.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


class ApprovalDecision(enum.StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    CONDITIONAL = "conditional"


@dataclass
class DeploymentEligibilityReport:
    is_eligible: bool
    change_id: str
    risk_level: str
    risk_score: float
    blocking_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    approvals_required: int = 1
    approvals_received: int = 0
    decision: str = "PENDING"


class GovernanceEngine:
    """
    Evaluates policy enforcement rules against a proposed infrastructure change.
    Consistent Thresholds:
      - HIGH or CRITICAL (risk_score >= 30): requires 2 distinct reviewer approvals.
      - LOW / MEDIUM / INFO (risk_score < 30): requires 1 reviewer approval.
    """

    def required_approvals_for(self, risk_score: float, risk_level: str) -> int:
        from app.core.policy import get_active_policy
        return get_active_policy().required_approvals(risk_score, risk_level)

    def check_eligibility(
        self,
        change: Any,
        assessment: Any | None = None,
        passport: Any | None = None,
        approvals: list[Any] | None = None,
    ) -> DeploymentEligibilityReport:
        blocking: list[str] = []
        warnings: list[str] = []
        risk_score = float(getattr(assessment, "risk_score", 0.0) or 0.0)
        risk_level_attr = getattr(assessment, "risk_level", "unknown")
        risk_level = risk_level_attr.value if hasattr(risk_level_attr, "value") else str(risk_level_attr or "unknown")
        approvals_list = approvals or []

        # 0. Assessment & change state completeness gate (never allow pending/analyzing/failed/unassessed changes)
        change_status = getattr(change, "status", None)
        change_status_str = (
            change_status.value if hasattr(change_status, "value") else str(change_status or "")
        ).lower()
        if assessment is None or change_status_str in ("pending", "analyzing", "failed"):
            blocking.append(
                f"Incomplete or failed assessment: Change status is '{change_status_str or 'unassessed'}' and requires a completed Consequence Assessment."
            )

        # 1. Passport requirement: issued OR already approved passports are valid
        passport_status = getattr(passport, "status", None)
        passport_status_str = (
            passport_status.value if hasattr(passport_status, "value") else str(passport_status or "")
        ).lower()
        if not passport or passport_status_str not in ("issued", "approved"):
            blocking.append(
                "Missing or unissued Cloud Consequence Passport (CCP). An issued cryptographic passport is mandatory."
            )

        # 2. Risk threshold approval count
        required_approvals = self.required_approvals_for(risk_score, risk_level)

        approved_reviewers = set()
        rejected_count = 0
        for a in approvals_list:
            dec = getattr(a, "decision", None)
            dec_str = (dec.value if hasattr(dec, "value") else str(dec or "")).lower()
            rev_id = getattr(a, "reviewer_id", None)
            if dec_str == "approved":
                approved_reviewers.add(str(rev_id) if rev_id else id(a))
            elif dec_str == "rejected":
                rejected_count += 1

        approved_count = len(approved_reviewers)

        if rejected_count > 0 or passport_status_str == "rejected":
            blocking.append(f"Deployment rejected by reviewer ({max(1, rejected_count)} rejection recorded).")

        if approved_count < required_approvals:
            blocking.append(
                f"Insufficient reviewer approvals: Received {approved_count} of {required_approvals} required for {risk_level.upper()} risk changes."
            )

        # 3. Unresolved Critical/High Security Findings
        critical_sec = []
        for sf in getattr(change, "security_findings", []) or []:
            is_resolved = getattr(sf, "is_resolved", False)
            sev = getattr(sf, "severity", None)
            sev_str = (sev.value if hasattr(sev, "value") else str(sev or "")).lower()
            if not is_resolved and sev_str in ("critical", "high"):
                critical_sec.append(sf)

        if critical_sec:
            blocking.append(
                f"Unresolved critical/high security findings: {len(critical_sec)} security issue(s) must be remediated prior to deployment."
            )

        # 4. Destructive Change Maintenance Warning
        parsed = getattr(change, "parsed_changes", {}) or {}
        destructive_changes = parsed.get("summary", {}).get("destructive_changes", 0)
        if destructive_changes > 0:
            warnings.append(
                f"Plan contains {destructive_changes} destructive resource modification(s). Maintenance window & backup check recommended."
            )

        is_eligible = len(blocking) == 0

        return DeploymentEligibilityReport(
            is_eligible=is_eligible,
            change_id=str(getattr(change, "id", "")),
            risk_level=risk_level,
            risk_score=risk_score,
            blocking_reasons=blocking,
            warnings=warnings,
            approvals_required=required_approvals,
            approvals_received=approved_count,
            decision="ELIGIBLE" if is_eligible else "BLOCKED",
        )

    def record_decision(
        self,
        passport: Any,
        reviewer: Any,
        decision: Any,
        comments: str | None = None,
        conditions: dict[str, Any] | None = None,
    ) -> Any:
        from app.models import ApprovalRecord
        return ApprovalRecord(
            passport_id=getattr(passport, "id"),
            reviewer_id=getattr(reviewer, "id", None),
            decision=decision,
            comments=comments,
            conditions=conditions or {},
            decided_at=datetime.now(UTC),
        )
