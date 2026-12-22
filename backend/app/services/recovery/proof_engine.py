"""
ATLAS — Recovery Proof Engine (Module 6)
Evidence-driven recovery verification system.

Measures:
- Mean Time to Detect (MTTD)
- Mean Time to Recover (MTTR)
- Service availability percentage during fault injection
- Failed & total request counts
- Recovery Objective compliance (RTO, RPO, MTTD, Availability)

Rule: Clearly distinguish SIMULATED metrics from ISOLATED_SANDBOX telemetry.
Never fabricate real evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

METRIC_EXPLANATIONS = {
    "mttd": "Mean Time To Detect (MTTD): How quickly monitoring noticed the failure after it started.",
    "mttr": "Mean Time To Recover (MTTR): How long it took the system to heal and serve traffic normally.",
    "availability": "Availability (%): Percentage of requests that succeeded while the failure happened.",
    "rto": "Recovery Time Objective (RTO): Maximum acceptable downtime threshold (must be >= MTTR).",
    "rpo": "Recovery Point Objective (RPO): Maximum acceptable data loss window threshold.",
}


@dataclass
class RecoveryEvaluationResult:
    mttd_seconds: float
    mttr_seconds: float
    availability_percent: float
    success_rate: float
    objective_met: bool
    rto_compliant: bool
    rpo_compliant: bool
    breaches: list[str]
    compliance_summary: str
    raw_metrics: dict[str, Any]


class RecoveryProofEngine:
    """
    Evaluates experiment execution telemetry against declared RecoveryObjectives.
    Produces auditable RecoveryEvidence with clear RTO/RPO pass/fail indicators.
    """

    def evaluate_experiment(
        self,
        experiment: Any,
        objective: Any | None = None,
        telemetry: dict[str, Any] | None = None,
        cloudwatch_telemetry: dict[str, Any] | None = None,
    ) -> RecoveryEvaluationResult:
        data = telemetry or getattr(experiment, "observed_behavior", {}) or {}

        mttd = float(data.get("detection_time_seconds") or getattr(experiment, "detection_time_seconds", 0.0) or 0.0)
        mttr = float(data.get("recovery_time_seconds") or getattr(experiment, "recovery_time_seconds", 0.0) or 0.0)

        total_requests = int(data.get("total_requests", 100))
        failed_requests = int(data.get("failed_requests", getattr(experiment, "failed_requests", 0) or 0))
        successful_requests = max(0, total_requests - failed_requests)

        success_rate = round((successful_requests / total_requests) * 100.0, 2) if total_requests > 0 else 0.0
        availability = float(data.get("availability_percent", success_rate))

        # Observed data-loss / staleness window (defaults to 0s when stateless / clean failover)
        observed_rpo = float(data.get("rpo_seconds", 0.0) or 0.0)
        is_simulated = bool(data.get("is_simulated", data.get("measurement_type", "SIMULATED") != "ISOLATED_SANDBOX"))

        breaches: list[str] = []
        objective_met = True
        rto_compliant = True
        rpo_compliant = True

        if objective:
            max_mttd = float(getattr(objective, "max_mttd_seconds", 30.0))
            if mttd > max_mttd:
                objective_met = False
                breaches.append(
                    f"MTTD breach: Measured {mttd:.1f}s exceeds maximum threshold of {max_mttd:.1f}s"
                )

            max_mttr = float(getattr(objective, "max_mttr_seconds", 60.0))
            if mttr > max_mttr:
                objective_met = False
                rto_compliant = False
                breaches.append(
                    f"RTO / MTTR breach: Measured {mttr:.1f}s exceeds maximum RTO threshold of {max_mttr:.1f}s"
                )

            min_avail = float(getattr(objective, "min_availability_percent", 99.0))
            if availability < min_avail:
                objective_met = False
                breaches.append(
                    f"Availability breach: Observed {availability:.2f}% is below declared objective of {min_avail:.2f}%"
                )

            max_rpo = float(getattr(objective, "max_rpo_seconds", 300.0) or 300.0)
            if observed_rpo > max_rpo:
                objective_met = False
                rpo_compliant = False
                breaches.append(
                    f"RPO breach: Data lag window {observed_rpo:.1f}s exceeds maximum RPO of {max_rpo:.1f}s"
                )
        else:
            exp_res = getattr(experiment, "result", None)
            res_val = exp_res.value if hasattr(exp_res, "value") else str(exp_res or "")
            if mttr > 60.0:
                rto_compliant = False
                objective_met = False
                breaches.append(f"Default RTO breach: MTTR {mttr:.1f}s exceeds 60.0s baseline")
            if res_val.lower() == "failed" or availability < 95.0:
                objective_met = False
                breaches.append(f"Availability degraded below 95% baseline (Observed: {availability:.2f}%)")

        mode_label = "SIMULATED" if is_simulated else "ISOLATED_SANDBOX"
        if objective_met:
            summary = (
                f"[{mode_label}] Recovery Verified: MTTD={mttd:.1f}s, MTTR={mttr:.1f}s, "
                f"Availability={availability:.2f}% ({successful_requests}/{total_requests} requests succeeded). "
                "RTO & RPO recovery objectives satisfied."
            )
        else:
            summary = (
                f"[{mode_label}] Recovery Objective Violated: {len(breaches)} breach(es) detected. "
                + " | ".join(breaches)
            )

        raw_metrics = {
            "total_requests": total_requests,
            "failed_requests": failed_requests,
            "successful_requests": successful_requests,
            "mttd_seconds": mttd,
            "mttr_seconds": mttr,
            "availability_percent": availability,
            "success_rate": success_rate,
            "rpo_seconds": observed_rpo,
            "rto_compliant": rto_compliant,
            "rpo_compliant": rpo_compliant,
            "is_simulated": is_simulated,
            "measurement_mode": mode_label,
            "explanations": METRIC_EXPLANATIONS,
            "evaluated_at": datetime.now(UTC).isoformat(),
        }
        if cloudwatch_telemetry is not None:
            raw_metrics["cloudwatch_telemetry"] = self.evaluate_cloudwatch_recovery(
                cloudwatch_telemetry,
                objective=objective,
            )

        return RecoveryEvaluationResult(
            mttd_seconds=mttd,
            mttr_seconds=mttr,
            availability_percent=availability,
            success_rate=success_rate,
            objective_met=objective_met,
            rto_compliant=rto_compliant,
            rpo_compliant=rpo_compliant,
            breaches=breaches,
            compliance_summary=summary,
            raw_metrics=raw_metrics,
        )

    def create_evidence_record(
        self,
        experiment_id: UUID,
        evaluation: RecoveryEvaluationResult,
        objective_id: UUID | None = None,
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
            recorded_at=datetime.now(UTC),
        )

    def evaluate_cloudwatch_recovery(
        self,
        cw_telemetry: dict[str, Any] | None,
        objective: Any | None = None,
    ) -> dict[str, Any]:
        """
        Evaluate real CloudWatch telemetry for Recovery Proof without fabricating MTTD/MTTR.
        Preserves explicit UNAVAILABLE METRICS status when live datapoints are missing.
        """
        now_iso = datetime.now(UTC).isoformat()
        payload = cw_telemetry or {}
        if payload.get("measurement_type") != "LIVE METRICS" or not payload.get("metrics"):
            return {
                "telemetry_status": "UNAVAILABLE METRICS",
                "measurement_mode": "UNAVAILABLE METRICS",
                "is_live_monitoring": False,
                "is_simulated": False,
                "objective_met": None,
                "reason": payload.get("reason") or "CloudWatch telemetry unavailable.",
                "metrics": [],
                "breaches": [],
                "summary": f"[UNAVAILABLE METRICS] {payload.get('reason') or 'No live CloudWatch telemetry available.'}",
                "evaluated_at": now_iso,
            }

        metrics = payload.get("metrics") or []
        breaches: list[str] = []
        for m in metrics:
            mname = str(m.get("metric_name", ""))
            avg_val = float(m.get("average", 0.0) or 0.0)
            max_val = float(m.get("maximum", 0.0) or 0.0)
            rid = str(m.get("resource_id", "resource"))
            if mname == "CPUUtilization" and max_val >= 95.0:
                breaches.append(f"High EC2 CPU saturation observed on {rid}: max {max_val:.1f}%")
            elif mname == "ReadLatency" and avg_val > 0.2:
                breaches.append(f"Elevated RDS read latency on {rid}: avg {avg_val:.3f}s")

        objective_met = len(breaches) == 0
        if objective:
            service_name = getattr(objective, "service_name", "service")
            scope_note = f"Evaluated against SLO '{service_name}'"
        else:
            scope_note = "Evaluated against operational saturation thresholds (point-in-time health)"

        return {
            "telemetry_status": "LIVE METRICS",
            "measurement_mode": "LIVE_CLOUDWATCH",
            "is_live_monitoring": True,
            "is_simulated": False,
            "objective_met": objective_met,
            "breaches": breaches,
            "metrics": metrics,
            "region": payload.get("region"),
            "snapshot_id": payload.get("snapshot_id"),
            "account_id": payload.get("account_id"),
            "summary": (
                f"[LIVE METRICS] Observed {len(metrics)} live CloudWatch datapoint(s). {scope_note}; "
                + ("no saturation breaches detected." if objective_met else "; ".join(breaches))
            ),
            "disclosure": (
                "Live CloudWatch telemetry reflects point-in-time operational health; "
                "it does not fabricate synthetic outage MTTD/MTTR unless paired with an active failure window."
            ),
            "evaluated_at": now_iso,
        }
