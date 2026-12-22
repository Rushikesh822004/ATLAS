"""
ATLAS — Dashboard Routes
Aggregated statistics for the overview dashboard.
Truthfully queries active tenant-scoped database records and distinguishes live vs demo state.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import (
    ChangeAssessment,
    ChangeRequest,
    ChangeStatus,
    ChaosExperiment,
    DebtStatus,
    ExperimentStatus,
    HealthStatus,
    InfrastructureResource,
    InfrastructureSnapshot,
    ResilienceDebt,
    SecurityFinding,
    User,
)
from app.schemas import ChangeRequestResponse, DashboardStats

router = APIRouter(prefix="/dashboard")


@router.get("/stats", response_model=DashboardStats, summary="Dashboard Statistics")
async def get_dashboard_stats(
    include_demo: bool = Query(default=False, description="Whether to include [DEMO]-prefixed entities"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Aggregated platform statistics sourced strictly from tenant-scoped database records.
    """
    tenant_id = getattr(current_user, "tenant_id", "default")

    # ── Tenant-scoped Infrastructure Resource counts ──────────────────────────
    res_base = (
        select(func.count(InfrastructureResource.id))
        .join(InfrastructureSnapshot, InfrastructureResource.snapshot_id == InfrastructureSnapshot.id)
        .where(InfrastructureSnapshot.tenant_id == tenant_id)
    )
    total_resources = await db.scalar(res_base) or 0
    healthy_resources = await db.scalar(
        res_base.where(InfrastructureResource.health_status == HealthStatus.HEALTHY)
    ) or 0
    critical_resources = await db.scalar(
        res_base.where(InfrastructureResource.health_status == HealthStatus.CRITICAL)
    ) or 0

    # ── Tenant-scoped Change Request counts ───────────────────────────────────
    base_change_filter = [
        ChangeRequest.tenant_id == tenant_id,
        ChangeRequest.is_active_revision.is_(True),
    ]
    if not include_demo:
        base_change_filter.append(ChangeRequest.title.notilike("%[DEMO]%"))

    total_changes = await db.scalar(
        select(func.count(ChangeRequest.id)).where(*base_change_filter)
    ) or 0

    pending_changes = await db.scalar(
        select(func.count(ChangeRequest.id)).where(
            *base_change_filter,
            ChangeRequest.status.in_([ChangeStatus.PENDING, ChangeStatus.ANALYZING, ChangeStatus.ANALYZED]),
        )
    ) or 0

    # ── Tenant-scoped Experiment counts ───────────────────────────────────────
    active_experiments = await db.scalar(
        select(func.count(ChaosExperiment.id))
        .outerjoin(User, ChaosExperiment.created_by_id == User.id)
        .outerjoin(ChangeRequest, ChaosExperiment.change_request_id == ChangeRequest.id)
        .where(
            ChaosExperiment.status == ExperimentStatus.RUNNING,
            (User.tenant_id == tenant_id) | (ChangeRequest.tenant_id == tenant_id),
        )
    ) or 0

    # ── Tenant-scoped Resilience Debt ─────────────────────────────────────────
    open_debt = await db.scalar(
        select(func.count(ResilienceDebt.id))
        .outerjoin(ChangeRequest, ResilienceDebt.change_request_id == ChangeRequest.id)
        .outerjoin(User, ResilienceDebt.reported_by_id == User.id)
        .where(
            ResilienceDebt.status.in_([DebtStatus.OPEN, DebtStatus.IN_PROGRESS]),
            (ChangeRequest.tenant_id == tenant_id) | (User.tenant_id == tenant_id),
        )
    ) or 0

    # ── Tenant-scoped Security Findings (includes live AWS findings with change_request_id=None) ──
    sec_rows = (
        await db.execute(
            select(SecurityFinding)
            .outerjoin(ChangeRequest, SecurityFinding.change_request_id == ChangeRequest.id)
            .where(
                SecurityFinding.is_resolved.is_(False),
                (ChangeRequest.tenant_id == tenant_id) | (SecurityFinding.change_request_id.is_(None)),
            )
        )
    ).scalars().all()
    security_count = sum(
        1
        for sf in sec_rows
        if sf.change_request_id is not None
        or (isinstance(sf.evidence, dict) and sf.evidence.get("tenant_id") == tenant_id)
    )

    # ── Recent active changes ─────────────────────────────────────────────────
    recent_result = await db.execute(
        select(ChangeRequest)
        .where(*base_change_filter)
        .order_by(ChangeRequest.created_at.desc())
        .limit(5)
    )
    recent_changes = recent_result.scalars().all()

    # ── Risk distribution across active changes ───────────────────────────────
    risk_rows = await db.execute(
        select(ChangeAssessment.risk_level, func.count(ChangeAssessment.id))
        .join(ChangeRequest, ChangeAssessment.change_request_id == ChangeRequest.id)
        .where(*base_change_filter)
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
