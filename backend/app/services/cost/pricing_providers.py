"""
ATLAS — Provider-Based AWS Pricing & Billing Architecture (Module 08 / Section 7)
Supports three cleanly separated data sources:
  1. STATIC CATALOG ESTIMATE   (offline US-East-1 reference rates + regional multipliers)
  2. AWS PRICING API ESTIMATE  (live AWS Price List Query API with TTL cache)
  3. ACTUAL AWS BILLING DATA   (read-only AWS Cost Explorer actual historical spend)
Never presents an estimate as actual billing, and marks unpriced rates as UNKNOWN.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

HOURS_PER_MONTH = 730.0


def _client_with_timeout(aws_session: Any, service_name: str, region_name: str) -> Any:
    """Create a Boto3 client with short bounded network timeouts, falling back cleanly for mocks."""
    try:
        from botocore.config import Config
        return aws_session.client(
            service_name,
            region_name=region_name,
            config=Config(connect_timeout=4, read_timeout=6, retries={"max_attempts": 1}),
        )
    except TypeError:
        return aws_session.client(service_name, region_name=region_name)

STATIC_MONTHLY_RATES_USD = {
    # EC2 instances (730 hrs/month US-East-1 reference)
    "t3.nano": 3.80,
    "t3.micro": 7.59,
    "t3.small": 15.18,
    "t3.medium": 30.37,
    "t3.large": 60.74,
    "t3.xlarge": 121.47,
    "c6i.large": 62.05,
    "c6i.xlarge": 124.10,
    "m5.2xlarge": 280.32,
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
    # Storage (per GB-month)
    "ebs_gp3_per_gb": 0.08,
    "ebs_io2_per_gb": 0.125,
    "s3_standard_per_gb": 0.023,
    # Network fixed bases
    "nat_gateway_base": 32.85,
    "alb_base": 16.20,
}

REGION_COST_MULTIPLIERS = {
    "us-east-1": 1.00,
    "us-east-2": 1.00,
    "us-west-2": 1.00,
    "eu-west-1": 1.08,
    "eu-central-1": 1.12,
    "ap-south-1": 1.05,
    "ap-southeast-1": 1.10,
}

AWS_REGION_LONG_NAMES = {
    "us-east-1": "US East (N. Virginia)",
    "us-east-2": "US East (Ohio)",
    "us-west-2": "US West (Oregon)",
    "eu-west-1": "EU (Ireland)",
    "eu-central-1": "EU (Frankfurt)",
    "ap-south-1": "Asia Pacific (Mumbai)",
    "ap-southeast-1": "Asia Pacific (Singapore)",
}


@dataclass
class PriceQuote:
    unit_key: str
    monthly_usd: float | None
    pricing_mode: str  # "STATIC CATALOG ESTIMATE" | "AWS PRICING API ESTIMATE" | "UNKNOWN"
    unit_description: str
    retrieved_at: str
    source_detail: str


class StaticCatalogPricingProvider:
    """Offline static AWS reference pricing provider (2024-11-15 baseline)."""

    mode = "STATIC CATALOG ESTIMATE"
    catalog_date = "2024-11-15"

    def get_instance_monthly_rate(self, instance_type: str, region: str = "us-east-1") -> PriceQuote:
        now_iso = datetime.now(UTC).isoformat()
        factor = REGION_COST_MULTIPLIERS.get(region, 1.0)
        base = STATIC_MONTHLY_RATES_USD.get(instance_type)
        if base is None:
            return PriceQuote(
                unit_key=instance_type,
                monthly_usd=None,
                pricing_mode="UNKNOWN",
                unit_description="UNKNOWN",
                retrieved_at=now_iso,
                source_detail=f"Instance type '{instance_type}' not present in static catalog.",
            )
        return PriceQuote(
            unit_key=instance_type,
            monthly_usd=round(base * factor, 2),
            pricing_mode=self.mode,
            unit_description=f"730 hrs/month @ {region} ({factor:.2f}x)",
            retrieved_at=now_iso,
            source_detail=f"Static US-East-1 reference catalog dated {self.catalog_date} (factor {factor:.2f}x for {region})",
        )


class AWSPricingAPIProvider:
    """
    Live AWS Price List Query API provider with in-memory TTL caching.
    Falls back explicitly cleanly if Boto3 credentials or Pricing API are unavailable.
    """

    mode = "AWS PRICING API ESTIMATE"

    def __init__(self, cache_ttl_seconds: int = 3600):
        self._cache: dict[tuple[str, str], tuple[float, PriceQuote]] = {}
        self._ttl = cache_ttl_seconds

    def get_ec2_monthly_rate(
        self,
        instance_type: str,
        region: str = "us-east-1",
        aws_session: Any = None,
    ) -> PriceQuote | None:
        cache_key = (instance_type, region)
        cached = self._cache.get(cache_key)
        if cached and (time.time() - cached[0]) < self._ttl:
            return cached[1]

        if aws_session is None or region not in AWS_REGION_LONG_NAMES:
            return None

        try:
            # AWS Price List API endpoint lives in us-east-1
            pricing = _client_with_timeout(aws_session, "pricing", "us-east-1")
            resp = pricing.get_products(
                ServiceCode="AmazonEC2",
                Filters=[
                    {"Type": "TERM_MATCH", "Field": "instanceType", "Value": instance_type},
                    {"Type": "TERM_MATCH", "Field": "location", "Value": AWS_REGION_LONG_NAMES[region]},
                    {"Type": "TERM_MATCH", "Field": "operatingSystem", "Value": "Linux"},
                    {"Type": "TERM_MATCH", "Field": "tenancy", "Value": "Shared"},
                    {"Type": "TERM_MATCH", "Field": "preInstalledSw", "Value": "NA"},
                    {"Type": "TERM_MATCH", "Field": "capacitystatus", "Value": "Used"},
                ],
                MaxResults=1,
            )
            price_list = resp.get("PriceList") or []
            if not price_list:
                return None

            product = json.loads(price_list[0]) if isinstance(price_list[0], str) else price_list[0]
            on_demand = (product.get("terms") or {}).get("OnDemand") or {}
            hourly_usd: float | None = None
            for term_val in on_demand.values():
                for dim_val in (term_val.get("priceDimensions") or {}).values():
                    usd_str = (dim_val.get("pricePerUnit") or {}).get("USD")
                    if usd_str is not None:
                        hourly_usd = float(usd_str)
                        break
                if hourly_usd is not None:
                    break

            if hourly_usd is None:
                return None

            quote = PriceQuote(
                unit_key=instance_type,
                monthly_usd=round(hourly_usd * HOURS_PER_MONTH, 2),
                pricing_mode=self.mode,
                unit_description=f"${hourly_usd:.4f}/hr x 730 hrs/month ({region})",
                retrieved_at=datetime.now(UTC).isoformat(),
                source_detail=f"Live AWS Pricing Query API (AmazonEC2 on-demand Linux, {region})",
            )
            self._cache[cache_key] = (time.time(), quote)
            return quote
        except Exception:
            return None


class AWSCostExplorerProvider:
    """Read-only actual AWS billing lookup via AWS Cost Explorer (`ce:GetCostAndUsage`)."""

    mode = "ACTUAL AWS BILLING DATA"

    def fetch_last_30_days(self, aws_session: Any) -> dict[str, Any]:
        now = datetime.now(UTC).date()
        start = (now - timedelta(days=30)).isoformat()
        end = now.isoformat()
        if aws_session is None:
            return {
                "available": False,
                "pricing_mode": "NOT CONNECTED",
                "reason": "Connect an authorized read-only AWS account to query Cost Explorer billing.",
                "services": [],
                "total_usd": None,
            }
        try:
            ce = _client_with_timeout(aws_session, "ce", "us-east-1")
            resp = ce.get_cost_and_usage(
                TimePeriod={"Start": start, "End": end},
                Granularity="MONTHLY",
                Metrics=["UnblendedCost"],
                GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
            )
            service_totals: dict[str, float] = {}
            for block in resp.get("ResultsByTime") or []:
                for grp in block.get("Groups") or []:
                    svc = (grp.get("Keys") or ["Unknown"])[0]
                    amt = float(((grp.get("Metrics") or {}).get("UnblendedCost") or {}).get("Amount", 0.0))
                    service_totals[svc] = round(service_totals.get(svc, 0.0) + amt, 2)

            items = [
                {"service": k, "cost_usd": v}
                for k, v in sorted(service_totals.items(), key=lambda x: x[1], reverse=True)
                if v > 0
            ]
            return {
                "available": True,
                "pricing_mode": self.mode,
                "period_start": start,
                "period_end": end,
                "total_usd": round(sum(x["cost_usd"] for x in items), 2),
                "services": items,
                "retrieved_at": datetime.now(UTC).isoformat(),
            }
        except Exception as exc:
            return {
                "available": False,
                "pricing_mode": "UNAVAILABLE",
                "reason": f"AWS Cost Explorer query failed or lacks ce:GetCostAndUsage permission: {exc}",
                "services": [],
                "total_usd": None,
            }

