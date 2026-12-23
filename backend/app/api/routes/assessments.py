"""ATLAS — Assessment Routes (Module 03)
Enforces tenant isolation and returns full evidence-backed consequence assessment details.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user, resolve_user_tenant_id
from app.core.database import get_db
from app.models import ChangeAssessment, ChangeRequest, User

router = APIRouter(prefix="/assessments")


@router.get("/{assessment_id}", summary="Get Assessment")
async def get_assessment(
    assessment_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = resolve_user_tenant_id(current_user)
    result = await db.execute(
        select(ChangeAssessment)
        .join(ChangeRequest, ChangeAssessment.change_request_id == ChangeRequest.id)
        .where(
            ChangeAssessment.id == assessment_id,
            ChangeRequest.tenant_id == tenant_id,
        )
        .options(selectinload(ChangeAssessment.risk_findings))
    )
    assessment = result.scalar_one_or_none()
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return {
        "id": str(assessment.id),
        "change_request_id": str(assessment.change_request_id),
        "risk_score": assessment.risk_score,
        "risk_level": assessment.risk_level.value,
        "summary": assessment.summary,
        "dependency_graph": assessment.dependency_graph,
        "blast_radius": assessment.blast_radius,
        "risk_findings": [
            {
                "id": str(f.id),
                "category": f.category,
                "severity": f.severity.value,
                "title": f.title,
                "description": f.description,
                "evidence": f.evidence,
                "affected_resources": f.affected_resources,
                "confidence": f.confidence,
                "recommended_action": f.recommended_action,
            }
            for f in assessment.risk_findings
        ],
        "assessed_at": assessment.assessed_at.isoformat(),
    }
