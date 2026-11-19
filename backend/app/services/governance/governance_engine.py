"""
ATLAS — Deployment Governance Engine (Module 12)
Enforces multi-engineer approval policies and pre-deployment eligibility checks.

Core Rule:
A human must explicitly approve sensitive or destructive actions.
An AI agent or automated script must NEVER bypass approval controls.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID


class ApprovalDecision(str, enum.Enum):
    APPROVED = "approved"
    REJECTED = "rejected"
    CONDITIONAL = "conditional"


@dataclass
class DeploymentEligibilityReport:
    is_eligible: bool
    change_id: str
    risk_level: str
    risk_score: float
    blocking_reasons: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    approvals_required: int = 1
    approvals_received: int = 0
    decision: str = "PENDING"


class GovernanceEngine:
    """
    Evaluates policy enforcement rules against a proposed infrastructure change.
    """

    def check_eligibility(
        self,
        change: Any,
        assessment: Optional[Any] = None,
        passport: Optional[Any] = None,
        approvals: Optional[List[Any]] = None,
    ) -> DeploymentEligibilityReport:
        blocking: List[str] = []
        warnings: List[str] = []
        risk_score = float(getattr(assessment, "risk_score", 0.0) or 0.0)
        risk_level_attr = getattr(assessment, "risk_level", "unknown")
        risk_level = risk_level_attr.value if hasattr(risk_level_attr, "value") else str(risk_level_attr or "unknown")
        approvals_list = approvals or []

        # 1. Passport requirement
        passport_status = getattr(passport, "status", None)
        passport_status_str = passport_status.value if hasattr(passport_status, "value") else str(passport_status or "")
        if not passport or passport_status_str.lower() != "issued":
            blocking.append("Missing or unissued Cloud Consequence Passport (CCP). A signed passport is mandatory.")

        # 2. Risk threshold approval count
        required_approvals = 2 if risk_score >= 60.0 or risk_level.lower() in ("critical", "high") else 1

        approved_count = 0
        rejected_count = 0
        for a in approvals_list:
            dec = getattr(a, "decision", None)
            dec_str = dec.value if hasattr(dec, "value") else str(dec or "").lower()
            if dec_str == "approved":
                approved_count += 1
            elif dec_str == "rejected":
                rejected_count += 1

        if rejected_count > 0:
            blocking.append(f"Deployment rejected by reviewer ({rejected_count} rejection recorded).")

        if approved_count < required_approvals:
            blocking.append(
                f"Insufficient reviewer approvals: Received {approved_count} of {required_approvals} required for {risk_level.upper()} risk changes."
            )

        # 3. Unresolved Critical Security Findings
        critical_sec = []
        for sf in getattr(change, "security_findings", []) or []:
            is_resolved = getattr(sf, "is_resolved", False)
            sev = getattr(sf, "severity", None)
            sev_str = sev.value if hasattr(sev, "value") else str(sev or "").lower()
            if not is_resolved and sev_str in ("critical", "high"):
                critical_sec.append(sf)

        if critical_sec:
            blocking.append(
                f"Unresolved critical security findings: {len(critical_sec)} security issue(s) must be remediated prior to deployment."
            )

        # 4. Destructive Database Deletion Safety Check
        parsed = getattr(change, "parsed_changes", {}) or {}
        destructive_changes = parsed.get("summary", {}).get("destructive_changes", 0)
        if destructive_changes > 0:
            warnings.append(
                f"Plan contains {destructive_changes} destructive resource modification(s). Maintenance window recommended."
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
        comments: Optional[str] = None,
        conditions: Optional[Dict[str, Any]] = None,
    ) -> Any:
        from app.models import ApprovalRecord
        return ApprovalRecord(
            passport_id=getattr(passport, "id"),
            reviewer_id=getattr(reviewer, "id", None),
            decision=decision,
            comments=comments,
            conditions=conditions or {},
            decided_at=datetime.now(timezone.utc),
        )
