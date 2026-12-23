"""
ATLAS — Infrastructure Memory Routes (Module 10)
Provides tenant-isolated searchable assessment history, side-by-side change comparison,
and persistent AuditEvent history. Does NOT claim vector search.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user, resolve_user_tenant_id
from app.core.database import get_db
from app.models import AuditEvent, ChangeAssessment, ChangeRequest, User
from app.services.cost.cost_engine import CostIntelligenceEngine

router = APIRouter(prefix="/memory")


@router.get("/history", summary="Searchable Change & Assessment Memory")
async def search_memory_history(
    q: str | None = Query(default=None, description="Filter by change title"),
    risk_level: str | None = Query(default=None, description="Filter by risk level"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = resolve_user_tenant_id(current_user)
    stmt = (
        select(ChangeRequest)
        .where(ChangeRequest.tenant_id == tenant_id)
        .options(
            selectinload(ChangeRequest.assessment).selectinload(ChangeAssessment.risk_findings),
            selectinload(ChangeRequest.passport),
            selectinload(ChangeRequest.created_by_user),
        )
        .order_by(ChangeRequest.created_at.desc())
        .limit(100)
    )
    if q:
        escaped_q = (
            q.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        stmt = stmt.where(ChangeRequest.title.ilike(f"%{escaped_q}%", escape="\\"))

    res = await db.execute(stmt)
    changes = res.scalars().all()

    items = []
    for c in changes:
        lvl = c.assessment.risk_level.value if c.assessment else "unknown"
        if risk_level and risk_level != "all" and lvl != risk_level.lower():
            continue
        items.append({
            "change_id": str(c.id),
            "title": c.title,
            "status": c.status.value,
            "revision_number": c.revision_number,
            "is_active_revision": c.is_active_revision,
            "created_by": c.created_by_user.full_name if c.created_by_user else "Unknown",
            "created_at": c.created_at.isoformat(),
            "risk_score": c.assessment.risk_score if c.assessment else None,
            "risk_level": lvl,
            "findings_count": len(c.assessment.risk_findings) if c.assessment else 0,
            "passport_number": c.passport.passport_number if c.passport else None,
            "passport_status": c.passport.status.value if c.passport else None,
            "summary": c.parsed_changes.get("summary", {}) if c.parsed_changes else {},
        })

    return {"items": items, "total": len(items)}


@router.get("/compare", summary="Compare Two Assessed Changes")
async def compare_assessments(
    base_change_id: UUID,
    target_change_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = resolve_user_tenant_id(current_user)
    res = await db.execute(
        select(ChangeRequest)
        .where(
            ChangeRequest.id.in_([base_change_id, target_change_id]),
            ChangeRequest.tenant_id == tenant_id,
        )
        .options(
            selectinload(ChangeRequest.assessment).selectinload(ChangeAssessment.risk_findings),
            selectinload(ChangeRequest.security_findings),
        )
    )
    found = {c.id: c for c in res.scalars().all()}
    base_cr = found.get(base_change_id)
    target_cr = found.get(target_change_id)
    if not base_cr or not target_cr:
        raise HTTPException(status_code=404, detail="One or both changes not found")

    cost_engine = CostIntelligenceEngine()
    base_cost = cost_engine.analyze_plan_cost((base_cr.parsed_changes or {}).get("resources", []))
    target_cost = cost_engine.analyze_plan_cost((target_cr.parsed_changes or {}).get("resources", []))

    base_score = base_cr.assessment.risk_score if base_cr.assessment else 0.0
    target_score = target_cr.assessment.risk_score if target_cr.assessment else 0.0

    base_addrs = {r.get("address") for r in (base_cr.parsed_changes or {}).get("resources", [])}
    target_addrs = {r.get("address") for r in (target_cr.parsed_changes or {}).get("resources", [])}

    return {
        "base": {
            "id": str(base_cr.id),
            "title": base_cr.title,
            "risk_score": base_score,
            "risk_level": base_cr.assessment.risk_level.value if base_cr.assessment else "info",
            "estimated_monthly_delta": base_cost.monthly_net_delta,
            "security_findings": len(base_cr.security_findings),
        },
        "target": {
            "id": str(target_cr.id),
            "title": target_cr.title,
            "risk_score": target_score,
            "risk_level": target_cr.assessment.risk_level.value if target_cr.assessment else "info",
            "estimated_monthly_delta": target_cost.monthly_net_delta,
            "security_findings": len(target_cr.security_findings),
        },
        "deltas": {
            "risk_score_delta": round(target_score - base_score, 2),
            "monthly_cost_delta_diff": round(target_cost.monthly_net_delta - base_cost.monthly_net_delta, 2),
            "added_resources": sorted(list(target_addrs - base_addrs)),
            "removed_resources": sorted(list(base_addrs - target_addrs)),
            "shared_resources_count": len(base_addrs & target_addrs),
        },
    }


@router.get("/audit-events", summary="List Tenant Audit Events")
async def list_audit_events(
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = resolve_user_tenant_id(current_user)
    stmt = (
        select(AuditEvent)
        .where(AuditEvent.tenant_id == tenant_id)
        .options(selectinload(AuditEvent.user))
        .order_by(AuditEvent.occurred_at.desc())
        .limit(limit)
    )
    res = await db.execute(stmt)
    events = res.scalars().all()
    return {
        "events": [
            {
                "id": str(ev.id),
                "action": ev.action,
                "resource_type": ev.resource_type,
                "resource_id": ev.resource_id,
                "actor": ev.user.full_name if ev.user else "System",
                "before_state": ev.before_state,
                "after_state": ev.after_state,
                "occurred_at": ev.occurred_at.isoformat(),
            }
            for ev in events
        ],
        "total": len(events),
    }

