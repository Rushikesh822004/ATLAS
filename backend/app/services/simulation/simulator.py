"""
ATLAS — Counterfactual Simulation Engine (Module 4)
Allows cloud engineers to model and compare alternative infrastructure scenarios
prior to committing changes.

Principle:
- Transparent deterministic math models (NOT arbitrary ML predictions).
- Clearly distinguishes modeled estimates from measured production telemetry.
- Never invents unconfigured rates without explicit disclosure.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

AWS_INSTANCE_HOURLY_PRICING = {
    "t3.nano": 0.0052,
    "t3.micro": 0.0104,
    "t3.small": 0.0208,
    "t3.medium": 0.0416,
    "t3.large": 0.0832,
    "t3.xlarge": 0.1664,
    "c6i.large": 0.085,
    "c6i.xlarge": 0.170,
    "m6i.large": 0.096,
    "m6i.xlarge": 0.192,
    "db.t3.medium": 0.068,
    "db.m5.large": 0.176,
    "db.m5.xlarge": 0.352,
    "db.r5.large": 0.240,
}

HOURS_PER_MONTH = 730


@dataclass
class SimulationScenarioComparison:
    baseline_summary: dict[str, Any]
    alternative_summary: dict[str, Any]
    cost_difference_monthly: float
    cost_percent_change: float
    availability_improvement_score: float
    recommendation: str
    modeled_assumptions: list[str]
    risk_changes: list[str] = field(default_factory=list)


class CounterfactualSimulator:
    """
    Evaluates counterfactual infrastructure scenarios:
    - EC2 / compute tier resizing & replica count scaling
    - Database Multi-AZ high-availability toggling
    - Redundancy / autoscaling trade-offs
    """

    def compare_compute_scenario(
        self,
        baseline_instance_type: str,
        baseline_count: int,
        alternative_instance_type: str,
        alternative_count: int,
        multi_az: bool = False,
    ) -> SimulationScenarioComparison:
        """Compares baseline vs alternative instance configuration using transparent math."""
        base_known = baseline_instance_type in AWS_INSTANCE_HOURLY_PRICING
        alt_known = alternative_instance_type in AWS_INSTANCE_HOURLY_PRICING

        base_rate = AWS_INSTANCE_HOURLY_PRICING.get(baseline_instance_type, 0.0)
        alt_rate = AWS_INSTANCE_HOURLY_PRICING.get(alternative_instance_type, 0.0)

        base_cost = base_rate * baseline_count * HOURS_PER_MONTH
        alt_cost = alt_rate * alternative_count * HOURS_PER_MONTH

        is_alt_db = alternative_instance_type.startswith("db.")
        if multi_az:
            # RDS Multi-AZ deploys a synchronous standby replica (~2x compute) vs cross-AZ EC2 transfer (~1.15x)
            alt_cost *= 2.0 if is_alt_db and alternative_count == 1 else 1.15

        cost_diff = round(alt_cost - base_cost, 2)
        pct_change = round(((alt_cost - base_cost) / base_cost) * 100, 2) if base_cost > 0 else 0.0

        avail_score = 0.0
        risk_changes: list[str] = []

        if alternative_count > baseline_count:
            avail_score += 25.0
            if baseline_count == 1 and alternative_count >= 2:
                risk_changes.append(
                    f"Reduces Single Point of Failure risk: replica count rises from 1 to {alternative_count}."
                )
            else:
                risk_changes.append(
                    f"Increases horizontal capacity from {baseline_count} to {alternative_count} node(s)."
                )
        elif alternative_count < baseline_count:
            risk_changes.append(
                f"Reduces redundancy headroom from {baseline_count} to {alternative_count} node(s)."
            )

        if multi_az:
            avail_score += 35.0
            risk_changes.append(
                "Improves Availability Zone fault tolerance (modeled Multi-AZ isolation / cross-AZ failover)."
            )
        else:
            risk_changes.append("Single-AZ layout remains exposed to single datacenter zone disruption.")

        if "c6i" in alternative_instance_type or "m6i" in alternative_instance_type:
            avail_score += 15.0
            risk_changes.append("Upgrades workload to current-generation Nitro compute architecture.")

        assumptions = [
            "Modeled using static US-East-1 AWS on-demand rates assuming 730 hours/month.",
            "RDS Multi-AZ on 1 primary instance models 2.0x standby cost; EC2 Multi-AZ models +15% cross-AZ transfer buffer.",
            "Modeled resilience gain is a heuristic architectural score, NOT measured production availability.",
        ]
        if not base_known or not alt_known:
            unknowns = [t for t, k in [(baseline_instance_type, base_known), (alternative_instance_type, alt_known)] if not k]
            assumptions.append(
                f"DISCLOSURE: Instance type(s) {', '.join(unknowns)} not in static reference catalog; treated as $0.00 unpriced rather than invented."
            )

        if not (base_known and alt_known):
            rec = "Partial estimate: one or more selected instance types are absent from the static reference catalog."
        elif cost_diff > 0 and avail_score >= 30:
            rec = f"Acceptable trade-off: Monthly cost increases by ${cost_diff:.2f} ({pct_change:+0.1f}%), yielding a +{avail_score:.0f}% modeled resilience score."
        elif cost_diff < 0:
            rec = f"Cost optimization detected: Saves ${abs(cost_diff):.2f}/mo ({pct_change:+0.1f}%)."
        else:
            rec = "Neutral scenario impact. Validate with chaos testing before deployment."

        return SimulationScenarioComparison(
            baseline_summary={
                "instance_type": baseline_instance_type,
                "instance_count": baseline_count,
                "monthly_cost_usd": round(base_cost, 2),
                "rate_known": base_known,
            },
            alternative_summary={
                "instance_type": alternative_instance_type,
                "instance_count": alternative_count,
                "multi_az": multi_az,
                "monthly_cost_usd": round(alt_cost, 2),
                "rate_known": alt_known,
            },
            cost_difference_monthly=cost_diff,
            cost_percent_change=pct_change,
            availability_improvement_score=avail_score,
            recommendation=rec,
            modeled_assumptions=assumptions,
            risk_changes=risk_changes,
        )
