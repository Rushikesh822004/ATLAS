"""
ATLAS — Cost Intelligence API Routes (Module 8)
Endpoints for pre-deployment cost estimation, anomaly detection, and right-sizing.
"""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import ChangeRequest, User
from app.services.cost.cost_engine import CostIntelligenceEngine

router = APIRouter(prefix="/cost")


@router.get("/summary", summary="Platform Cost Summary")
async def cost_summary(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns platform-wide estimated monthly cloud expenditure across latest changes.
    """
    engine = CostIntelligenceEngine()
    result = await db.execute(
        select(ChangeRequest).order_by(ChangeRequest.created_at.desc()).limit(1)
    )
    latest_change = result.scalar_one_or_none()

    if latest_change and latest_change.parsed_changes:
        resources = latest_change.parsed_changes.get("resources", [])
        report = engine.analyze_plan_cost(resources)
        return {
            "total_estimated_monthly": report.total_monthly_after,
            "monthly_net_delta": report.monthly_net_delta,
            "currency": report.currency,
            "pricing_source": report.pricing_source,
            "anomalies": report.anomalies,
            "rightsizing_recommendations": report.rightsizing_recommendations,
            "breakdown": [
                {
                    "address": item.address,
                    "resource_type": item.resource_type,
                    "action": item.action,
                    "monthly_cost": item.monthly_cost_after,
                    "monthly_delta": item.monthly_delta,
                    "notes": item.notes,
                }
                for item in report.items
            ],
        }

    return {
        "total_estimated_monthly": 0.0,
        "monthly_net_delta": 0.0,
        "currency": "USD",
        "pricing_source": "AWS US-East-1 Reference Estimates",
        "anomalies": [],
        "rightsizing_recommendations": [],
        "breakdown": [],
    }


@router.get("/changes/{change_id}", summary="Cost Analysis for Specific Change Request")
async def change_cost_analysis(
    change_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Computes exact line-item monthly cost variance for a specific Terraform change.
    """
    change = await db.get(ChangeRequest, change_id)
    if not change:
        raise HTTPException(status_code=404, detail="Change request not found")

    resources = change.parsed_changes.get("resources", []) if change.parsed_changes else []
    engine = CostIntelligenceEngine()
    report = engine.analyze_plan_cost(resources)

    return {
        "change_id": str(change.id),
        "total_monthly_before": report.total_monthly_before,
        "total_monthly_after": report.total_monthly_after,
        "monthly_net_delta": report.monthly_net_delta,
        "percentage_change": report.percentage_change,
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
                "notes": i.notes,
            }
            for i in report.items
        ],
    }
