"""
ATLAS — Counterfactual Simulation Engine (Module 4)
Allows cloud engineers to model and compare alternative infrastructure scenarios
prior to committing changes.

Examples:
- Changing compute instance types (t3.medium -> c6i.xlarge)
- Enabling Multi-AZ redundancy on databases
- Modifying autoscaling group capacity limits
- Evaluating monthly cloud cost impact vs. availability gains

Principle: Clearly distinguishes modeled estimates from measured experimental outcomes.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


# Baseline AWS hourly pricing estimates (configurable / regional)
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
}

HOURS_PER_MONTH = 730


@dataclass
class SimulationScenarioComparison:
    baseline_summary: Dict[str, Any]
    alternative_summary: Dict[str, Any]
    cost_difference_monthly: float
    cost_percent_change: float
    availability_improvement_score: float
    recommendation: str
    modeled_assumptions: List[str]


class CounterfactualSimulator:
    """
    Evaluates scenario permutations:
    Input: Baseline configuration vs. Alternative configuration
    Output: Comparative trade-off analysis (Cost, Availability, Failure Probability)
    """

    def compare_compute_scenario(
        self,
        baseline_instance_type: str,
        baseline_count: int,
        alternative_instance_type: str,
        alternative_count: int,
        multi_az: bool = False,
    ) -> SimulationScenarioComparison:
        """
        Compares EC2 / ECS compute tier changes.
        """
        base_rate = AWS_INSTANCE_HOURLY_PRICING.get(baseline_instance_type, 0.05)
        alt_rate = AWS_INSTANCE_HOURLY_PRICING.get(alternative_instance_type, 0.05)

        base_cost = base_rate * baseline_count * HOURS_PER_MONTH
        alt_cost = alt_rate * alternative_count * HOURS_PER_MONTH
        if multi_az:
            alt_cost *= 1.15  # Account for cross-AZ data transfer buffer

        cost_diff = round(alt_cost - base_cost, 2)
        pct_change = round(((alt_cost - base_cost) / base_cost) * 100, 2) if base_cost > 0 else 0.0

        # Availability score calculation based on redundancy and sizing
        avail_score = 0.0
        if alternative_count > baseline_count:
            avail_score += 25.0
        if multi_az:
            avail_score += 35.0
        if "c6i" in alternative_instance_type or "m6i" in alternative_instance_type:
            avail_score += 15.0

        assumptions = [
            f"Modeled using standard US-East-1 AWS on-demand rates (730 hrs/month).",
            f"Assumes steady-state utilization without spot termination disruptions.",
            f"Predicted outcomes are simulated mathematical models, not measured live telemetry.",
        ]

        if cost_diff > 0 and avail_score >= 30:
            rec = f"Acceptable trade-off: Monthly cost increases by ${cost_diff:.2f} ({pct_change:+0.1f}%), yielding a +{avail_score:.0f}% higher resilience profile."
        elif cost_diff < 0:
            rec = f"Cost optimization detected: Saves ${abs(cost_diff):.2f}/mo ({pct_change:+0.1f}%)."
        else:
            rec = "Neutral scenario impact. Validate with chaos load testing before deployment."

        return SimulationScenarioComparison(
            baseline_summary={
                "instance_type": baseline_instance_type,
                "instance_count": baseline_count,
                "monthly_cost_usd": round(base_cost, 2),
            },
            alternative_summary={
                "instance_type": alternative_instance_type,
                "instance_count": alternative_count,
                "multi_az": multi_az,
                "monthly_cost_usd": round(alt_cost, 2),
            },
            cost_difference_monthly=cost_diff,
            cost_percent_change=pct_change,
            availability_improvement_score=avail_score,
            recommendation=rec,
            modeled_assumptions=assumptions,
        )

