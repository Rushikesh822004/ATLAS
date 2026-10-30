"""
ATLAS — Infrastructure Routes
Snapshots and resource management.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import InfrastructureSnapshot, InfrastructureResource, User
from app.schemas import SnapshotResponse, ResourceResponse

router = APIRouter(prefix="/infrastructure")


@router.get("/snapshots", response_model=list[SnapshotResponse], summary="List Snapshots")
async def list_snapshots(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(InfrastructureSnapshot).order_by(InfrastructureSnapshot.captured_at.desc()).limit(50)
    )
    snapshots = result.scalars().all()
    output = []
    for s in snapshots:
        count_result = await db.execute(
            select(InfrastructureResource.id).where(InfrastructureResource.snapshot_id == s.id)
        )
        resource_count = len(count_result.scalars().all())
        item = SnapshotResponse.model_validate(s)
        item.resource_count = resource_count
        output.append(item)
    return output


@router.get("/snapshots/{snapshot_id}/resources", response_model=list[ResourceResponse])
async def list_resources(
    snapshot_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    snapshot = await db.get(InfrastructureSnapshot, snapshot_id)
    if not snapshot:
        raise HTTPException(status_code=404, detail="Snapshot not found")

    result = await db.execute(
        select(InfrastructureResource).where(InfrastructureResource.snapshot_id == snapshot_id)
    )
    return result.scalars().all()

