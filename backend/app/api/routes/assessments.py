"""ATLAS — Assessment Routes"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import ChangeAssessment, User

router = APIRouter(prefix="/assessments")

@router.get("/{assessment_id}", summary="Get Assessment")
async def get_assessment(
    assessment_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(ChangeAssessment).where(ChangeAssessment.id == assessment_id)
        .options(selectinload(ChangeAssessment.risk_findings))
    )
    assessment = result.scalar_one_or_none()
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return {
        "id": str(assessment.id),
        "risk_score": assessment.risk_score,
        "risk_level": assessment.risk_level.value,
        "summary": assessment.summary,
        "blast_radius": assessment.blast_radius,
        "risk_findings": [
            {
                "id": str(f.id),
                "category": f.category,
                "severity": f.severity.value,
                "title": f.title,
                "description": f.description,
                "confidence": f.confidence,
                "recommended_action": f.recommended_action,
            }
            for f in assessment.risk_findings
        ],
        "assessed_at": assessment.assessed_at.isoformat(),
    }

