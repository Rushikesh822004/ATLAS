"""ATLAS — Graph Routes (Module 02)
Returns real tenant-scoped dependency graph topology for a Change Request or latest change.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user, resolve_user_tenant_id
from app.core.database import get_db
from app.models import ChangeRequest, User

router = APIRouter(prefix="/graph")


@router.get("/topology", summary="Infrastructure Topology")
async def get_topology(
    change_id: UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Returns real dependency graph topology for the specified or most recent tenant Change Request."""
    tenant_id = resolve_user_tenant_id(current_user)

    stmt = (
        select(ChangeRequest)
        .where(ChangeRequest.tenant_id == tenant_id, ChangeRequest.is_active_revision.is_(True))
        .options(selectinload(ChangeRequest.assessment))
    )
    if change_id:
        stmt = stmt.where(ChangeRequest.id == change_id)
    else:
        stmt = stmt.order_by(ChangeRequest.created_at.desc()).limit(1)

    res = await db.execute(stmt)
    change = res.scalar_one_or_none()

    if change_id and not change:
        raise HTTPException(status_code=404, detail="Change request not found")

    if not change or not change.assessment or not change.assessment.dependency_graph:
        return {
            "nodes": [],
            "edges": [],
            "metrics": {"node_count": 0, "edge_count": 0, "density": 0.0, "is_dag": True},
            "single_points_of_failure": [],
            "connected_components": 0,
            "message": "No analyzed change plans yet. Submit a Terraform plan in Change Intelligence to populate the graph.",
        }

    return change.assessment.dependency_graph
