"""
ATLAS — Simulation API Routes (Module 4)
Counterfactual scenario exploration and configuration comparison.
"""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.routes.auth import get_current_user
from app.models import User
from app.services.simulation.simulator import CounterfactualSimulator

router = APIRouter(prefix="/simulations")


class ScenarioCompareRequest(BaseModel):
    baseline_instance_type: str = Field(default="t3.medium")
    baseline_count: int = Field(default=2, ge=1, le=100)
    alternative_instance_type: str = Field(default="c6i.xlarge")
    alternative_count: int = Field(default=4, ge=1, le=100)
    multi_az: bool = Field(default=True)


@router.post("/compare", summary="Compare Counterfactual Scenarios")
async def compare_scenarios(
    req: ScenarioCompareRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Simulates and compares infrastructure permutations.
    Calculates cost delta and modeled resilience gain.
    """
    simulator = CounterfactualSimulator()
    result = simulator.compare_compute_scenario(
        baseline_instance_type=req.baseline_instance_type,
        baseline_count=req.baseline_count,
        alternative_instance_type=req.alternative_instance_type,
        alternative_count=req.alternative_count,
        multi_az=req.multi_az,
    )

    return {
        "baseline": result.baseline_summary,
        "alternative": result.alternative_summary,
        "cost_difference_monthly": result.cost_difference_monthly,
        "cost_percent_change": result.cost_percent_change,
        "availability_improvement_score": result.availability_improvement_score,
        "recommendation": result.recommendation,
        "modeled_assumptions": result.modeled_assumptions,
    }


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
        ],
        "total": 2,
    }
