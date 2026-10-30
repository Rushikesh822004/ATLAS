"""ATLAS — Security Intelligence Routes"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import SecurityFinding, User

router = APIRouter(prefix="/security")

@router.get("/findings", summary="Security Findings")
async def list_findings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(SecurityFinding).where(SecurityFinding.is_resolved == False)
        .order_by(SecurityFinding.found_at.desc()).limit(50)
    )
    findings = result.scalars().all()
    return [
        {
            "id": str(f.id),
            "check_id": f.check_id,
            "title": f.title,
            "severity": f.severity.value,
            "remediation": f.remediation,
            "found_at": f.found_at.isoformat(),
        }
        for f in findings
    ]

