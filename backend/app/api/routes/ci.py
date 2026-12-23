"""
ATLAS — CI/CD Deployment Consequence Gate Route (Section 6)
Allows GitHub Actions and other CI pipelines to submit Terraform Plan JSON,
receive risk/security/cost/passport/governance evaluation, and block merges safely
without ever executing `terraform apply`.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import require_role, resolve_user_tenant_id
from app.core.database import get_db
from app.core.policy import get_active_policy
from app.models import (
    ChangeAssessment,
    ChangeRequest,
    ChangeStatus,
    ConsequencePassport,
    User,
    UserRole,
)
from app.services.audit import record_audit_event
from app.services.consequence.analyzer import ConsequenceAnalyzer
from app.services.cost.cost_engine import CostIntelligenceEngine
from app.services.discovery.terraform_parser import TerraformPlanParser
from app.services.governance.governance_engine import GovernanceEngine
from app.services.passport.passport_generator import PassportGenerator

router = APIRouter(prefix="/ci")


class CIGateEvaluateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str | None = None
    terraform_plan: dict = Field(description="Exported `terraform show -json` payload")
    region: str = Field(default="us-east-1", max_length=50)
    auto_generate_passport: bool = True
    force_reanalysis: bool = True


@router.post("/evaluate", summary="Evaluate Terraform Plan for CI/CD Gate (PASS or BLOCK)")
async def evaluate_ci_gate(
    req: CIGateEvaluateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer", "reviewer")),
):
    parser = TerraformPlanParser()
    try:
        raw_hmac = parser.compute_raw_hmac(req.terraform_plan)
        parsed = parser.parse(req.terraform_plan)
        redacted_checksum = parsed.get("redacted_checksum", "")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid Terraform Plan JSON: {exc}",
        )

    tenant_id = resolve_user_tenant_id(current_user)
    existing_stmt = select(ChangeRequest).where(
        ChangeRequest.tenant_id == tenant_id,
        ChangeRequest.created_by_id == current_user.id,
        ChangeRequest.raw_content_hmac == raw_hmac,
        ChangeRequest.is_active_revision.is_(True),
    )
    existing = (await db.execute(existing_stmt)).scalar_one_or_none()

    if existing and not req.force_reanalysis:
        change = existing
    else:
        revision_number = 1
        parent_change_id = None
        if existing and req.force_reanalysis:
            existing.is_active_revision = False
            revision_number = existing.revision_number + 1
            parent_change_id = existing.id
            await db.flush()

        change = ChangeRequest(
            tenant_id=tenant_id,
            created_by_id=current_user.id,
            parent_change_id=parent_change_id,
            title=req.title,
            description=req.description or "Submitted via ATLAS CI/CD Gate",
            terraform_plan=req.terraform_plan,
            parsed_changes=parsed,
            status=ChangeStatus.ANALYZING,
            raw_content_hmac=raw_hmac,
            redacted_checksum=redacted_checksum,
            revision_number=revision_number,
            is_active_revision=True,
        )
        db.add(change)
        await db.flush()

        analyzer = ConsequenceAnalyzer(db)
        await analyzer.analyze(change)
        change.status = ChangeStatus.ANALYZED
        await db.flush()

    res = await db.execute(
        select(ChangeRequest)
        .where(ChangeRequest.id == change.id)
        .options(
            selectinload(ChangeRequest.assessment).selectinload(ChangeAssessment.risk_findings),
            selectinload(ChangeRequest.security_findings),
            selectinload(ChangeRequest.resilience_debt),
            selectinload(ChangeRequest.passport).selectinload(ConsequencePassport.approval_records),
        )
    )
    change = res.scalar_one()

    resources = parsed.get("resources", [])
    cost_report = CostIntelligenceEngine().analyze_plan_cost(resources, region=req.region)

    was_fresh_passport = False
    passport = change.passport
    if req.auto_generate_passport and not passport and current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Automatic Passport generation requires Admin privileges. Engineers and reviewers may run /ci/evaluate with auto_generate_passport=false.",
        )

    if req.auto_generate_passport and not passport:
        was_fresh_passport = True
        cost_impact = {
            "estimated_monthly_delta_usd": cost_report.monthly_net_delta,
            "total_monthly_after_usd": cost_report.total_monthly_after,
            "total_monthly_before_usd": cost_report.total_monthly_before,
            "anomalies": cost_report.anomalies,
            "pricing_mode": cost_report.pricing_mode,
            "pricing_source": cost_report.pricing_source,
            "retrieved_at": cost_report.retrieved_at,
            "is_estimate": True,
        }
        generator = PassportGenerator()
        passport = generator.issue_passport(
            change=change,
            assessment=change.assessment,
            generated_by=current_user,
            cost_impact=cost_impact,
            recovery_proofs=[],
        )
        db.add(passport)
        await db.flush()
        await record_audit_event(
            db=db,
            user=current_user,
            action="passport_issued",
            resource_type="consequence_passport",
            resource_id=str(passport.id),
            after_state={
                "passport_number": passport.passport_number,
                "change_id": str(change.id),
                "source": "ci_evaluate",
            },
        )

    approvals = [] if was_fresh_passport else (passport.approval_records if passport else [])
    gov_report = GovernanceEngine().check_eligibility(
        change=change,
        assessment=change.assessment,
        passport=passport,
        approvals=approvals,
    )

    gate_passed = bool(gov_report.is_eligible)
    await record_audit_event(
        db=db,
        user=current_user,
        action="ci_gate_evaluated",
        resource_type="change_request",
        resource_id=str(change.id),
        after_state={
            "gate_status": "PASS" if gate_passed else "BLOCK",
            "risk_score": gov_report.risk_score,
            "risk_level": gov_report.risk_level,
            "passport_number": passport.passport_number if passport else None,
        },
    )
    await db.commit()

    return {
        "gate_status": "PASS" if gate_passed else "BLOCK",
        "exit_code": 0 if gate_passed else 1,
        "change_id": str(change.id),
        "title": change.title,
        "risk_score": gov_report.risk_score,
        "risk_level": gov_report.risk_level,
        "risk_findings_count": len(change.assessment.risk_findings) if change.assessment else 0,
        "security_findings_count": len(change.security_findings or []),
        "resilience_debt_count": len(change.resilience_debt or []),
        "monthly_cost_delta": cost_report.monthly_net_delta,
        "pricing_mode": cost_report.pricing_mode,
        "passport_id": str(passport.id) if passport else None,
        "passport_number": passport.passport_number if passport else None,
        "passport_content_hash": passport.content_hash if passport else None,
        "passport_content": passport.content if passport else None,
        "approvals_required": gov_report.approvals_required,
        "approvals_received": gov_report.approvals_received,
        "blocking_reasons": gov_report.blocking_reasons,
        "warnings": gov_report.warnings,
        "policy": get_active_policy().to_dict(),
        "note": "ATLAS evaluates readiness only and never runs terraform apply.",
    }
