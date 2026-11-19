"""
ATLAS — Chaos Engineering API Routes (Module 5)
Endpoints to launch, monitor, and abort controlled chaos experiments.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import (
    ChaosExperiment,
    ExperimentResult,
    ExperimentStatus,
    User,
)
from app.services.chaos.chaos_engine import (
    ChaosEngineeringEngine,
    ExperimentExecutionPlan,
)
from app.services.recovery.proof_engine import RecoveryProofEngine

router = APIRouter(prefix="/chaos")


class StartExperimentRequest(BaseModel):
    name: str = Field(min_length=3, max_length=255)
    experiment_type: str = Field(description="e.g. container_termination, cpu_stress, network_latency")
    target_resource: str = Field(description="Target container / service name")
    duration_seconds: int = Field(default=60, ge=10, le=300)
    parameters: Dict[str, Any] = Field(default_factory=dict)
    change_request_id: Optional[str] = None


@router.get("/experiments", summary="List Experiments")
async def list_experiments(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(ChaosExperiment)
        .order_by(ChaosExperiment.created_at.desc())
        .limit(50)
        .options(selectinload(ChaosExperiment.recovery_evidence))
    )
    experiments = result.scalars().all()
    return [
        {
            "id": str(e.id),
            "name": e.name,
            "type": e.experiment_type,
            "status": e.status.value,
            "result": e.result.value if e.result else None,
            "mttd_seconds": e.detection_time_seconds,
            "mttr_seconds": e.recovery_time_seconds,
            "failed_requests": e.failed_requests,
            "created_at": e.created_at.isoformat(),
        }
        for e in experiments
    ]


@router.post("/experiments", status_code=status.HTTP_201_CREATED, summary="Execute Controlled Experiment")
async def execute_experiment(
    req: StartExperimentRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Executes a controlled chaos engineering experiment in an isolated test environment.
    Applies safety guardrails, measures recovery metrics, and persists proof.
    """
    engine = ChaosEngineeringEngine()
    plan = ExperimentExecutionPlan(
        experiment_type=req.experiment_type,
        target_resource=req.target_resource,
        duration_seconds=req.duration_seconds,
        parameters=req.parameters,
    )

    try:
        execution = engine.execute_controlled_simulation(plan)
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    experiment = ChaosExperiment(
        created_by_id=current_user.id,
        name=req.name,
        experiment_type=req.experiment_type,
        target={"resource": req.target_resource},
        configuration={"duration_seconds": req.duration_seconds, "parameters": req.parameters},
        status=execution.status,
        started_at=datetime.now(timezone.utc),
        ended_at=datetime.now(timezone.utc),
        observed_behavior=execution.observed_behavior,
        failed_requests=execution.failed_requests,
        detection_time_seconds=execution.detection_time_seconds,
        recovery_time_seconds=execution.recovery_time_seconds,
        result=execution.result,
    )
    db.add(experiment)
    await db.flush()

    # Generate Recovery Proof Evidence
    proof_engine = RecoveryProofEngine()
    eval_res = proof_engine.evaluate_experiment(
        experiment=experiment,
        telemetry={
            "detection_time_seconds": execution.detection_time_seconds,
            "recovery_time_seconds": execution.recovery_time_seconds,
            "failed_requests": execution.failed_requests,
            "total_requests": execution.total_requests,
        },
    )
    evidence = proof_engine.create_evidence_record(
        experiment_id=experiment.id,
        evaluation=eval_res,
    )
    db.add(evidence)

    await db.commit()
    await db.refresh(experiment)

    return {
        "message": "Experiment executed successfully and recovery evidence verified",
        "experiment_id": str(experiment.id),
        "name": experiment.name,
        "type": experiment.experiment_type,
        "status": experiment.status.value,
        "result": experiment.result.value,
        "mttd_seconds": experiment.detection_time_seconds,
        "mttr_seconds": experiment.recovery_time_seconds,
        "availability_percent": eval_res.availability_percent,
        "objective_met": eval_res.objective_met,
    }
