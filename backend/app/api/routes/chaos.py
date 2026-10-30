"""ATLAS — Chaos Engineering Routes"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import ChaosExperiment, User

router = APIRouter(prefix="/chaos")

@router.get("/experiments", summary="List Experiments")
async def list_experiments(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(ChaosExperiment).order_by(ChaosExperiment.created_at.desc()).limit(20))
    experiments = result.scalars().all()
    return [
        {
            "id": str(e.id),
            "name": e.name,
            "type": e.experiment_type,
            "status": e.status.value,
            "result": e.result.value if e.result else None,
            "created_at": e.created_at.isoformat(),
        }
        for e in experiments
    ]

