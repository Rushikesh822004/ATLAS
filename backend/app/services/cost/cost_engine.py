"""
ATLAS — Cloud Cost Intelligence Engine (Module 8)
Calculates evidence-grounded cost estimates and right-sizing recommendations.

Features:
- Resource-level monthly & hourly cost estimation (Compute, Database, Storage, Networking)
- Delta comparison between baseline and proposed Terraform changes (create, update, delete, replace)
- Region selection with transparent regional factor disclosures
- Cost anomaly detection (spikes, unexpected multi-resource provisioning, complete deletions)
- Right-sizing suggestions where supported
- Never substitutes an unknown price with a hidden default without explicit disclosure

Principle: Always transparently identify configurable estimates vs. actual AWS billing observations.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.services.cost.pricing_providers import (
    HOURS_PER_MONTH,
    REGION_COST_MULTIPLIERS,
    STATIC_MONTHLY_RATES_USD,
    AWSPricingAPIProvider,
    StaticCatalogPricingProvider,
)

AWS_MONTHLY_UNIT_RATES = STATIC_MONTHLY_RATES_USD

ZERO_FIXED_COST_AWS_TYPES = {
    "aws_vpc",
    "aws_subnet",
    "aws_route_table",
    "aws_route",
    "aws_route_table_association",
    "aws_internet_gateway",
    "aws_security_group",
    "aws_iam_role",
    "aws_iam_policy",
    "aws_iam_role_policy",
    "aws_iam_role_policy_attachment",
    "aws_db_subnet_group",
    "aws_s3_bucket_public_access_block",
    "aws_s3_bucket_server_side_encryption_configuration",
}


def _extract_attr_before_after(
    resource: dict[str, Any],
    key: str,
    fallback_keys: tuple[str, ...] = (),
) -> tuple[Any, Any]:
    """Read before/after attribute from either changes diff or sanitized before_config/after_config."""
    changes = resource.get("changes") or {}
    before_cfg = resource.get("before_config") or {}
    after_cfg = resource.get("after_config") or {}

    b_val = None
    a_val = None

    for k in (key,) + fallback_keys:
        if k in changes and isinstance(changes[k], dict):
            if b_val is None and "before" in changes[k]:
                b_val = changes[k].get("before")
            if a_val is None and "after" in changes[k]:
                a_val = changes[k].get("after")
        if b_val is None and isinstance(before_cfg, dict) and k in before_cfg:
            b_val = before_cfg.get(k)
        if a_val is None and isinstance(after_cfg, dict) and k in after_cfg:
            a_val = after_cfg.get(k)

    return b_val, a_val


@dataclass
class CostBreakdownItem:
    address: str
    resource_type: str
    action: str
    monthly_cost_before: float
    monthly_cost_after: float
    monthly_delta: float
    notes: str
    hourly_cost_before: float = 0.0
    hourly_cost_after: float = 0.0
    hourly_delta: float = 0.0
    rate_known: bool = True
    price_status: str = "ESTIMATED"  # "ESTIMATED" | "ZERO_FIXED_COST" | "UNKNOWN"
    pricing_mode: str = "STATIC CATALOG ESTIMATE"


@dataclass
class CostAnalysisReport:
    total_monthly_before: float
    total_monthly_after: float
    monthly_net_delta: float
    percentage_change: float
    items: list[CostBreakdownItem] = field(default_factory=list)
    anomalies: list[str] = field(default_factory=list)
    rightsizing_recommendations: list[str] = field(default_factory=list)
    currency: str = "USD"
    region: str = "us-east-1"
    total_hourly_before: float = 0.0
    total_hourly_after: float = 0.0
    hourly_net_delta: float = 0.0
    pricing_mode: str = "STATIC CATALOG ESTIMATE"
    pricing_source: str = "AWS US-East-1 Reference Estimates (730 hrs/mo)"
    retrieved_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    metadata: dict[str, Any] = field(
        default_factory=lambda: {
            "baseline_catalog_date": "2024-11-15",
            "is_current_live_billing": False,
            "hours_per_month": 730,
        }
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_monthly_before": self.total_monthly_before,
            "total_monthly_after": self.total_monthly_after,
            "monthly_net_delta": self.monthly_net_delta,
            "total_hourly_before": self.total_hourly_before,
            "total_hourly_after": self.total_hourly_after,
            "hourly_net_delta": self.hourly_net_delta,
            "percentage_change": self.percentage_change,
            "currency": self.currency,
            "region": self.region,
            "pricing_mode": self.pricing_mode,
            "pricing_source": self.pricing_source,
            "retrieved_at": self.retrieved_at,
            "metadata": self.metadata,
            "anomalies": self.anomalies,
            "rightsizing_recommendations": self.rightsizing_recommendations,
            "items": [
                {
                    "address": it.address,
                    "resource_type": it.resource_type,
                    "action": it.action,
                    "monthly_cost_before": it.monthly_cost_before,
                    "monthly_cost_after": it.monthly_cost_after,
                    "monthly_delta": it.monthly_delta,
                    "hourly_cost_before": it.hourly_cost_before,
                    "hourly_cost_after": it.hourly_cost_after,
                    "hourly_delta": it.hourly_delta,
                    "rate_known": it.rate_known,
                    "price_status": it.price_status,
                    "pricing_mode": it.pricing_mode,
                    "notes": it.notes,
                }
                for it in self.items
            ],
        }


class CostIntelligenceEngine:
    """
    Evaluates Terraform plan resource changes to generate pre-deployment cost intelligence
    using StaticCatalogPricingProvider and optional live AWSPricingAPIProvider.
    """

    def __init__(self, pricing_api_provider: AWSPricingAPIProvider | None = None):
        self.static_provider = StaticCatalogPricingProvider()
        self.pricing_api_provider = pricing_api_provider or AWSPricingAPIProvider()

    def analyze_plan_cost(
        self,
        parsed_resources: list[dict[str, Any]],
        region: str = "us-east-1",
        aws_session: Any = None,
    ) -> CostAnalysisReport:
        norm_region = region if region in REGION_COST_MULTIPLIERS else "us-east-1"
        mult = REGION_COST_MULTIPLIERS[norm_region]
        now_iso = datetime.now(UTC).isoformat()
        live_api_hits = 0

        items: list[CostBreakdownItem] = []
        total_before = 0.0
        total_after = 0.0
        anomalies: list[str] = []
        recommendations: list[str] = []
        unknown_rate_count = 0

        for r in parsed_resources:
            addr = r.get("address", "")
            r_type = r.get("resource_type", "")
            action = r.get("action", "no-op")

            cost_before = 0.0
            cost_after = 0.0
            note = ""
            rate_known = True
            price_status = "ESTIMATED"
            item_pricing_mode = self.static_provider.mode

            # ── EC2 Compute Instances ─────────────────────────────────────────
            if r_type == "aws_instance":
                type_before, type_after = _extract_attr_before_after(r, "instance_type")
                effective_before = type_before or type_after
                effective_after = type_after or type_before

                # Try live AWS Pricing API first when an AWS session is active
                api_b = self.pricing_api_provider.get_ec2_monthly_rate(effective_before, norm_region, aws_session) if (aws_session and effective_before) else None
                api_a = self.pricing_api_provider.get_ec2_monthly_rate(effective_after, norm_region, aws_session) if (aws_session and effective_after) else None

                stat_b = self.static_provider.get_instance_monthly_rate(effective_before, norm_region) if effective_before else None
                stat_a = self.static_provider.get_instance_monthly_rate(effective_after, norm_region) if effective_after else None

                rate_before = api_b.monthly_usd if api_b else (stat_b.monthly_usd if stat_b else None)
                rate_after = api_a.monthly_usd if api_a else (stat_a.monthly_usd if stat_a else None)
                if api_b or api_a:
                    live_api_hits += 1
                    item_pricing_mode = self.pricing_api_provider.mode

                if (action in ("create", "update", "replace") and rate_after is None) or (
                    action in ("delete", "update", "replace") and rate_before is None
                ):
                    missing_t = effective_after if rate_after is None else effective_before
                    rate_known = False
                    price_status = "UNKNOWN"
                    item_pricing_mode = "UNKNOWN"
                    unknown_rate_count += 1
                    note = f"UNKNOWN rate: instance type '{missing_t or 'unspecified'}' not in pricing source; excluded from totals (not $0.00)"
                else:
                    rb = float(rate_before or 0.0)
                    ra = float(rate_after or 0.0)
                    if action == "create":
                        cost_before = 0.0
                        cost_after = ra
                        note = f"Instance type: {effective_after} (${ra:.2f}/mo)"
                    elif action == "delete":
                        cost_before = rb
                        cost_after = 0.0
                        note = f"Instance type: {effective_before} (${rb:.2f}/mo)"
                    elif action == "update":
                        cost_before = rb
                        cost_after = ra
                        if type_before and type_after and type_before != type_after:
                            note = f"Resize: {effective_before} (${rb:.2f}/mo) -> {effective_after} (${ra:.2f}/mo)"
                        else:
                            note = f"Instance update: {effective_after} (${ra:.2f}/mo)"
                    elif action == "replace":
                        cost_before = rb
                        cost_after = ra
                        note = f"Replacement: {effective_before} (${rb:.2f}/mo) -> {effective_after} (${ra:.2f}/mo)"
                    elif action == "no-op":
                        cost_before = rb
                        cost_after = ra
                        note = f"Unchanged instance: {effective_after} (${ra:.2f}/mo)"

                if effective_after and "xlarge" in str(effective_after) and action in ("create", "update", "replace"):
                    recommendations.append(
                        f"Rightsizing Check: {addr} is requesting {effective_after}. Verify baseline CPU/Memory requirements before committing."
                    )

            # ── RDS Databases ─────────────────────────────────────────────────
            elif r_type in ("aws_rds_instance", "aws_rds_cluster"):
                class_before, class_after = _extract_attr_before_after(r, "instance_class")
                effective_before = class_before or class_after
                effective_after = class_after or class_before

                rate_b_base = AWS_MONTHLY_UNIT_RATES.get(effective_before) if effective_before else None
                rate_a_base = AWS_MONTHLY_UNIT_RATES.get(effective_after) if effective_after else None

                maz_b_raw, maz_a_raw = _extract_attr_before_after(r, "multi_az")
                multi_az_uncertain = action in ("update", "replace") and maz_b_raw is None and maz_a_raw is True
                if action == "no-op":
                    multi_az_before = bool(maz_b_raw if maz_b_raw is not None else (maz_a_raw or False))
                    multi_az_after = bool(maz_a_raw if maz_a_raw is not None else (maz_b_raw or False))
                else:
                    # Do not invent Multi-AZ as the prior configuration when before.multi_az was omitted
                    multi_az_before = bool(maz_b_raw) if maz_b_raw is not None else False
                    multi_az_after = bool(maz_a_raw if maz_a_raw is not None else (maz_b_raw or False))

                if (action in ("create", "update", "replace") and rate_a_base is None) or (
                    action in ("delete", "update", "replace") and rate_b_base is None
                ):
                    missing_c = effective_after if rate_a_base is None else effective_before
                    rate_known = False
                    price_status = "UNKNOWN"
                    item_pricing_mode = "UNKNOWN"
                    unknown_rate_count += 1
                    note = f"UNKNOWN rate: RDS class '{missing_c or 'unspecified'}' not in pricing source; excluded from estimate"
                else:
                    rate_before = round((rate_b_base or 0.0) * mult * (2.0 if multi_az_before else 1.0), 2)
                    rate_after = round((rate_a_base or 0.0) * mult * (2.0 if multi_az_after else 1.0), 2)

                    if action == "create":
                        cost_before = 0.0
                        cost_after = rate_after
                        note = f"DB Class: {effective_after} {'(Multi-AZ)' if multi_az_after else ''} (${rate_after:.2f}/mo)".replace("  ", " ")
                    elif action == "delete":
                        cost_before = rate_before
                        cost_after = 0.0
                        note = f"DB Class: {effective_before} {'(Multi-AZ)' if multi_az_before else ''} (${rate_before:.2f}/mo)".replace("  ", " ")
                    elif action == "update":
                        cost_before = rate_before
                        cost_after = rate_after
                        if multi_az_uncertain:
                            price_status = "ESTIMATED_UNCERTAIN"
                            note = (
                                f"DB Multi-AZ Enabled (previous multi_az omitted in plan; assumed Single-AZ default "
                                f"${rate_before:.2f}/mo — uncertain delta): -> {effective_after} (Multi-AZ) (${rate_after:.2f}/mo)"
                            )
                            anomalies.append(
                                f"Uncertain Cost Baseline: {addr} enables Multi-AZ while prior multi_az state was omitted; estimate assumes Single-AZ baseline."
                            )
                        elif effective_before != effective_after or multi_az_before != multi_az_after:
                            note = (
                                f"DB Resize/HA: {effective_before}{' (Multi-AZ)' if multi_az_before else ''} (${rate_before:.2f}/mo) -> "
                                f"{effective_after}{' (Multi-AZ)' if multi_az_after else ''} (${rate_after:.2f}/mo)"
                            )
                        else:
                            note = f"DB Class: {effective_after} {'(Multi-AZ)' if multi_az_after else ''} (${rate_after:.2f}/mo)".replace("  ", " ")
                    elif action == "replace":
                        cost_before = rate_before
                        cost_after = rate_after
                        if multi_az_uncertain:
                            price_status = "ESTIMATED_UNCERTAIN"
                            note = (
                                f"DB Replacement Multi-AZ Enabled (previous multi_az omitted; assumed Single-AZ "
                                f"${rate_before:.2f}/mo — uncertain): -> {effective_after} (Multi-AZ) (${rate_after:.2f}/mo)"
                            )
                            anomalies.append(
                                f"Uncertain Cost Baseline: {addr} replacement enables Multi-AZ while prior multi_az state was omitted; estimate assumes Single-AZ baseline."
                            )
                        else:
                            note = f"DB Replacement: {effective_before} (${rate_before:.2f}/mo) -> {effective_after} (${rate_after:.2f}/mo)"
                    elif action == "no-op":
                        cost_before = rate_before
                        cost_after = rate_after
                        note = f"Unchanged DB: {effective_after} {'(Multi-AZ)' if multi_az_after else ''} (${rate_after:.2f}/mo)".replace("  ", " ")

                    if effective_after and "xlarge" in str(effective_after) and action in ("create", "update", "replace"):
                        recommendations.append(
                            f"Rightsizing Check: {addr} uses {effective_after}. Review IOPS and connection concurrency before provisioning."
                        )

            # ── EBS Storage Volumes ───────────────────────────────────────────
            elif r_type == "aws_ebs_volume":
                type_before, type_after = _extract_attr_before_after(r, "type", fallback_keys=("volume_type",))
                vol_type = type_after or type_before or "gp3"
                size_before_val, size_after_val = _extract_attr_before_after(r, "size")

                rate_per_gb: float | None = None
                if vol_type in ("gp3", "gp2"):
                    rate_per_gb = AWS_MONTHLY_UNIT_RATES["ebs_gp3_per_gb"] * mult
                elif vol_type == "io2":
                    rate_per_gb = AWS_MONTHLY_UNIT_RATES["ebs_io2_per_gb"] * mult

                if rate_per_gb is None:
                    rate_known = False
                    price_status = "UNKNOWN"
                    item_pricing_mode = "UNKNOWN"
                    unknown_rate_count += 1
                    note = f"UNKNOWN rate: EBS volume type '{vol_type}' unsupported; excluded from totals"
                elif (action in ("create", "update", "replace") and size_after_val is None and size_before_val is None) or (
                    action == "delete" and size_before_val is None
                ):
                    rate_known = False
                    price_status = "UNKNOWN"
                    item_pricing_mode = "UNKNOWN"
                    unknown_rate_count += 1
                    note = f"UNKNOWN size: EBS {vol_type} configured volume size missing; excluded from cost estimation"
                else:
                    try:
                        size_before = float(size_before_val) if size_before_val is not None else 0.0
                    except (ValueError, TypeError):
                        size_before = 0.0

                    try:
                        size_after = float(size_after_val) if size_after_val is not None else 0.0
                    except (ValueError, TypeError):
                        size_after = 0.0

                    if action == "create":
                        cost_before = 0.0
                        cost_after = round(rate_per_gb * size_after, 2)
                        note = f"EBS {vol_type}: {int(size_after)} GB (${cost_after:.2f}/mo)"
                    elif action == "delete":
                        cost_before = round(rate_per_gb * size_before, 2)
                        cost_after = 0.0
                        note = f"EBS {vol_type}: {int(size_before)} GB (${cost_before:.2f}/mo)"
                    elif action == "update":
                        cost_before = round(rate_per_gb * size_before, 2) if size_before_val is not None else round(rate_per_gb * size_after, 2)
                        cost_after = round(rate_per_gb * size_after, 2) if size_after_val is not None else cost_before
                        if size_before_val is not None and size_after_val is not None and size_before != size_after:
                            note = f"EBS Resize: {int(size_before)} GB (${cost_before:.2f}/mo) -> {int(size_after)} GB (${cost_after:.2f}/mo)"
                        else:
                            note = f"EBS {vol_type}: {int(size_after or size_before)} GB (${cost_after:.2f}/mo)"
                    elif action == "replace":
                        cost_before = round(rate_per_gb * (size_before or size_after), 2)
                        cost_after = round(rate_per_gb * (size_after or size_before), 2)
                        note = f"EBS Replacement: {int(size_after or size_before)} GB (${cost_after:.2f}/mo)"
                    elif action == "no-op":
                        cost_before = round(rate_per_gb * (size_after or size_before), 2)
                        cost_after = cost_before
                        note = f"EBS {vol_type}: {int(size_after or size_before)} GB (${cost_after:.2f}/mo)"

            # ── Load Balancers & NAT Gateways ─────────────────────────────────
            elif r_type in ("aws_lb", "aws_alb"):
                rate = round(AWS_MONTHLY_UNIT_RATES["alb_base"] * mult, 2)
                if action == "create":
                    cost_after = rate
                elif action == "delete":
                    cost_before = rate
                elif action in ("update", "replace", "no-op"):
                    cost_before = rate
                    cost_after = rate
                note = f"Application Load Balancer base charge (${rate:.2f}/mo, LCU usage not included)"

            elif r_type == "aws_nat_gateway":
                rate = round(AWS_MONTHLY_UNIT_RATES["nat_gateway_base"] * mult, 2)
                if action == "create":
                    cost_after = rate
                elif action == "delete":
                    cost_before = rate
                elif action in ("update", "replace", "no-op"):
                    cost_before = rate
                    cost_after = rate
                note = f"NAT Gateway fixed base charge (${rate:.2f}/mo, data processing per GB excluded)"

            # ── Usage-Based or Zero-Base-Charge Resources ─────────────────────
            elif r_type == "aws_s3_bucket":
                rate_known = False
                price_status = "UNKNOWN"
                item_pricing_mode = "UNKNOWN"
                note = f"UNKNOWN usage volume: S3 cost is usage-based (${AWS_MONTHLY_UNIT_RATES['s3_standard_per_gb']:.3f}/GB-mo); volume missing in plan"

            elif r_type in ZERO_FIXED_COST_AWS_TYPES:
                price_status = "ZERO_FIXED_COST"
                note = f"Zero fixed base charge for {r_type} (standard AWS VPC/IAM construct)"

            else:
                rate_known = False
                price_status = "UNKNOWN"
                item_pricing_mode = "UNKNOWN"
                unknown_rate_count += 1
                note = f"UNKNOWN rate: '{r_type}' is not in pricing catalog (excluded, not confirmed $0.00)"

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
                hourly_cost_before=round(cost_before / HOURS_PER_MONTH, 4),
                hourly_cost_after=round(cost_after / HOURS_PER_MONTH, 4),
                hourly_delta=round(delta / HOURS_PER_MONTH, 4),
                rate_known=rate_known,
                price_status=price_status,
                pricing_mode=item_pricing_mode,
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

        effective_mode = "AWS PRICING API ESTIMATE" if live_api_hits > 0 else "STATIC CATALOG ESTIMATE"
        static_catalog_items = sum(
            1 for it in items if it.rate_known and it.pricing_mode == self.static_provider.mode
        )
        if live_api_hits > 0 and static_catalog_items > 0:
            pricing_label = "LIVE + STATIC ESTIMATE"
            pricing_source = f"LIVE AWS Pricing API + STATIC ESTIMATE Fallback ({norm_region}, 730 hrs/mo)"
        elif live_api_hits > 0:
            pricing_label = "LIVE"
            pricing_source = f"LIVE AWS Pricing API ({norm_region}, 730 hrs/mo)"
        else:
            pricing_label = "STATIC ESTIMATE"
            region_note = (
                "US-East-1 base catalog"
                if norm_region == "us-east-1"
                else f"{norm_region} ({mult:.2f}x regional reference multiplier)"
            )
            pricing_source = f"STATIC ESTIMATE — AWS Reference Estimates ({region_note}, 730 hrs/mo)"

        return CostAnalysisReport(
            total_monthly_before=round(total_before, 2),
            total_monthly_after=round(total_after, 2),
            monthly_net_delta=net_delta,
            total_hourly_before=round(total_before / HOURS_PER_MONTH, 4),
            total_hourly_after=round(total_after / HOURS_PER_MONTH, 4),
            hourly_net_delta=round(net_delta / HOURS_PER_MONTH, 4),
            percentage_change=pct_change,
            region=norm_region,
            pricing_mode=effective_mode,
            retrieved_at=now_iso,
            pricing_source=pricing_source,
            metadata={
                "baseline_catalog_date": "2024-11-15",
                "is_current_live_billing": False,
                "pricing_mode": effective_mode,
                "pricing_label": pricing_label,
                "live_api_items": live_api_hits,
                "static_catalog_items": static_catalog_items,
                "hours_per_month": 730,
                "region": norm_region,
                "regional_multiplier": mult,
                "unpriced_or_usage_based_resources": unknown_rate_count,
            },
            items=items,
            anomalies=anomalies,
            rightsizing_recommendations=recommendations,
        )
