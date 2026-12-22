"""
ATLAS — Chaos Engineering & Recovery Proof API Routes (Module 5 & 6)
Explicitly separates:
- Mode A (SIMULATED): Deterministic simulation labeled SIMULATED.
- Mode B (ISOLATED_SANDBOX): Disposable ATLAS-owned Docker container measurements.
Also manages tenant-scoped RecoveryObjectives (RTO / RPO / MTTD / Availability SLOs).
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user, require_role
from app.api.routes.aws import match_tenant_aws_snapshot
from app.core.database import get_db
from app.models import (
    AWSConnection,
    ChangeRequest,
    ChaosExperiment,
    ExperimentResult,
    ExperimentStatus,
    InfrastructureResource,
    RecoveryEvidence,
    RecoveryObjective,
    User,
    UserRole,
)
from app.services.audit import record_audit_event
from app.services.aws.client_factory import AWSClientFactory
from app.services.chaos.chaos_engine import (
    ChaosEngineeringEngine,
    ExperimentExecutionPlan,
)
from app.services.monitoring.cloudwatch_provider import CloudWatchMetricsProvider
from app.services.recovery.proof_engine import RecoveryProofEngine

router = APIRouter(prefix="/chaos")


class StartExperimentRequest(BaseModel):
    name: str = Field(min_length=3, max_length=255)
    experiment_type: str = Field(description="e.g. container_termination, cpu_stress, network_latency")
    target_resource: str = Field(default="mock-sandbox-pod-1", description="Target sandbox name matching ATLAS allowlist")
    duration_seconds: int = Field(default=60, ge=10, le=300)
    parameters: dict[str, Any] = Field(default_factory=dict)
    change_request_id: UUID | None = None
    objective_id: UUID | None = None
    execution_mode: Literal["SIMULATED", "ISOLATED_SANDBOX"] = "SIMULATED"
    confirm_execution: bool = False
    auto_execute: bool = Field(default=False, description="If True, executes immediately upon creation")


class RecoveryObjectiveCreate(BaseModel):
    service_name: str = Field(min_length=2, max_length=255)
    max_mttd_seconds: float = Field(gt=0, le=3600, default=10.0)
    max_mttr_seconds: float = Field(gt=0, le=86400, default=30.0)
    min_availability_percent: float = Field(ge=0.0, le=100.0, default=99.0)


async def _get_tenant_experiment(db: AsyncSession, experiment_id: UUID, tenant_id: str) -> ChaosExperiment | None:
    stmt = (
        select(ChaosExperiment)
        .outerjoin(User, ChaosExperiment.created_by_id == User.id)
        .outerjoin(ChangeRequest, ChaosExperiment.change_request_id == ChangeRequest.id)
        .where(
            ChaosExperiment.id == experiment_id,
            (User.tenant_id == tenant_id) | (ChangeRequest.tenant_id == tenant_id),
        )
        .options(selectinload(ChaosExperiment.recovery_evidence))
    )
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


@router.get("/sandbox-status", summary="Check Docker Sandbox Availability")
async def get_sandbox_status(current_user: User = Depends(get_current_user)):
    engine = ChaosEngineeringEngine()
    return await asyncio.to_thread(engine.check_docker_sandbox_availability)


@router.get("/cloudwatch-recovery", summary="Evaluate Recovery Proof Using Live AWS CloudWatch Telemetry")
async def get_cloudwatch_recovery_status(
    connection_id: UUID | None = Query(default=None),
    objective_id: UUID | None = Query(default=None),
    lookback_minutes: int = Query(default=60, ge=5, le=1440),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Connects live tenant-matched CloudWatch metrics to RecoveryProofEngine.
    Preserves UNAVAILABLE METRICS status when no live AWS telemetry or snapshot exists.
    """
    tenant_id = getattr(current_user, "tenant_id", "default")

    objective = None
    if objective_id:
        obj_res = await db.execute(
            select(RecoveryObjective)
            .join(User, RecoveryObjective.owner_id == User.id)
            .where(RecoveryObjective.id == objective_id, User.tenant_id == tenant_id)
        )
        objective = obj_res.scalar_one_or_none()
        if not objective:
            raise HTTPException(status_code=404, detail="Recovery objective not found")

    stmt = select(AWSConnection).where(AWSConnection.tenant_id == tenant_id)
    if connection_id:
        stmt = stmt.where(AWSConnection.id == connection_id)
    else:
        stmt = stmt.where(AWSConnection.status == "connected").order_by(AWSConnection.last_validated_at.desc()).limit(1)

    conn = (await db.execute(stmt)).scalar_one_or_none()
    if connection_id and not conn:
        raise HTTPException(status_code=404, detail="AWS connection not found")

    proof_engine = RecoveryProofEngine()
    if not conn:
        cw_empty = await asyncio.to_thread(
            CloudWatchMetricsProvider().collect_for_resources,
            aws_session=None,
            region="us-east-1",
            resources=[],
        )
        return proof_engine.evaluate_cloudwatch_recovery(cw_empty, objective=objective)

    check = await asyncio.to_thread(
        AWSClientFactory().create_and_validate_session,
        region=conn.region,
        connection_mode=conn.connection_mode,
        role_arn=conn.role_arn,
        external_id=conn.external_id,
    )
    target_account = check.account_id or conn.account_id
    snap = await match_tenant_aws_snapshot(
        db,
        tenant_id=tenant_id,
        account_id=target_account,
        region=conn.region,
    )
    if snap is None and check.connected:
        return proof_engine.evaluate_cloudwatch_recovery(
            {
                "measurement_type": "UNAVAILABLE METRICS",
                "reason": (
                    f"No live AWS snapshot matched for tenant '{tenant_id}', "
                    f"account '{target_account or 'unknown'}', and region '{conn.region}'."
                ),
                "metrics": [],
            },
            objective=objective,
        )

    resources = []
    if snap:
        r_res = await db.execute(
            select(InfrastructureResource).where(InfrastructureResource.snapshot_id == snap.id)
        )
        resources = [
            {"resource_type": r.resource_type, "resource_id": r.resource_id}
            for r in r_res.scalars().all()
        ]

    cw_payload = await asyncio.to_thread(
        CloudWatchMetricsProvider().collect_for_resources,
        aws_session=check.session if check.connected else None,
        region=conn.region,
        resources=resources,
        lookback_minutes=lookback_minutes,
    )
    cw_payload["snapshot_id"] = str(snap.id) if snap else None
    cw_payload["account_id"] = target_account
    return proof_engine.evaluate_cloudwatch_recovery(cw_payload, objective=objective)


@router.get("/objectives", summary="List Declared Recovery Objectives (SLOs)")
async def list_objectives(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    stmt = (
        select(RecoveryObjective)
        .join(User, RecoveryObjective.owner_id == User.id)
        .where(User.tenant_id == tenant_id)
        .order_by(RecoveryObjective.created_at.desc())
    )
    res = await db.execute(stmt)
    objs = res.scalars().all()
    return [
        {
            "id": str(o.id),
            "service_name": o.service_name,
            "max_mttd_seconds": o.max_mttd_seconds,
            "max_mttr_seconds": o.max_mttr_seconds,
            "min_availability_percent": o.min_availability_percent,
            "created_at": o.created_at.isoformat(),
        }
        for o in objs
    ]


@router.post("/objectives", status_code=status.HTTP_201_CREATED, summary="Create Recovery Objective (SLO)")
async def create_objective(
    req: RecoveryObjectiveCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    obj = RecoveryObjective(
        owner_id=current_user.id,
        service_name=req.service_name.strip(),
        max_mttd_seconds=req.max_mttd_seconds,
        max_mttr_seconds=req.max_mttr_seconds,
        min_availability_percent=req.min_availability_percent,
    )
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return {
        "id": str(obj.id),
        "service_name": obj.service_name,
        "max_mttd_seconds": obj.max_mttd_seconds,
        "max_mttr_seconds": obj.max_mttr_seconds,
        "min_availability_percent": obj.min_availability_percent,
        "created_at": obj.created_at.isoformat(),
    }


@router.get("/experiments", summary="List Tenant Chaos Experiments")
async def list_experiments(
    change_request_id: UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    stmt = (
        select(ChaosExperiment)
        .outerjoin(User, ChaosExperiment.created_by_id == User.id)
        .outerjoin(ChangeRequest, ChaosExperiment.change_request_id == ChangeRequest.id)
        .where((User.tenant_id == tenant_id) | (ChangeRequest.tenant_id == tenant_id))
        .options(selectinload(ChaosExperiment.recovery_evidence))
    )
    if change_request_id:
        stmt = stmt.where(ChaosExperiment.change_request_id == change_request_id)

    result = await db.execute(stmt.order_by(ChaosExperiment.created_at.desc()).limit(50))
    experiments = result.scalars().all()
    output = []
    for e in experiments:
        obs = e.observed_behavior if isinstance(e.observed_behavior, dict) else {}
        cfg = e.configuration if isinstance(e.configuration, dict) else {}
        mode = obs.get("measurement_type") or cfg.get("execution_mode") or "SIMULATED"
        latest_ev = e.recovery_evidence[0] if e.recovery_evidence else None
        raw_ev = latest_ev.raw_metrics if latest_ev and isinstance(latest_ev.raw_metrics, dict) else {}
        output.append({
            "id": str(e.id),
            "name": e.name,
            "type": e.experiment_type,
            "target": e.target.get("resource") if isinstance(e.target, dict) else "mock-sandbox-pod-1",
            "change_request_id": str(e.change_request_id) if e.change_request_id else None,
            "status": e.status.value,
            "result": e.result.value if e.result else None,
            "mttd_seconds": e.detection_time_seconds,
            "mttr_seconds": e.recovery_time_seconds,
            "failed_requests": e.failed_requests,
            "availability_percent": latest_ev.availability_percent if latest_ev else None,
            "objective_met": latest_ev.objective_met if latest_ev else None,
            "rto_compliant": raw_ev.get("rto_compliant"),
            "rpo_compliant": raw_ev.get("rpo_compliant"),
            "created_at": e.created_at.isoformat(),
            "execution_mode": mode,
            "is_simulated": mode != "ISOLATED_SANDBOX",
            "observed_behavior": obs,
        })
    return output


@router.post("/experiments", status_code=status.HTTP_201_CREATED, summary="Create or Execute Controlled Experiment")
async def execute_experiment(
    req: StartExperimentRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    """
    Stages or executes a controlled chaos experiment.
    - Strips any untrusted override flags from client parameters.
    - Mode B (`ISOLATED_SANDBOX`) requires explicit `confirm_execution=True` and live Docker daemon.
    """
    tenant_id = getattr(current_user, "tenant_id", "default")
    if req.change_request_id:
        cr_res = await db.execute(
            select(ChangeRequest).where(
                ChangeRequest.id == req.change_request_id,
                ChangeRequest.tenant_id == tenant_id,
            )
        )
        if not cr_res.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Associated change request not found")

    objective = None
    if req.objective_id:
        obj_res = await db.execute(
            select(RecoveryObjective)
            .join(User, RecoveryObjective.owner_id == User.id)
            .where(
                RecoveryObjective.id == req.objective_id,
                User.tenant_id == tenant_id,
            )
        )
        objective = obj_res.scalar_one_or_none()
        if not objective:
            raise HTTPException(status_code=404, detail="Recovery objective not found")

    # Enforce Mode B (ISOLATED_SANDBOX) Docker chaos strictly for Admin
    if req.execution_mode == "ISOLATED_SANDBOX" and current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Isolated Docker sandbox chaos execution requires Admin privileges. Engineers may run Mode A (SIMULATED) experiments.",
        )

    # Never trust client-provided bypass parameters
    safe_params = {k: v for k, v in (req.parameters or {}).items() if k != "authorized_sandbox_override"}

    engine = ChaosEngineeringEngine()
    plan = ExperimentExecutionPlan(
        experiment_type=req.experiment_type,
        target_resource=req.target_resource,
        duration_seconds=req.duration_seconds,
        parameters=safe_params,
        execution_mode=req.execution_mode,
    )

    try:
        engine.validate_plan(plan)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not req.auto_execute:
        experiment = ChaosExperiment(
            created_by_id=current_user.id,
            change_request_id=req.change_request_id,
            name=req.name,
            experiment_type=req.experiment_type,
            target={"resource": req.target_resource},
            configuration={
                "duration_seconds": req.duration_seconds,
                "parameters": safe_params,
                "execution_mode": req.execution_mode,
                "objective_id": str(req.objective_id) if req.objective_id else None,
            },
            status=ExperimentStatus.QUEUED,
            result=None,
        )
        db.add(experiment)
        await db.commit()
        await db.refresh(experiment)

        return {
            "message": "Experiment staged in laboratory sandbox",
            "experiment_id": str(experiment.id),
            "id": str(experiment.id),
            "name": experiment.name,
            "type": experiment.experiment_type,
            "status": experiment.status.value,
            "result": None,
            "created_at": experiment.created_at.isoformat(),
            "execution_mode": req.execution_mode,
            "is_simulated": req.execution_mode != "ISOLATED_SANDBOX",
        }

    # Immediate execution
    if req.execution_mode == "ISOLATED_SANDBOX":
        if not req.confirm_execution:
            raise HTTPException(
                status_code=400,
                detail="Explicit confirmation (confirm_execution=true) is required to run an isolated Docker sandbox experiment.",
            )
        try:
            execution = await asyncio.to_thread(engine.execute_isolated_docker_sandbox, plan)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc))
    else:
        execution = engine.execute_controlled_simulation(plan)

    experiment = ChaosExperiment(
        created_by_id=current_user.id,
        change_request_id=req.change_request_id,
        name=req.name,
        experiment_type=req.experiment_type,
        target={"resource": req.target_resource},
        configuration={
            "duration_seconds": req.duration_seconds,
            "parameters": safe_params,
            "execution_mode": req.execution_mode,
            "objective_id": str(req.objective_id) if req.objective_id else None,
        },
        status=execution.status,
        started_at=datetime.now(UTC),
        ended_at=datetime.now(UTC),
        observed_behavior=execution.observed_behavior,
        failed_requests=execution.failed_requests,
        detection_time_seconds=execution.detection_time_seconds,
        recovery_time_seconds=execution.recovery_time_seconds,
        result=execution.result,
    )
    db.add(experiment)
    await db.flush()

    proof_engine = RecoveryProofEngine()
    eval_res = proof_engine.evaluate_experiment(
        experiment=experiment,
        objective=objective,
        telemetry={
            "detection_time_seconds": execution.detection_time_seconds,
            "recovery_time_seconds": execution.recovery_time_seconds,
            "failed_requests": execution.failed_requests,
            "total_requests": execution.total_requests,
            "is_simulated": execution.is_simulated,
            "measurement_type": execution.execution_mode,
            "rpo_seconds": execution.observed_behavior.get("rpo_seconds", 0.0),
        },
    )
    evidence = proof_engine.create_evidence_record(
        experiment_id=experiment.id,
        objective_id=objective.id if objective else None,
        evaluation=eval_res,
    )
    db.add(evidence)

    await record_audit_event(
        db=db,
        user=current_user,
        action="chaos_experiment_executed",
        resource_type="chaos_experiment",
        resource_id=str(experiment.id),
        after_state={"mode": execution.execution_mode, "result": execution.result.value, "objective_met": eval_res.objective_met},
    )
    await db.commit()
    await db.refresh(experiment)

    return {
        "message": "Experiment executed and recovery evidence recorded",
        "experiment_id": str(experiment.id),
        "id": str(experiment.id),
        "name": experiment.name,
        "type": experiment.experiment_type,
        "status": experiment.status.value,
        "result": experiment.result.value if experiment.result else None,
        "mttd_seconds": experiment.detection_time_seconds,
        "mttr_seconds": experiment.recovery_time_seconds,
        "failed_requests": experiment.failed_requests,
        "availability_percent": eval_res.availability_percent,
        "objective_met": eval_res.objective_met,
        "rto_compliant": eval_res.rto_compliant,
        "rpo_compliant": eval_res.rpo_compliant,
        "execution_mode": execution.execution_mode,
        "is_simulated": execution.is_simulated,
        "is_production_proof": False,
    }


@router.post("/experiments/{experiment_id}/execute", summary="Execute Staged Experiment")
async def execute_staged_experiment(
    experiment_id: UUID,
    confirm_execution: bool = True,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    experiment = await _get_tenant_experiment(db, experiment_id, tenant_id)
    if not experiment:
        raise HTTPException(status_code=404, detail="Chaos experiment not found")

    cfg = experiment.configuration if isinstance(experiment.configuration, dict) else {}
    target_res = (
        experiment.target.get("resource", "mock-sandbox-pod-1")
        if isinstance(experiment.target, dict)
        else "mock-sandbox-pod-1"
    )
    duration_s = cfg.get("duration_seconds", 60)
    params = {k: v for k, v in (cfg.get("parameters", {}) or {}).items() if k != "authorized_sandbox_override"}
    exec_mode = cfg.get("execution_mode", "SIMULATED")

    objective = None
    if cfg.get("objective_id"):
        try:
            obj_uuid = UUID(str(cfg["objective_id"]))
        except (ValueError, TypeError):
            raise HTTPException(status_code=400, detail="Invalid recovery objective identifier")
        obj_res = await db.execute(
            select(RecoveryObjective)
            .join(User, RecoveryObjective.owner_id == User.id)
            .where(RecoveryObjective.id == obj_uuid, User.tenant_id == tenant_id)
        )
        objective = obj_res.scalar_one_or_none()
        if not objective:
            raise HTTPException(status_code=404, detail="Recovery objective not found")

    plan = ExperimentExecutionPlan(
        experiment_type=experiment.experiment_type,
        target_resource=target_res,
        duration_seconds=duration_s,
        parameters=params,
        execution_mode=exec_mode,
    )

    if exec_mode == "ISOLATED_SANDBOX" and current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Isolated Docker sandbox chaos execution requires Admin privileges.",
        )

    engine = ChaosEngineeringEngine()
    try:
        if exec_mode == "ISOLATED_SANDBOX":
            if not confirm_execution:
                raise HTTPException(status_code=400, detail="Explicit confirmation required for isolated Docker sandbox mode.")
            execution = await asyncio.to_thread(engine.execute_isolated_docker_sandbox, plan)
        else:
            execution = engine.execute_controlled_simulation(plan)
    except RuntimeError as exc:
        experiment.status = ExperimentStatus.FAILED
        experiment.result = ExperimentResult.FAILED
        experiment.abort_reason = str(exc)
        await db.commit()
        raise HTTPException(status_code=503, detail=str(exc))
    except (ValueError, PermissionError) as exc:
        experiment.status = ExperimentStatus.FAILED
        experiment.result = ExperimentResult.FAILED
        experiment.abort_reason = str(exc)
        await db.commit()
        raise HTTPException(status_code=400, detail=str(exc))

    experiment.status = execution.status
    experiment.result = execution.result
    experiment.started_at = datetime.now(UTC)
    experiment.ended_at = datetime.now(UTC)
    experiment.observed_behavior = execution.observed_behavior
    experiment.failed_requests = execution.failed_requests
    experiment.detection_time_seconds = execution.detection_time_seconds
    experiment.recovery_time_seconds = execution.recovery_time_seconds

    proof_engine = RecoveryProofEngine()
    eval_res = proof_engine.evaluate_experiment(
        experiment=experiment,
        objective=objective,
        telemetry={
            "detection_time_seconds": execution.detection_time_seconds,
            "recovery_time_seconds": execution.recovery_time_seconds,
            "failed_requests": execution.failed_requests,
            "total_requests": execution.total_requests,
            "is_simulated": execution.is_simulated,
            "measurement_type": execution.execution_mode,
            "rpo_seconds": execution.observed_behavior.get("rpo_seconds", 0.0),
        },
    )
    evidence = proof_engine.create_evidence_record(
        experiment_id=experiment.id,
        objective_id=objective.id if objective else None,
        evaluation=eval_res,
    )
    db.add(evidence)
    await db.commit()
    await db.refresh(experiment)

    return {
        "message": "Experiment executed and recovery evidence verified",
        "experiment_id": str(experiment.id),
        "id": str(experiment.id),
        "name": experiment.name,
        "type": experiment.experiment_type,
        "status": experiment.status.value,
        "result": experiment.result.value if experiment.result else None,
        "mttd_seconds": experiment.detection_time_seconds,
        "mttr_seconds": experiment.recovery_time_seconds,
        "failed_requests": experiment.failed_requests,
        "availability_percent": eval_res.availability_percent,
        "objective_met": eval_res.objective_met,
        "rto_compliant": eval_res.rto_compliant,
        "rpo_compliant": eval_res.rpo_compliant,
        "execution_mode": execution.execution_mode,
        "is_simulated": execution.is_simulated,
        "is_production_proof": False,
    }


@router.post("/experiments/{experiment_id}/abort", summary="Emergency Stop Experiment")
async def abort_experiment(
    experiment_id: UUID,
    reason: str = "Emergency stop triggered by operator",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    experiment = await _get_tenant_experiment(db, experiment_id, tenant_id)
    if not experiment:
        raise HTTPException(status_code=404, detail="Chaos experiment not found")

    experiment.status = ExperimentStatus.ABORTED
    experiment.abort_reason = reason
    experiment.ended_at = datetime.now(UTC)
    await record_audit_event(
        db=db,
        user=current_user,
        action="chaos_experiment_aborted",
        resource_type="chaos_experiment",
        resource_id=str(experiment.id),
        after_state={"reason": reason},
    )
    await db.commit()
    return {"message": "Experiment aborted safely", "id": str(experiment.id), "status": experiment.status.value}


@router.get("/experiments/{experiment_id}/recovery", summary="Get Recovery Evidence Proof")
async def get_recovery_evidence(
    experiment_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve tenant-scoped recovery evidence clearly labeling SIMULATED vs ISOLATED_SANDBOX."""
    tenant_id = getattr(current_user, "tenant_id", "default")
    experiment = await _get_tenant_experiment(db, experiment_id, tenant_id)
    if not experiment:
        raise HTTPException(status_code=404, detail="Chaos experiment not found")

    result = await db.execute(
        select(RecoveryEvidence)
        .where(RecoveryEvidence.experiment_id == experiment_id)
        .order_by(RecoveryEvidence.recorded_at.desc())
    )
    evidence_list = result.scalars().all()
    if not evidence_list:
        raise HTTPException(status_code=404, detail="No recovery evidence found for this experiment")

    output = []
    for ev in evidence_list:
        raw = ev.raw_metrics if isinstance(ev.raw_metrics, dict) else {}
        is_sim = bool(raw.get("is_simulated", True))
        mode = raw.get("measurement_mode", "SIMULATED")
        output.append({
            "id": str(ev.id),
            "experiment_id": str(ev.experiment_id),
            "mttd_seconds": ev.mttd_seconds,
            "mttr_seconds": ev.mttr_seconds,
            "availability_percent": ev.availability_percent,
            "success_rate": ev.success_rate,
            "objective_met": ev.objective_met,
            "rto_compliant": raw.get("rto_compliant", ev.objective_met),
            "rpo_compliant": raw.get("rpo_compliant", True),
            "raw_metrics": raw,
            "recorded_at": ev.recorded_at.isoformat(),
            "execution_mode": mode,
            "is_simulated": is_sim,
            "disclosure": (
                "Measurement recorded from deterministic simulation model; not actual production telemetry."
                if is_sim
                else "Measurement observed inside isolated ATLAS disposable Docker container; not production AWS telemetry."
            ),
        })
    return output
