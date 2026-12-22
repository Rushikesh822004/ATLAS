"""
ATLAS — Simulation API Routes (Module 04)
Counterfactual scenario exploration, configuration comparison, and persisted scenario history.
"""
from __future__ import annotations

import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user, require_role
from app.core.database import get_db
from app.models import ChangeRequest, SimulationScenario, TenantPlatformSetting, User, UserRole
from app.schemas import SimulationScenarioResponse
from app.services.simulation.simulator import CounterfactualSimulator

router = APIRouter(prefix="/simulations")


class ScenarioCompareRequest(BaseModel):
    name: str | None = "Counterfactual Permutation"
    change_request_id: UUID | None = None
    baseline_instance_type: str = Field(default="t3.medium")
    baseline_count: int = Field(default=2, ge=1, le=100)
    alternative_instance_type: str = Field(default="c6i.xlarge")
    alternative_count: int = Field(default=4, ge=1, le=100)
    multi_az: bool = Field(default=True)
    persist: bool = Field(default=True)


@router.post("/compare", summary="Compare Counterfactual Scenarios")
async def compare_scenarios(
    req: ScenarioCompareRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    """
    Simulates and compares infrastructure permutations.
    Validates optional change_request_id belongs to current_user's tenant.
    """
    tenant_id = getattr(current_user, "tenant_id", "default")
    if current_user.role == UserRole.ENGINEER:
        pref = (
            await db.execute(
                select(TenantPlatformSetting).where(TenantPlatformSetting.tenant_id == tenant_id)
            )
        ).scalar_one_or_none()
        if pref and not pref.allow_engineer_simulations:
            raise HTTPException(
                status_code=403,
                detail="Engineer counterfactual simulations are disabled by Admin platform settings.",
            )
    if req.change_request_id:
        cr_res = await db.execute(
            select(ChangeRequest).where(
                ChangeRequest.id == req.change_request_id,
                ChangeRequest.tenant_id == tenant_id,
            )
        )
        if not cr_res.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Associated change request not found")

    simulator = CounterfactualSimulator()
    result = simulator.compare_compute_scenario(
        baseline_instance_type=req.baseline_instance_type,
        baseline_count=req.baseline_count,
        alternative_instance_type=req.alternative_instance_type,
        alternative_count=req.alternative_count,
        multi_az=req.multi_az,
    )

    comparison_dict = {
        "baseline": result.baseline_summary,
        "alternative": result.alternative_summary,
        "cost_difference_monthly": result.cost_difference_monthly,
        "cost_percent_change": result.cost_percent_change,
        "availability_improvement_score": result.availability_improvement_score,
        "recommendation": result.recommendation,
        "modeled_assumptions": result.modeled_assumptions,
        "risk_changes": result.risk_changes,
    }

    if req.persist:
        scenario = SimulationScenario(
            id=uuid.uuid4(),
            change_request_id=req.change_request_id,
            created_by_id=current_user.id,
            name=req.name or "Compute Permutation Analysis",
            description=f"Comparison of {req.baseline_count}x {req.baseline_instance_type} vs {req.alternative_count}x {req.alternative_instance_type}",
            baseline_config={"instance_type": req.baseline_instance_type, "count": req.baseline_count},
            alternative_config={"instance_type": req.alternative_instance_type, "count": req.alternative_count, "multi_az": req.multi_az},
            comparison_result=comparison_dict,
            status="completed",
        )
        db.add(scenario)
        await db.commit()

    return comparison_dict


@router.get("/history", response_model=list[SimulationScenarioResponse], summary="List Persisted Simulation Scenarios")
async def list_simulation_history(
    change_request_id: UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieves persisted simulation scenario records scoped strictly to caller's tenant."""
    tenant_id = getattr(current_user, "tenant_id", "default")
    query = (
        select(SimulationScenario)
        .outerjoin(User, SimulationScenario.created_by_id == User.id)
        .outerjoin(ChangeRequest, SimulationScenario.change_request_id == ChangeRequest.id)
        .where((User.tenant_id == tenant_id) | (ChangeRequest.tenant_id == tenant_id))
    )
    if change_request_id:
        query = query.where(SimulationScenario.change_request_id == change_request_id)
    result = await db.execute(query.order_by(SimulationScenario.created_at.desc()).limit(50))
    return result.scalars().all()


@router.get("/scenarios", summary="List Pre-configured Scenarios")
async def list_scenarios(current_user: User = Depends(get_current_user)):
    return {
        "scenarios": [
            {
                "id": "scen-01",
                "name": "Production Compute Scale-Out",
                "description": "Upgrade from 2x t3.medium to 4x c6i.xlarge across Multi-AZ",
                "category": "compute",
            },
            {
                "id": "scen-02",
                "name": "Database High-Availability Switch",
                "description": "Convert Single-AZ db.m5.large to Multi-AZ with automated failover",
                "category": "database",
            },
            {
                "id": "scen-03",
                "name": "Compute Sizing Cost Optimization",
                "description": "Downsize 4x c6i.xlarge to 4x t3.xlarge for non-compute-bound services",
                "category": "cost",
            },
        ],
        "total": 3,
    }
