"""
ATLAS — Cost Intelligence API Routes (Module 8)
Endpoints for pre-deployment cost estimation, region selection, anomaly detection, and right-sizing.
"""
from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user, resolve_user_tenant_id
from app.core.database import get_db
from app.core.encryption import resolve_aws_external_id
from app.models import AWSConnection, ChangeRequest, User
from app.services.aws.client_factory import AWSClientFactory
from app.services.cost.cost_engine import REGION_COST_MULTIPLIERS, CostIntelligenceEngine
from app.services.cost.pricing_providers import AWSCostExplorerProvider, AWSPricingAPIProvider

router = APIRouter(prefix="/cost")

_shared_pricing_api_provider = AWSPricingAPIProvider(cache_ttl_seconds=3600)


async def _resolve_tenant_aws_session(db: AsyncSession, tenant_id: str, region: str) -> Any | None:
    """Resolve an active validated read-only AWS session for the caller's tenant if connected."""
    res = await db.execute(
        select(AWSConnection)
        .where(AWSConnection.tenant_id == tenant_id, AWSConnection.status == "connected")
        .order_by(AWSConnection.last_validated_at.desc())
    )
    conns = list(res.scalars().all())
    if not conns:
        return None
    preferred = next((c for c in conns if c.region == region), conns[0])
    try:
        check = await asyncio.to_thread(
            AWSClientFactory().create_and_validate_session,
            region=preferred.region,
            connection_mode=preferred.connection_mode,
            role_arn=preferred.role_arn,
            external_id=resolve_aws_external_id(preferred),
        )
        return check.session if (check.connected and check.session is not None) else None
    except Exception:
        return None


@router.get("/summary", summary="Platform Cost Summary")
async def cost_summary(
    region: str = Query(default="us-east-1", description="AWS reference region"),
    change_id: UUID | None = Query(default=None, description="Optional specific change ID"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns estimated monthly & hourly cloud expenditure for the selected or latest change
    within the caller's tenant.
    """
    tenant_id = resolve_user_tenant_id(current_user)
    engine = CostIntelligenceEngine(pricing_api_provider=_shared_pricing_api_provider)

    stmt = select(ChangeRequest).where(
        ChangeRequest.tenant_id == tenant_id,
        ChangeRequest.is_active_revision.is_(True),
    )
    if change_id:
        stmt = stmt.where(ChangeRequest.id == change_id)
    else:
        stmt = stmt.order_by(ChangeRequest.created_at.desc()).limit(1)

    result = await db.execute(stmt)
    target_change = result.scalar_one_or_none()
    if change_id and not target_change:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Change request not found")

    if target_change and target_change.parsed_changes:
        resources = target_change.parsed_changes.get("resources", [])
        aws_session = await _resolve_tenant_aws_session(db, tenant_id, region)
        report = (
            await asyncio.to_thread(engine.analyze_plan_cost, resources, region=region, aws_session=aws_session)
            if aws_session is not None
            else engine.analyze_plan_cost(resources, region=region)
        )
        return {
            "change_id": str(target_change.id),
            "change_title": target_change.title,
            "region": report.region,
            "available_regions": list(REGION_COST_MULTIPLIERS.keys()),
            "total_estimated_monthly": report.total_monthly_after,
            "total_estimated_hourly": report.total_hourly_after,
            "monthly_net_delta": report.monthly_net_delta,
            "hourly_net_delta": report.hourly_net_delta,
            "currency": report.currency,
            "pricing_mode": report.pricing_mode,
            "pricing_source": report.pricing_source,
            "retrieved_at": report.retrieved_at,
            "metadata": report.metadata,
            "anomalies": report.anomalies,
            "rightsizing_recommendations": report.rightsizing_recommendations,
            "breakdown": [
                {
                    "address": item.address,
                    "resource_type": item.resource_type,
                    "action": item.action,
                    "monthly_cost": item.monthly_cost_after,
                    "hourly_cost": item.hourly_cost_after,
                    "monthly_delta": item.monthly_delta,
                    "rate_known": item.rate_known,
                    "price_status": item.price_status,
                    "pricing_mode": item.pricing_mode,
                    "notes": item.notes,
                }
                for item in report.items
            ],
        }

    return {
        "change_id": None,
        "change_title": None,
        "region": region if region in REGION_COST_MULTIPLIERS else "us-east-1",
        "available_regions": list(REGION_COST_MULTIPLIERS.keys()),
        "total_estimated_monthly": 0.0,
        "total_estimated_hourly": 0.0,
        "monthly_net_delta": 0.0,
        "hourly_net_delta": 0.0,
        "currency": "USD",
        "pricing_mode": "STATIC CATALOG ESTIMATE",
        "pricing_source": "STATIC ESTIMATE — AWS US-East-1 Reference Estimates (730 hrs/mo)",
        "metadata": {"baseline_catalog_date": "2024-11-15", "is_current_live_billing": False, "pricing_label": "STATIC ESTIMATE"},
        "anomalies": [],
        "rightsizing_recommendations": [],
        "breakdown": [],
    }


@router.get("/changes/{change_id}", summary="Cost Analysis for Specific Change Request")
async def change_cost_analysis(
    change_id: UUID,
    region: str = Query(default="us-east-1"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Computes line-item monthly & hourly cost variance for a specific tenant Change Request."""
    tenant_id = resolve_user_tenant_id(current_user)
    result = await db.execute(
        select(ChangeRequest).where(
            ChangeRequest.id == change_id,
            ChangeRequest.tenant_id == tenant_id,
        )
    )
    change = result.scalar_one_or_none()
    if not change:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Change request not found",
        )

    resources = change.parsed_changes.get("resources", []) if change.parsed_changes else []
    engine = CostIntelligenceEngine(pricing_api_provider=_shared_pricing_api_provider)
    aws_session = await _resolve_tenant_aws_session(db, tenant_id, region)
    report = (
        await asyncio.to_thread(engine.analyze_plan_cost, resources, region=region, aws_session=aws_session)
        if aws_session is not None
        else engine.analyze_plan_cost(resources, region=region)
    )

    return {
        "change_id": str(change.id),
        "region": report.region,
        "total_monthly_before": report.total_monthly_before,
        "total_monthly_after": report.total_monthly_after,
        "monthly_net_delta": report.monthly_net_delta,
        "total_hourly_before": report.total_hourly_before,
        "total_hourly_after": report.total_hourly_after,
        "hourly_net_delta": report.hourly_net_delta,
        "percentage_change": report.percentage_change,
        "pricing_mode": report.pricing_mode,
        "pricing_source": report.pricing_source,
        "retrieved_at": report.retrieved_at,
        "metadata": report.metadata,
        "anomalies": report.anomalies,
        "rightsizing_recommendations": report.rightsizing_recommendations,
        "items": [
            {
                "address": i.address,
                "resource_type": i.resource_type,
                "action": i.action,
                "cost_before": i.monthly_cost_before,
                "cost_after": i.monthly_cost_after,
                "delta": i.monthly_delta,
                "hourly_cost_before": i.hourly_cost_before,
                "hourly_cost_after": i.hourly_cost_after,
                "rate_known": i.rate_known,
                "price_status": i.price_status,
                "pricing_mode": i.pricing_mode,
                "notes": i.notes,
            }
            for i in report.items
        ],
    }


@router.get("/actual-billing", summary="Query Actual AWS Cost Explorer Billing (Read-Only)")
async def get_actual_aws_billing(
    connection_id: UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns actual 30-day AWS Cost Explorer spending if a validated AWS connection is active.
    Otherwise returns explicit NOT CONNECTED status and never substitutes simulated numbers.
    """
    tenant_id = resolve_user_tenant_id(current_user)
    stmt = select(AWSConnection).where(AWSConnection.tenant_id == tenant_id)
    if connection_id:
        stmt = stmt.where(AWSConnection.id == connection_id)
    else:
        stmt = stmt.where(AWSConnection.status == "connected").order_by(AWSConnection.last_validated_at.desc()).limit(1)

    res = await db.execute(stmt)
    conn = res.scalar_one_or_none()
    if not conn:
        return AWSCostExplorerProvider().fetch_last_30_days(None)

    check = await asyncio.to_thread(
        AWSClientFactory().create_and_validate_session,
        region=conn.region,
        connection_mode=conn.connection_mode,
        role_arn=conn.role_arn,
        external_id=resolve_aws_external_id(conn),
    )
    if not check.connected or check.session is None:
        return AWSCostExplorerProvider().fetch_last_30_days(None)

    return await asyncio.to_thread(AWSCostExplorerProvider().fetch_last_30_days, check.session)
