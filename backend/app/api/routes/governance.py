"""
ATLAS — Governance API Routes (Module 12)
Human approval gates, tenant-isolated deployment eligibility checks,
distinct dual-reviewer enforcement for High/Critical risk, and audit trail.
"""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user, require_role
from app.core.database import get_db
from app.core.policy import get_active_policy
from app.models import (
    ApprovalDecision,
    ApprovalRecord,
    ChangeRequest,
    ChangeStatus,
    ConsequencePassport,
    PassportStatus,
    User,
    UserRole,
)
from app.services.audit import record_audit_event
from app.services.governance.governance_engine import GovernanceEngine

router = APIRouter(prefix="/governance")


class ApprovalSubmission(BaseModel):
    passport_id: UUID
    decision: ApprovalDecision
    comments: str | None = Field(default=None, max_length=1000)


@router.get("/eligibility/{change_id}", summary="Check Deployment Eligibility")
async def check_deployment_eligibility(
    change_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Evaluates whether a tenant change complies with governance and safety policies."""
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(ChangeRequest)
        .where(ChangeRequest.id == change_id, ChangeRequest.tenant_id == tenant_id)
        .options(
            selectinload(ChangeRequest.assessment),
            selectinload(ChangeRequest.security_findings),
            selectinload(ChangeRequest.passport).selectinload(ConsequencePassport.approval_records),
        )
    )
    change = result.scalar_one_or_none()
    if not change:
        raise HTTPException(status_code=404, detail="Change request not found")

    engine = GovernanceEngine()
    passport = change.passport
    approvals = passport.approval_records if passport else []

    report = engine.check_eligibility(
        change=change,
        assessment=change.assessment,
        passport=passport,
        approvals=approvals,
    )

    return {
        "change_id": str(report.change_id),
        "change_title": change.title,
        "change_status": change.status.value,
        "passport_id": str(passport.id) if passport else None,
        "passport_number": passport.passport_number if passport else None,
        "passport_status": passport.status.value if passport else None,
        "decision": report.decision,
        "is_eligible": report.is_eligible,
        "risk_level": report.risk_level,
        "risk_score": report.risk_score,
        "approvals_required": report.approvals_required,
        "approvals_received": report.approvals_received,
        "blocking_reasons": report.blocking_reasons,
        "warnings": report.warnings,
    }


@router.post("/approvals", summary="Record Reviewer Approval Decision")
async def record_approval_decision(
    submission: ApprovalSubmission,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "reviewer")),
):
    """
    Records an authorized human reviewer decision for a tenant Cloud Consequence Passport.
    Requires `admin` or `reviewer` role (`engineer` and `viewer` receive 403).
    Non-admin reviewers cannot approve their own created changes (separation of duties).
    Enforces two distinct approvers for High/Critical risk (score >= 30) and 1 approver for Low/Medium.
    """
    tenant_id = getattr(current_user, "tenant_id", "default")

    result = await db.execute(
        select(ConsequencePassport)
        .join(ChangeRequest, ConsequencePassport.change_request_id == ChangeRequest.id)
        .where(
            ConsequencePassport.id == submission.passport_id,
            ChangeRequest.tenant_id == tenant_id,
        )
    )
    passport = result.scalar_one_or_none()
    if not passport:
        raise HTTPException(status_code=404, detail="Passport not found")

    if passport.status in (PassportStatus.REJECTED, PassportStatus.APPROVED, PassportStatus.SUPERSEDED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Passport is already in terminal state '{passport.status.value}'.",
        )

    existing = await db.scalar(
        select(ApprovalRecord).where(
            ApprovalRecord.passport_id == passport.id,
            ApprovalRecord.reviewer_id == current_user.id,
        )
    )
    if existing and existing.decision != ApprovalDecision.CONDITIONAL:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already recorded a final decision on this passport. Dual approval requires a second distinct reviewer.",
        )

    change_res = await db.execute(
        select(ChangeRequest)
        .where(ChangeRequest.id == passport.change_request_id)
        .options(
            selectinload(ChangeRequest.assessment),
            selectinload(ChangeRequest.security_findings),
        )
    )
    change = change_res.scalar_one_or_none()
    if (
        not change
        or change.assessment is None
        or change.status in (ChangeStatus.PENDING, ChangeStatus.ANALYZING, ChangeStatus.FAILED)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot record governance approval: associated change request has not completed consequence analysis.",
        )

    if change.created_by_id == current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Separation of duties: reviewers cannot approve their own changes.",
        )

    engine = GovernanceEngine()
    risk_score = float(getattr(change.assessment, "risk_score", 0.0) or 0.0) if change and change.assessment else 0.0
    risk_level = change.assessment.risk_level.value if change and change.assessment else "info"
    required_approvals = engine.required_approvals_for(risk_score, risk_level)

    prev_decision = existing.decision.value if existing else None
    if existing:
        existing.decision = submission.decision
        existing.comments = submission.comments
        existing.decided_at = datetime.now(UTC)
        approval = existing
    else:
        approval = ApprovalRecord(
            passport_id=passport.id,
            reviewer_id=current_user.id,
            decision=submission.decision,
            comments=submission.comments,
        )
        db.add(approval)
    await db.flush()

    prev_status = passport.status.value
    unresolved_sec = (
        sum(
            1
            for sf in (change.security_findings or [])
            if not sf.is_resolved and str(getattr(sf.severity, "value", sf.severity)).lower() in ("critical", "high")
        )
        if change
        else 0
    )
    blocked_by_sec = False
    if submission.decision == ApprovalDecision.REJECTED:
        passport.status = PassportStatus.REJECTED
        if change:
            change.status = ChangeStatus.REJECTED
    elif submission.decision == ApprovalDecision.CONDITIONAL:
        passport.status = PassportStatus.ISSUED
    elif submission.decision == ApprovalDecision.APPROVED:
        distinct_approvals = await db.scalar(
            select(func.count(distinct(ApprovalRecord.reviewer_id))).where(
                ApprovalRecord.passport_id == passport.id,
                ApprovalRecord.decision == ApprovalDecision.APPROVED,
            )
        ) or 0
        if distinct_approvals >= required_approvals and unresolved_sec == 0:
            passport.status = PassportStatus.APPROVED
            if change:
                change.status = ChangeStatus.APPROVED
        elif distinct_approvals >= required_approvals and unresolved_sec > 0:
            blocked_by_sec = True

    await record_audit_event(
        db=db,
        user=current_user,
        action=f"governance_{submission.decision.value}",
        resource_type="consequence_passport",
        resource_id=str(passport.id),
        before_state={
            "passport_status": prev_status,
            **({"previous_decision": prev_decision} if prev_decision else {}),
        },
        after_state={
            "passport_status": passport.status.value,
            "decision": submission.decision.value,
            "required_approvals": required_approvals,
            "comments": submission.comments,
        },
    )

    await db.commit()
    await db.refresh(approval)

    return {
        "message": (
            f"Decision '{submission.decision.value}' recorded by {current_user.full_name}. "
            f"Passport remains ISSUED until {unresolved_sec} unresolved critical/high security finding(s) are resolved."
            if blocked_by_sec
            else f"Decision '{submission.decision.value}' recorded by {current_user.full_name}"
        ),
        "approval_id": str(approval.id),
        "passport_id": str(passport.id),
        "decision": approval.decision.value,
        "passport_status": passport.status.value,
        "approvals_required": required_approvals,
        "decided_at": approval.decided_at.isoformat(),
    }


@router.get("/approvals", summary="List Tenant Governance Approvals")
async def list_approvals(
    passport_id: UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    stmt = (
        select(ApprovalRecord)
        .join(ConsequencePassport, ApprovalRecord.passport_id == ConsequencePassport.id)
        .join(ChangeRequest, ConsequencePassport.change_request_id == ChangeRequest.id)
        .where(ChangeRequest.tenant_id == tenant_id)
        .options(
            selectinload(ApprovalRecord.reviewer),
            selectinload(ApprovalRecord.passport),
        )
    )
    if passport_id:
        stmt = stmt.where(ApprovalRecord.passport_id == passport_id)

    result = await db.execute(stmt.order_by(ApprovalRecord.decided_at.desc()).limit(50))
    records = result.scalars().all()

    return {
        "approvals": [
            {
                "id": str(r.id),
                "passport_id": str(r.passport_id),
                "passport_number": r.passport.passport_number if r.passport else None,
                "change_request_id": str(r.passport.change_request_id) if r.passport else None,
                "decision": r.decision.value,
                "comments": r.comments,
                "reviewer_name": r.reviewer.full_name if r.reviewer else "System",
                "reviewer_role": r.reviewer.role.value if r.reviewer else "system",
                "decided_at": r.decided_at.isoformat(),
            }
            for r in records
        ],
        "total": len(records),
    }


@router.get("/policy", summary="Get Authoritative Risk & Governance Policy")
async def get_governance_policy(current_user: User = Depends(get_current_user)):
    """Returns the authoritative ATLAS risk thresholds and approval rules shared across all modules."""
    return get_active_policy().to_dict()
