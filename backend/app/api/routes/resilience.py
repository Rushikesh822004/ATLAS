"""
ATLAS — Resilience Debt Routes (Module 7)
Tracks and transitions resilience debt items with strict tenant isolation and audit trail.
"""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user, require_role
from app.core.database import get_db
from app.models import ChangeRequest, DebtStatus, ResilienceDebt, User, UserRole
from app.schemas import DebtStatusUpdate, ResilienceDebtResponse
from app.services.audit import record_audit_event

router = APIRouter(prefix="/resilience")


@router.get("/debt", response_model=list[ResilienceDebtResponse], summary="List Resilience Debt Items")
async def list_debt(
    change_request_id: UUID | None = None,
    status_filter: DebtStatus | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List tenant-scoped resilience debt items linked to Change Requests or reported by tenant users."""
    tenant_id = getattr(current_user, "tenant_id", "default")
    stmt = (
        select(ResilienceDebt)
        .outerjoin(ChangeRequest, ResilienceDebt.change_request_id == ChangeRequest.id)
        .outerjoin(User, ResilienceDebt.reported_by_id == User.id)
        .where(
            (ChangeRequest.tenant_id == tenant_id)
            | (User.tenant_id == tenant_id)
            | (ResilienceDebt.change_request_id.is_(None) & ResilienceDebt.reported_by_id.is_(None))
        )
    )
    if change_request_id:
        stmt = stmt.where(ResilienceDebt.change_request_id == change_request_id)
    if status_filter:
        stmt = stmt.where(ResilienceDebt.status == status_filter)

    result = await db.execute(stmt.order_by(ResilienceDebt.created_at.desc()).limit(100))
    return result.scalars().all()


@router.put("/debt/{debt_id}/status", response_model=ResilienceDebtResponse, summary="Update Resilience Debt Status")
async def update_debt_status(
    debt_id: UUID,
    update: DebtStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer", "reviewer")),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    stmt = (
        select(ResilienceDebt)
        .outerjoin(ChangeRequest, ResilienceDebt.change_request_id == ChangeRequest.id)
        .outerjoin(User, ResilienceDebt.reported_by_id == User.id)
        .where(
            ResilienceDebt.id == debt_id,
            (
                (ChangeRequest.tenant_id == tenant_id)
                | (User.tenant_id == tenant_id)
                | (ResilienceDebt.change_request_id.is_(None) & ResilienceDebt.reported_by_id.is_(None))
            ),
        )
    )
    res = await db.execute(stmt)
    debt = res.scalar_one_or_none()
    if not debt:
        raise HTTPException(status_code=404, detail="Resilience debt record not found")

    if update.status == DebtStatus.ACCEPTED and current_user.role == UserRole.ENGINEER:
        raise HTTPException(
            status_code=403,
            detail="Accepting resilience risk requires Admin or Reviewer privileges.",
        )

    prev_status = debt.status.value
    debt.status = update.status
    now_utc = datetime.now(UTC)
    if update.status == DebtStatus.RESOLVED:
        debt.resolved_at = now_utc
        debt.accepted_at = None
    elif update.status == DebtStatus.ACCEPTED:
        debt.accepted_at = now_utc
        debt.resolved_at = None
    elif update.status in (DebtStatus.OPEN, DebtStatus.IN_PROGRESS):
        debt.resolved_at = None
        debt.accepted_at = None

    evidence = dict(debt.evidence or {})
    history = list(evidence.get("history", []))
    history.append({
        "from_status": prev_status,
        "to_status": update.status.value,
        "by": current_user.full_name,
        "notes": update.resolution_notes or "",
        "at": now_utc.isoformat(),
    })
    evidence["history"] = history
    if update.resolution_notes:
        evidence["resolution_notes"] = update.resolution_notes
    evidence["updated_by"] = current_user.full_name
    debt.evidence = evidence

    await record_audit_event(
        db=db,
        user=current_user,
        action="resilience_debt_status_updated",
        resource_type="resilience_debt",
        resource_id=str(debt.id),
        before_state={"status": prev_status},
        after_state={"status": update.status.value, "notes": update.resolution_notes},
    )

    await db.commit()
    await db.refresh(debt)
    return debt
