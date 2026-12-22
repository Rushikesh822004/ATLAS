"""
ATLAS — Consequence Passport API Routes (Module 11)
Cryptographic evidence passport generation, retrieval, PDF export, verification,
and tamper demonstration.
"""
from __future__ import annotations

import copy
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user, require_role
from app.core.database import get_db
from app.models import (
    ChangeAssessment,
    ChangeRequest,
    ChaosExperiment,
    ConsequencePassport,
    User,
)
from app.schemas import MinimalVerificationResponse, PassportResponse
from app.services.audit import record_audit_event
from app.services.cost.cost_engine import CostIntelligenceEngine
from app.services.passport.passport_generator import PassportGenerator, render_passport_pdf

router = APIRouter(prefix="/passports")


class TamperCheckRequest(BaseModel):
    modified_risk_score: float | None = None
    tampered_content: dict[str, Any] | None = None


@router.get("/", response_model=list[PassportResponse], summary="List Passports")
async def list_passports(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(ConsequencePassport)
        .join(ChangeRequest, ConsequencePassport.change_request_id == ChangeRequest.id)
        .where(ChangeRequest.tenant_id == tenant_id)
        .order_by(ConsequencePassport.created_at.desc())
        .limit(50)
    )
    return result.scalars().all()


@router.get("/{passport_id}", summary="Get Passport Detail")
async def get_passport(
    passport_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(ConsequencePassport)
        .join(ChangeRequest, ConsequencePassport.change_request_id == ChangeRequest.id)
        .where(ConsequencePassport.id == passport_id, ChangeRequest.tenant_id == tenant_id)
        .options(selectinload(ConsequencePassport.approval_records))
    )
    passport = result.scalar_one_or_none()
    if not passport:
        raise HTTPException(status_code=404, detail="Passport not found")

    return {
        "id": str(passport.id),
        "change_request_id": str(passport.change_request_id),
        "passport_number": passport.passport_number,
        "version": passport.version,
        "status": passport.status.value,
        "content_hash": passport.content_hash,
        "signature": passport.signature,
        "issued_at": passport.issued_at.isoformat() if passport.issued_at else None,
        "created_at": passport.created_at.isoformat(),
        "content": passport.content,
        "approval_count": len(passport.approval_records),
    }


@router.get("/{passport_id}/pdf", summary="Download Readable Passport PDF")
async def download_passport_pdf(
    passport_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(ConsequencePassport)
        .join(ChangeRequest, ConsequencePassport.change_request_id == ChangeRequest.id)
        .where(ConsequencePassport.id == passport_id, ChangeRequest.tenant_id == tenant_id)
    )
    passport = result.scalar_one_or_none()
    if not passport:
        raise HTTPException(status_code=404, detail="Passport not found")

    pdf_bytes = render_passport_pdf(passport)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="passport-{passport.passport_number}.pdf"'
        },
    )


@router.post("/generate/{change_id}", summary="Generate Cloud Consequence Passport")
async def generate_passport(
    change_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    """Generates a cryptographically signed Cloud Consequence Passport linking all stage evidence."""
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(ChangeRequest)
        .where(ChangeRequest.id == change_id, ChangeRequest.tenant_id == tenant_id)
        .options(
            selectinload(ChangeRequest.assessment).selectinload(ChangeAssessment.risk_findings),
            selectinload(ChangeRequest.security_findings),
            selectinload(ChangeRequest.resilience_debt),
            selectinload(ChangeRequest.passport),
        )
    )
    change = result.scalar_one_or_none()
    if not change:
        raise HTTPException(status_code=404, detail="Change request not found")

    if change.passport:
        return {
            "message": "Passport already issued for this change",
            "passport_id": str(change.passport.id),
            "passport_number": change.passport.passport_number,
            "content_hash": change.passport.content_hash,
            "signature": change.passport.signature,
            "status": change.passport.status.value,
        }

    # Cost summary
    cost_engine = CostIntelligenceEngine()
    resources = change.parsed_changes.get("resources", []) if change.parsed_changes else []
    cost_report = cost_engine.analyze_plan_cost(resources)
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

    # Linked chaos / recovery evidence for this change
    chaos_res = await db.execute(
        select(ChaosExperiment)
        .where(ChaosExperiment.change_request_id == change.id)
        .options(selectinload(ChaosExperiment.recovery_evidence))
        .order_by(ChaosExperiment.created_at.desc())
        .limit(10)
    )
    recovery_proofs = []
    for exp in chaos_res.scalars().all():
        obs = exp.observed_behavior if isinstance(exp.observed_behavior, dict) else {}
        mode = obs.get("measurement_type", "SIMULATED")
        ev = exp.recovery_evidence[0] if exp.recovery_evidence else None
        recovery_proofs.append({
            "experiment_id": str(exp.id),
            "name": exp.name,
            "experiment_type": exp.experiment_type,
            "execution_mode": mode,
            "is_simulated": mode != "ISOLATED_SANDBOX",
            "mttd_seconds": exp.detection_time_seconds,
            "mttr_seconds": exp.recovery_time_seconds,
            "availability_percent": ev.availability_percent if ev else None,
            "objective_met": ev.objective_met if ev else None,
        })

    generator = PassportGenerator()
    passport = generator.issue_passport(
        change=change,
        assessment=change.assessment,
        generated_by=current_user,
        cost_impact=cost_impact,
        recovery_proofs=recovery_proofs,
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
            "content_hash": passport.content_hash,
        },
    )
    await db.commit()
    await db.refresh(passport)

    return {
        "message": "Cloud Consequence Passport successfully generated and sealed",
        "passport_id": str(passport.id),
        "passport_number": passport.passport_number,
        "content_hash": passport.content_hash,
        "signature": passport.signature,
        "status": passport.status.value,
    }


@router.get("/{passport_id}/verify", response_model=MinimalVerificationResponse, summary="Verify Passport Cryptographic Integrity")
@router.post("/{passport_id}/verify", response_model=MinimalVerificationResponse, summary="Verify Passport Cryptographic Integrity")
async def verify_passport(
    passport_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Validate stored Passport content against canonical SHA-256 and HMAC signature within caller's tenant."""
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(ConsequencePassport)
        .join(ChangeRequest, ConsequencePassport.change_request_id == ChangeRequest.id)
        .where(ConsequencePassport.id == passport_id, ChangeRequest.tenant_id == tenant_id)
    )
    passport = result.scalar_one_or_none()
    if not passport:
        raise HTTPException(status_code=404, detail="Passport not found")

    generator = PassportGenerator()
    is_valid = generator.verify_integrity(
        content=passport.content,
        content_hash=passport.content_hash,
        signature=passport.signature,
    )

    return MinimalVerificationResponse(
        passport_number=passport.passport_number,
        status=passport.status.value,
        is_valid=is_valid,
        content_hash=passport.content_hash,
        issued_at=passport.issued_at,
    )


@router.post("/{passport_id}/verify-tamper", summary="Demonstrate Cryptographic Tamper Detection")
async def verify_tamper_demonstration(
    passport_id: UUID,
    req: TamperCheckRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Re-verifies an altered copy of the Passport payload (in-memory only, DB untouched)
    against the original stored content_hash and HMAC signature to demonstrate tamper failure.
    """
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(ConsequencePassport)
        .join(ChangeRequest, ConsequencePassport.change_request_id == ChangeRequest.id)
        .where(ConsequencePassport.id == passport_id, ChangeRequest.tenant_id == tenant_id)
    )
    passport = result.scalar_one_or_none()
    if not passport:
        raise HTTPException(status_code=404, detail="Passport not found")

    generator = PassportGenerator()
    original_valid = generator.verify_integrity(
        content=passport.content,
        content_hash=passport.content_hash,
        signature=passport.signature,
    )

    if req.tampered_content is not None:
        tampered = req.tampered_content
    else:
        tampered = copy.deepcopy(passport.content or {})
        dep = tampered.setdefault("dependency_and_blast_radius", {})
        dep["risk_score"] = req.modified_risk_score if req.modified_risk_score is not None else 0.0
        dep["risk_level"] = "info"
        tampered["_tamper_simulation_note"] = "Altered risk score from 80 -> 0 without server HMAC key"

    tampered_hash = generator.compute_hash(tampered)
    tampered_valid = generator.verify_integrity(
        content=tampered,
        content_hash=passport.content_hash,
        signature=passport.signature,
    )

    return {
        "passport_number": passport.passport_number,
        "original_valid": original_valid,
        "tampered_valid": tampered_valid,
        "stored_content_hash": passport.content_hash,
        "recomputed_tampered_hash": tampered_hash,
        "hashes_match": tampered_hash == passport.content_hash,
        "explanation": (
            "Tampering detected! Recomputed SHA-256 of modified payload does not match stored digest or HMAC-SHA256 signature."
            if not tampered_valid
            else "Payload matched stored cryptographic signature."
        ),
    }
