"""
ATLAS — Security Intelligence Routes (Module 9)
Tenant-isolated security findings evaluation, change filtering, and resolution tracking.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user, require_role
from app.core.database import get_db
from app.models import ChangeRequest, SecurityFinding, User
from app.schemas import SecurityFindingResponse
from app.services.audit import record_audit_event

router = APIRouter(prefix="/security")


@router.get("/findings", response_model=list[SecurityFindingResponse], summary="Security Findings")
async def list_findings(
    include_resolved: bool = False,
    change_request_id: UUID | None = None,
    detection_source: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    query = (
        select(SecurityFinding)
        .outerjoin(ChangeRequest, SecurityFinding.change_request_id == ChangeRequest.id)
        .where(
            (ChangeRequest.tenant_id == tenant_id)
            | (SecurityFinding.change_request_id.is_(None))
        )
    )
    if not include_resolved:
        query = query.where(SecurityFinding.is_resolved.is_(False))
    if change_request_id:
        query = query.where(SecurityFinding.change_request_id == change_request_id)

    result = await db.execute(query.order_by(SecurityFinding.found_at.desc()))
    rows = result.scalars().all()
    filtered = []
    for f in rows:
        ev = f.evidence if isinstance(f.evidence, dict) else {}
        if f.change_request_id is None and ev.get("tenant_id") != tenant_id:
            continue
        if detection_source and ev.get("detection_source", "terraform_plan") != detection_source:
            continue
        filtered.append(f)
        if len(filtered) >= 200:
            break
    return filtered


@router.put("/findings/{finding_id}/resolve", response_model=SecurityFindingResponse, summary="Resolve Security Finding")
async def resolve_finding(
    finding_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "reviewer")),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    res = await db.execute(
        select(SecurityFinding)
        .outerjoin(ChangeRequest, SecurityFinding.change_request_id == ChangeRequest.id)
        .where(
            SecurityFinding.id == finding_id,
            (ChangeRequest.tenant_id == tenant_id) | (SecurityFinding.change_request_id.is_(None)),
        )
    )
    finding = res.scalar_one_or_none()
    ev_existing = finding.evidence if (finding and isinstance(finding.evidence, dict)) else {}
    if not finding or (finding.change_request_id is None and ev_existing.get("tenant_id") != tenant_id):
        raise HTTPException(status_code=404, detail="Security finding not found")

    finding.is_resolved = True
    evidence = dict(finding.evidence or {})
    evidence["resolved_by"] = current_user.full_name
    finding.evidence = evidence

    await record_audit_event(
        db=db,
        user=current_user,
        action="security_finding_resolved",
        resource_type="security_finding",
        resource_id=str(finding.id),
        before_state={"is_resolved": False},
        after_state={"is_resolved": True, "check_id": finding.check_id},
    )

    await db.commit()
    await db.refresh(finding)
    return finding
