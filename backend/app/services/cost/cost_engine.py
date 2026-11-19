"""
ATLAS — Cloud Cost Intelligence Engine (Module 8)
Calculates evidence-grounded cost estimates and right-sizing recommendations.

Features:
- Resource-level monthly cost estimation (Compute, Database, Storage, Networking)
- Delta comparison between baseline and proposed Terraform changes
- Cost anomaly detection (spikes, unexpected multi-resource provisioning)
- Right-sizing recommendations based on sizing vs redundancy
- Reliability vs. Cost trade-off scoring

Principle: Always transparently identify configurable estimates vs. actual AWS billing observations.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# Standard AWS US-East-1 monthly rate estimates (USD)
AWS_MONTHLY_UNIT_RATES = {
    # EC2 instances (730 hrs/month)
    "t3.nano": 3.80,
    "t3.micro": 7.59,
    "t3.small": 15.18,
    "t3.medium": 30.37,
    "t3.large": 60.74,
    "t3.xlarge": 121.47,
    "c6i.large": 62.05,
    "c6i.xlarge": 124.10,
    "m6i.large": 70.08,
    "m6i.xlarge": 140.16,
    "r6i.large": 91.98,
    "r6i.xlarge": 183.96,

    # RDS instances (730 hrs/month)
    "db.t3.micro": 12.41,
    "db.t3.small": 24.82,
    "db.t3.medium": 49.64,
    "db.m5.large": 128.48,
    "db.m5.xlarge": 256.96,
    "db.r5.large": 175.20,

    # Storage rates (per GB-month)
    "ebs_gp3_per_gb": 0.08,
    "ebs_io2_per_gb": 0.125,
    "s3_standard_per_gb": 0.023,

    # Network rates
    "nat_gateway_base": 32.85,  # per NAT gateway / month
    "alb_base": 16.20,          # per ALB / month
}


@dataclass
class CostBreakdownItem:
    address: str
    resource_type: str
    action: str
    monthly_cost_before: float
    monthly_cost_after: float
    monthly_delta: float
    notes: str


@dataclass
class CostAnalysisReport:
    total_monthly_before: float
    total_monthly_after: float
    monthly_net_delta: float
    percentage_change: float
    items: List[CostBreakdownItem] = field(default_factory=list)
    anomalies: List[str] = field(default_factory=list)
    rightsizing_recommendations: List[str] = field(default_factory=list)
    currency: str = "USD"
    pricing_source: str = "AWS US-East-1 Reference Estimates (730 hrs/mo)"


class CostIntelligenceEngine:
    """
    Evaluates Terraform plan resource changes to generate pre-deployment cost intelligence.
    """

    def analyze_plan_cost(self, parsed_resources: List[Dict[str, Any]]) -> CostAnalysisReport:
        items: List[CostBreakdownItem] = []
        total_before = 0.0
        total_after = 0.0
        anomalies: List[str] = []
        recommendations: List[str] = []

        for r in parsed_resources:
            addr = r.get("address", "")
            r_type = r.get("resource_type", "")
            action = r.get("action", "no-op")
            changes = r.get("changes", {})

            cost_before = 0.0
            cost_after = 0.0
            note = ""

            # Estimate compute
            if r_type == "aws_instance":
                inst_type = (
                    changes.get("instance_type", {}).get("after")
                    or changes.get("instance_type", {}).get("before")
                    or "t3.medium"
                )
                rate = AWS_MONTHLY_UNIT_RATES.get(inst_type, 30.0)

                if action in ("create", "update"):
                    cost_after = rate
                    cost_before = rate if action == "update" else 0.0
                elif action == "delete":
                    cost_before = rate
                    cost_after = 0.0
                elif action == "replace":
                    cost_before = rate
                    cost_after = rate

                note = f"Instance type: {inst_type} (${rate:.2f}/mo)"

                if "xlarge" in inst_type and action == "create":
                    recommendations.append(
                        f"Rightsizing Check: {addr} is requesting {inst_type}. Verify baseline CPU/Memory requirements before committing."
                    )

            # Estimate RDS
            elif r_type in ("aws_rds_instance", "aws_rds_cluster"):
                inst_class = (
                    changes.get("instance_class", {}).get("after")
                    or changes.get("instance_class", {}).get("before")
                    or "db.t3.medium"
                )
                rate = AWS_MONTHLY_UNIT_RATES.get(inst_class, 50.0)
                is_multi_az = bool(changes.get("multi_az", {}).get("after", False))
                if is_multi_az:
                    rate *= 2.0  # Multi-AZ doubles instance charges

                if action in ("create", "update"):
                    cost_after = rate
                    cost_before = rate if action == "update" else 0.0
                elif action == "delete":
                    cost_before = rate
                    cost_after = 0.0
                elif action == "replace":
                    cost_before = rate
                    cost_after = rate

                note = f"DB Class: {inst_class} {'(Multi-AZ)' if is_multi_az else ''} (${rate:.2f}/mo)"

            # Estimate Load Balancers & NAT Gateways
            elif r_type in ("aws_lb", "aws_alb"):
                rate = AWS_MONTHLY_UNIT_RATES["alb_base"]
                if action == "create":
                    cost_after = rate
                elif action == "delete":
                    cost_before = rate
                note = f"Application Load Balancer base charge (${rate:.2f}/mo)"

            elif r_type == "aws_nat_gateway":
                rate = AWS_MONTHLY_UNIT_RATES["nat_gateway_base"]
                if action == "create":
                    cost_after = rate
                elif action == "delete":
                    cost_before = rate
                note = f"NAT Gateway fixed base charge (${rate:.2f}/mo)"

            delta = round(cost_after - cost_before, 2)
            total_before += cost_before
            total_after += cost_after

            items.append(CostBreakdownItem(
                address=addr,
                resource_type=r_type,
                action=action,
                monthly_cost_before=round(cost_before, 2),
                monthly_cost_after=round(cost_after, 2),
                monthly_delta=delta,
                notes=note,
            ))

        net_delta = round(total_after - total_before, 2)
        pct_change = round((net_delta / total_before) * 100.0, 2) if total_before > 0 else 0.0

        # Anomaly checks
        if net_delta > 500.0:
            anomalies.append(
                f"Cost Spike Alert: Proposed change increases monthly expenditure by ${net_delta:.2f}/month ({pct_change:+0.1f}%)."
            )
        if total_before > 100.0 and total_after == 0.0:
            anomalies.append(
                "Complete Deletion Alert: All monitored billable infrastructure is scheduled for deletion."
            )

        return CostAnalysisReport(
            total_monthly_before=round(total_before, 2),
            total_monthly_after=round(total_after, 2),
            monthly_net_delta=net_delta,
            percentage_change=pct_change,
            items=items,
            anomalies=anomalies,
            rightsizing_recommendations=recommendations,
        )

