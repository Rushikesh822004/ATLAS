"""
ATLAS — Dashboard Routes
Aggregated statistics for the overview dashboard.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import (
    ChaosExperiment,
    ChangeRequest,
    ExperimentStatus,
    InfrastructureResource,
    HealthStatus,
    ResilienceDebt,
    DebtStatus,
    SecurityFinding,
    User,
    Severity,
    ChangeStatus,
    RiskFinding,
    RiskLevel,
    ChangeAssessment,
)
from app.schemas import DashboardStats, ChangeRequestResponse

router = APIRouter(prefix="/dashboard")


@router.get("/stats", response_model=DashboardStats, summary="Dashboard Statistics")
async def get_dashboard_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Aggregated platform statistics for the overview dashboard.
    All figures are sourced from live database records.
    """
    # ── Resource counts ───────────────────────────────────────────────────────
    total_resources = await db.scalar(select(func.count(InfrastructureResource.id))) or 0
    healthy_resources = await db.scalar(
        select(func.count(InfrastructureResource.id)).where(
            InfrastructureResource.health_status == HealthStatus.HEALTHY
        )
    ) or 0
    critical_resources = await db.scalar(
        select(func.count(InfrastructureResource.id)).where(
            InfrastructureResource.health_status == HealthStatus.CRITICAL
        )
    ) or 0

    # ── Change request counts ─────────────────────────────────────────────────
    total_changes = await db.scalar(select(func.count(ChangeRequest.id))) or 0
    pending_changes = await db.scalar(
        select(func.count(ChangeRequest.id)).where(
            ChangeRequest.status.in_([ChangeStatus.PENDING, ChangeStatus.ANALYZING])
        )
    ) or 0

    # ── Experiment counts ─────────────────────────────────────────────────────
    active_experiments = await db.scalar(
        select(func.count(ChaosExperiment.id)).where(
            ChaosExperiment.status == ExperimentStatus.RUNNING
        )
    ) or 0

    # ── Resilience debt ───────────────────────────────────────────────────────
    open_debt = await db.scalar(
        select(func.count(ResilienceDebt.id)).where(
            ResilienceDebt.status == DebtStatus.OPEN
        )
    ) or 0

    # ── Security findings ─────────────────────────────────────────────────────
    security_count = await db.scalar(
        select(func.count(SecurityFinding.id)).where(
            SecurityFinding.is_resolved == False
        )
    ) or 0

    # ── Recent changes ────────────────────────────────────────────────────────
    recent_result = await db.execute(
        select(ChangeRequest).order_by(ChangeRequest.created_at.desc()).limit(5)
    )
    recent_changes = recent_result.scalars().all()

    # ── Risk distribution ─────────────────────────────────────────────────────
    risk_rows = await db.execute(
        select(ChangeAssessment.risk_level, func.count(ChangeAssessment.id))
        .group_by(ChangeAssessment.risk_level)
    )
    risk_distribution = {row[0].value if row[0] else "unknown": row[1] for row in risk_rows}

    return DashboardStats(
        total_resources=total_resources,
        healthy_resources=healthy_resources,
        critical_resources=critical_resources,
        total_changes=total_changes,
        pending_changes=pending_changes,
        active_experiments=active_experiments,
        open_resilience_debt=open_debt,
        security_findings=security_count,
        recent_changes=[ChangeRequestResponse.model_validate(c) for c in recent_changes],
        risk_distribution=risk_distribution,
    )

