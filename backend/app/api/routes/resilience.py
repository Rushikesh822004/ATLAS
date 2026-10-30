"""ATLAS — Resilience Debt Routes"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import ResilienceDebt, User

router = APIRouter(prefix="/resilience")

@router.get("/debt", summary="Resilience Debt Items")
async def list_debt(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(ResilienceDebt).order_by(ResilienceDebt.created_at.desc()).limit(50))
    items = result.scalars().all()
    return [
        {
            "id": str(item.id),
            "title": item.title,
            "severity": item.severity.value,
            "status": item.status.value,
            "created_at": item.created_at.isoformat(),
        }
        for item in items
    ]

