"""
ATLAS — Governance API Routes (Module 12)
Human approval gates, deployment eligibility checks, and policy enforcement.
"""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user, require_role
from app.core.database import get_db
from app.models import (
    ApprovalDecision,
    ApprovalRecord,
    ChangeAssessment,
    ChangeRequest,
    ChangeStatus,
    ConsequencePassport,
    User,
    UserRole,
)
from app.services.governance.governance_engine import GovernanceEngine

router = APIRouter(prefix="/governance")


class ApprovalSubmission(BaseModel):
    passport_id: str
    decision: ApprovalDecision
    comments: Optional[str] = Field(default=None, max_length=1000)


@router.get("/eligibility/{change_id}", summary="Check Deployment Eligibility")
async def check_deployment_eligibility(
    change_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Evaluates whether a change request complies with governance and safety policies
    to proceed to deployment.
    """
    result = await db.execute(
        select(ChangeRequest)
        .where(ChangeRequest.id == change_id)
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
        "change_id": report.change_id,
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
    current_user: User = Depends(get_current_user),
):
    """
    Records an authorized human reviewer decision for a Cloud Consequence Passport.
    """
    passport = await db.get(ConsequencePassport, submission.passport_id)
    if not passport:
        raise HTTPException(status_code=404, detail="Passport not found")

    engine = GovernanceEngine()
    approval = engine.record_decision(
        passport=passport,
        reviewer=current_user,
        decision=submission.decision,
        comments=submission.comments,
    )
    db.add(approval)

    # If approved, update change request status if eligible
    change = await db.get(ChangeRequest, passport.change_request_id)
    if change and submission.decision == ApprovalDecision.APPROVED:
        change.status = ChangeStatus.APPROVED
    elif change and submission.decision == ApprovalDecision.REJECTED:
        change.status = ChangeStatus.REJECTED

    await db.commit()
    await db.refresh(approval)

    return {
        "message": f"Decision '{submission.decision.value}' recorded by {current_user.full_name}",
        "approval_id": str(approval.id),
        "passport_id": str(passport.id),
        "decision": approval.decision.value,
        "decided_at": approval.decided_at.isoformat(),
    }


@router.get("/approvals", summary="List Governance Approvals")
async def list_approvals(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(ApprovalRecord)
        .order_by(ApprovalRecord.decided_at.desc())
        .limit(50)
        .options(selectinload(ApprovalRecord.reviewer))
    )
    records = result.scalars().all()

    return {
        "approvals": [
            {
                "id": str(r.id),
                "passport_id": str(r.passport_id),
                "decision": r.decision.value,
                "comments": r.comments,
                "reviewer_name": r.reviewer.full_name if r.reviewer else "System",
                "decided_at": r.decided_at.isoformat(),
            }
            for r in records
        ],
        "total": len(records),
    }
