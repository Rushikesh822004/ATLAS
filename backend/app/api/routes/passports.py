"""
ATLAS — Consequence Passport API Routes (Module 11)
Cryptographic evidence passport generation, retrieval, and verification.
"""
from __future__ import annotations

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import (
    ChangeAssessment,
    ChangeRequest,
    ConsequencePassport,
    PassportStatus,
    User,
)
from app.schemas import PassportResponse
from app.services.passport.passport_generator import PassportGenerator
from app.services.cost.cost_engine import CostIntelligenceEngine

router = APIRouter(prefix="/passports")


@router.get("/", response_model=list[PassportResponse], summary="List Passports")
async def list_passports(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(ConsequencePassport).order_by(ConsequencePassport.created_at.desc()).limit(50)
    )
    return result.scalars().all()


@router.get("/{passport_id}", summary="Get Passport Detail")
async def get_passport(
    passport_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(ConsequencePassport)
        .where(ConsequencePassport.id == passport_id)
        .options(selectinload(ConsequencePassport.approval_records))
    )
    passport = result.scalar_one_or_none()
    if not passport:
        raise HTTPException(status_code=404, detail="Passport not found")

    return {
        "id": str(passport.id),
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


@router.post("/generate/{change_id}", summary="Generate Cloud Consequence Passport")
async def generate_passport(
    change_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Generates a cryptographically signed Cloud Consequence Passport for a change request.
    """
    result = await db.execute(
        select(ChangeRequest)
        .where(ChangeRequest.id == change_id)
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

    # If passport already exists, return existing
    if change.passport:
        return {
            "message": "Passport already issued for this change",
            "passport_id": str(change.passport.id),
            "passport_number": change.passport.passport_number,
            "content_hash": change.passport.content_hash,
            "status": change.passport.status.value,
        }

    # Calculate cost summary to include in passport
    cost_engine = CostIntelligenceEngine()
    resources = change.parsed_changes.get("resources", []) if change.parsed_changes else []
    cost_report = cost_engine.analyze_plan_cost(resources)
    cost_impact = {
        "estimated_monthly_delta_usd": cost_report.monthly_net_delta,
        "total_monthly_after_usd": cost_report.total_monthly_after,
        "anomalies": cost_report.anomalies,
        "pricing_source": cost_report.pricing_source,
    }

    generator = PassportGenerator()
    passport = generator.issue_passport(
        change=change,
        assessment=change.assessment,
        generated_by=current_user,
        cost_impact=cost_impact,
    )

    db.add(passport)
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


@router.post("/{passport_id}/verify", summary="Verify Passport Cryptographic Integrity")
async def verify_passport(
    passport_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Validates that the passport content has not been retroactively altered or forged.
    Compares content canonical SHA-256 against stored hash and HMAC signature.
    """
    passport = await db.get(ConsequencePassport, passport_id)
    if not passport:
        raise HTTPException(status_code=404, detail="Passport not found")

    generator = PassportGenerator()
    is_valid = generator.verify_integrity(
        content=passport.content,
        content_hash=passport.content_hash,
        signature=passport.signature,
    )

    return {
        "passport_id": str(passport.id),
        "passport_number": passport.passport_number,
        "integrity_verified": is_valid,
        "algorithm": "HMAC-SHA256",
        "verified_hash": passport.content_hash,
        "audit_note": (
            "Cryptographic signature verified: Content is authentic and unaltered."
            if is_valid
            else "INTEGRITY VIOLATION: Content digest mismatch or invalid cryptographic signature!"
        ),
    }
