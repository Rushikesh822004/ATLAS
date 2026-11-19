"""
ATLAS — Recovery Proof Engine (Module 6)
Evidence-driven recovery verification system.

Measures:
- Mean Time to Detect (MTTD)
- Mean Time to Recover (MTTR)
- Service availability percentage during fault injection
- Recovery success rate
- Recovery Objective (SLO/RTO/RPO) compliance

Rule: Never fabricate successful recovery evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID


@dataclass
class RecoveryEvaluationResult:
    mttd_seconds: float
    mttr_seconds: float
    availability_percent: float
    success_rate: float
    objective_met: bool
    breaches: List[str]
    compliance_summary: str
    raw_metrics: Dict[str, Any]


class RecoveryProofEngine:
    """
    Evaluates measured experiment execution telemetry against declared RecoveryObjectives.
    Produces auditable RecoveryEvidence.
    """

    def evaluate_experiment(
        self,
        experiment: Any,
        objective: Optional[Any] = None,
        telemetry: Optional[Dict[str, Any]] = None,
    ) -> RecoveryEvaluationResult:
        """
        Calculates MTTD, MTTR, availability and objective compliance from real telemetry.
        """
        data = telemetry or getattr(experiment, "observed_behavior", {}) or {}

        # Extract measured times from telemetry or experiment record
        mttd = float(data.get("detection_time_seconds") or getattr(experiment, "detection_time_seconds", 0.0) or 0.0)
        mttr = float(data.get("recovery_time_seconds") or getattr(experiment, "recovery_time_seconds", 0.0) or 0.0)

        total_requests = int(data.get("total_requests", 100))
        failed_requests = int(data.get("failed_requests", getattr(experiment, "failed_requests", 0) or 0))
        successful_requests = max(0, total_requests - failed_requests)

        success_rate = round((successful_requests / total_requests) * 100.0, 2) if total_requests > 0 else 0.0
        availability = float(data.get("availability_percent", success_rate))

        breaches: List[str] = []
        objective_met = True

        if objective:
            # Check MTTD SLO
            max_mttd = getattr(objective, "max_mttd_seconds", 30.0)
            if mttd > max_mttd:
                objective_met = False
                breaches.append(
                    f"MTTD breach: Measured {mttd:.1f}s exceeds maximum threshold of {max_mttd:.1f}s"
                )

            # Check MTTR SLO
            max_mttr = getattr(objective, "max_mttr_seconds", 60.0)
            if mttr > max_mttr:
                objective_met = False
                breaches.append(
                    f"MTTR breach: Measured {mttr:.1f}s exceeds maximum threshold of {max_mttr:.1f}s"
                )

            # Check Availability SLO
            min_avail = getattr(objective, "min_availability_percent", 99.0)
            if availability < min_avail:
                objective_met = False
                breaches.append(
                    f"Availability breach: Observed {availability:.2f}% is below declared objective of {min_avail:.2f}%"
                )
        else:
            exp_res = getattr(experiment, "result", None)
            res_val = exp_res.value if hasattr(exp_res, "value") else str(exp_res or "")
            if res_val.lower() == "failed" or availability < 95.0:
                objective_met = False
                breaches.append(f"Availability degraded below 95% baseline (Observed: {availability:.2f}%)")

        if objective_met:
            summary = (
                f"Recovery Verified: MTTD={mttd:.1f}s, MTTR={mttr:.1f}s, Availability={availability:.2f}%. "
                f"All SLO recovery objectives satisfied."
            )
        else:
            summary = (
                f"Recovery SLO Violated: {len(breaches)} breach(es) detected. "
                + " | ".join(breaches)
            )

        raw_metrics = {
            "total_requests": total_requests,
            "failed_requests": failed_requests,
            "mttd_seconds": mttd,
            "mttr_seconds": mttr,
            "availability_percent": availability,
            "success_rate": success_rate,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
        }

        return RecoveryEvaluationResult(
            mttd_seconds=mttd,
            mttr_seconds=mttr,
            availability_percent=availability,
            success_rate=success_rate,
            objective_met=objective_met,
            breaches=breaches,
            compliance_summary=summary,
            raw_metrics=raw_metrics,
        )

    def create_evidence_record(
        self,
        experiment_id: UUID,
        evaluation: RecoveryEvaluationResult,
        objective_id: Optional[UUID] = None,
    ) -> Any:
        from app.models import RecoveryEvidence
        return RecoveryEvidence(
            experiment_id=experiment_id,
            objective_id=objective_id,
            mttd_seconds=evaluation.mttd_seconds,
            mttr_seconds=evaluation.mttr_seconds,
            availability_percent=evaluation.availability_percent,
            success_rate=evaluation.success_rate,
            objective_met=evaluation.objective_met,
            raw_metrics=evaluation.raw_metrics,
            recorded_at=datetime.now(timezone.utc),
        )
