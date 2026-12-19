"""
ATLAS — Authoritative Risk & Governance Policy Configuration
Single source of truth shared by Module 03 (Consequence Engine), Module 09 (Security),
Module 11 (Consequence Passport), Module 12 (Deployment Governance), Frontend UI, and CI/CD gates.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class RiskAndGovernancePolicy:
    critical_threshold: float = 60.0
    high_threshold: float = 30.0
    medium_threshold: float = 15.0
    low_threshold: float = 5.0
    dual_approval_risk_score: float = 30.0
    single_approval_count: int = 1
    dual_approval_count: int = 2
    block_on_unresolved_critical_or_high_security: bool = True
    require_issued_passport: bool = True

    @property
    def thresholds_dict(self) -> dict[str, float]:
        return {
            "critical": self.critical_threshold,
            "high": self.high_threshold,
            "medium": self.medium_threshold,
            "low": self.low_threshold,
        }

    def score_to_level_name(self, score: float) -> str:
        if score >= self.critical_threshold:
            return "critical"
        if score >= self.high_threshold:
            return "high"
        if score >= self.medium_threshold:
            return "medium"
        if score >= self.low_threshold:
            return "low"
        return "info"

    def required_approvals(self, risk_score: float, risk_level: str) -> int:
        if risk_score >= self.dual_approval_risk_score or str(risk_level).lower() in ("critical", "high"):
            return self.dual_approval_count
        return self.single_approval_count

    def to_dict(self) -> dict[str, object]:
        return {
            "risk_thresholds": self.thresholds_dict,
            "dual_approval_min_risk_score": self.dual_approval_risk_score,
            "dual_approval_levels": ["high", "critical"],
            "single_approval_count": self.single_approval_count,
            "dual_approval_count": self.dual_approval_count,
            "block_on_unresolved_critical_or_high_security": self.block_on_unresolved_critical_or_high_security,
            "require_issued_passport": self.require_issued_passport,
            "notes": (
                "Authoritative ATLAS policy: risk_score >= 30 or HIGH/CRITICAL requires 2 distinct reviewers; "
                "all other assessed changes require 1 reviewer and an issued Passport."
            ),
        }


def get_active_policy() -> RiskAndGovernancePolicy:
    """Builds the authoritative policy from environment overrides or secure defaults."""
    def _f(name: str, default: float) -> float:
        raw = os.environ.get(name)
        if not raw:
            return default
        try:
            return float(raw)
        except ValueError:
            return default

    return RiskAndGovernancePolicy(
        critical_threshold=_f("ATLAS_RISK_THRESHOLD_CRITICAL", 60.0),
        high_threshold=_f("ATLAS_RISK_THRESHOLD_HIGH", 30.0),
        medium_threshold=_f("ATLAS_RISK_THRESHOLD_MEDIUM", 15.0),
        low_threshold=_f("ATLAS_RISK_THRESHOLD_LOW", 5.0),
        dual_approval_risk_score=_f("ATLAS_DUAL_APPROVAL_RISK_SCORE", 30.0),
    )

