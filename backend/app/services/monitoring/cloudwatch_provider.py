"""
ATLAS — Read-Only AWS CloudWatch Monitoring Provider (Section 9)
Fetches live EC2, RDS, and ALB metrics when a validated AWS connection exists.
Strictly separates LIVE METRICS from SIMULATED METRICS and UNAVAILABLE METRICS.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.services.aws.client_factory import sanitize_aws_error


class CloudWatchMetricsProvider:
    """Read-only CloudWatch metrics collector."""

    def collect_for_resources(
        self,
        *,
        aws_session: Any,
        region: str,
        resources: list[dict[str, Any]],
        lookback_minutes: int = 60,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        start = now - timedelta(minutes=lookback_minutes)

        if aws_session is None:
            return {
                "measurement_type": "UNAVAILABLE METRICS",
                "reason": "No validated AWS connection active. Configure IAM Role STS AssumeRole to query live CloudWatch telemetry.",
                "metrics": [],
                "collected_at": now.isoformat(),
            }

        try:
            try:
                from botocore.config import Config
                cw = aws_session.client(
                    "cloudwatch",
                    region_name=region,
                    config=Config(connect_timeout=4, read_timeout=6, retries={"max_attempts": 1}),
                )
            except TypeError:
                cw = aws_session.client("cloudwatch", region_name=region)
        except Exception as exc:
            return {
                "measurement_type": "UNAVAILABLE METRICS",
                "reason": sanitize_aws_error(exc, prefix="CloudWatch client unavailable"),
                "metrics": [],
                "collected_at": now.isoformat(),
            }

        queries = []
        for r in resources[:25]:
            rtype = r.get("resource_type", "")
            rid = r.get("resource_id", "")
            if rtype == "aws_instance" and rid:
                queries.append(("AWS/EC2", "CPUUtilization", "InstanceId", rid, "Percent"))
            elif rtype == "aws_rds_instance" and rid:
                queries.append(("AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", rid, "Count"))
                queries.append(("AWS/RDS", "ReadLatency", "DBInstanceIdentifier", rid, "Seconds"))
            elif rtype in ("aws_lb", "aws_alb") and rid:
                # ALB ARN suffix starts after loadbalancer/
                dim_val = rid.split("loadbalancer/", 1)[-1] if "loadbalancer/" in rid else rid
                queries.append(("AWS/ApplicationELB", "RequestCount", "LoadBalancer", dim_val, "Count"))

        if not queries:
            return {
                "measurement_type": "UNAVAILABLE METRICS",
                "region": region,
                "reason": (
                    "No CloudWatch-monitored EC2, RDS, or Load Balancer resources exist in the matched AWS snapshot."
                ),
                "metrics": [],
                "errors": [],
                "collected_at": now.isoformat(),
            }

        observed: list[dict[str, Any]] = []
        errors: list[str] = []
        for ns, metric_name, dim_name, dim_val, unit in queries:
            try:
                resp = cw.get_metric_statistics(
                    Namespace=ns,
                    MetricName=metric_name,
                    Dimensions=[{"Name": dim_name, "Value": dim_val}],
                    StartTime=start,
                    EndTime=now,
                    Period=300,
                    Statistics=["Average", "Maximum"],
                )
                dps = sorted(resp.get("Datapoints") or [], key=lambda d: str(d.get("Timestamp", "")))
                if dps:
                    latest = dps[-1]
                    observed.append({
                        "namespace": ns,
                        "metric_name": metric_name,
                        "resource_id": dim_val,
                        "average": round(float(latest.get("Average", 0.0)), 4),
                        "maximum": round(float(latest.get("Maximum", 0.0)), 4),
                        "unit": latest.get("Unit", unit),
                        "timestamp": latest.get("Timestamp").isoformat() if hasattr(latest.get("Timestamp"), "isoformat") else str(latest.get("Timestamp", "")),
                        "measurement_type": "LIVE METRICS",
                    })
            except Exception as exc:
                errors.append(sanitize_aws_error(exc, prefix=f"{ns}:{metric_name} ({dim_val})"))

        if not observed:
            return {
                "measurement_type": "UNAVAILABLE METRICS",
                "reason": (
                    f"CloudWatch access failed: {errors[0]}"
                    if errors
                    else "No recent CloudWatch datapoints returned for discovered resources."
                ),
                "metrics": [],
                "errors": errors[:5],
                "collected_at": now.isoformat(),
            }

        return {
            "measurement_type": "LIVE METRICS",
            "region": region,
            "lookback_minutes": lookback_minutes,
            "metrics": observed,
            "errors": errors[:5],
            "collected_at": now.isoformat(),
        }

