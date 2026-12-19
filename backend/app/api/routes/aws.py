"""
ATLAS — Read-Only AWS Connection, Discovery & Live CloudWatch Telemetry Routes (Sections 4, 8, 9)
Supports STS AssumeRole with External ID, never accepts or stores permanent secret keys in DB/UI.
"""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user, require_role
from app.core.database import get_db
from app.models import AWSConnection, InfrastructureResource, InfrastructureSnapshot, User
from app.services.audit import record_audit_event
from app.services.aws.client_factory import AWSClientFactory, validate_role_arn
from app.services.aws.discovery_service import AWSDiscoveryService
from app.services.aws.security_auditor import AWSSecurityAuditor
from app.services.monitoring.cloudwatch_provider import CloudWatchMetricsProvider

router = APIRouter(prefix="/aws")


class AWSConnectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # Reject unexpected credential fields such as aws_secret_access_key

    name: str = Field(min_length=2, max_length=255)
    region: str = Field(default="us-east-1", max_length=50)
    connection_mode: str = Field(default="sts_assume_role")  # "sts_assume_role" | "ambient_iam"
    role_arn: str | None = Field(default=None, max_length=512)
    external_id: str | None = Field(default=None, max_length=255)


def _serialize_conn(conn: AWSConnection) -> dict:
    return {
        "id": str(conn.id),
        "name": conn.name,
        "account_id": conn.account_id,
        "role_arn": conn.role_arn,
        "has_external_id": bool(conn.external_id),
        "region": conn.region,
        "connection_mode": conn.connection_mode,
        "status": conn.status,
        "last_validated_at": conn.last_validated_at.isoformat() if conn.last_validated_at else None,
        "last_error": conn.last_error,
        "service_permissions": conn.service_permissions or {},
        "created_at": conn.created_at.isoformat(),
    }


@router.get("/connections", summary="List Tenant AWS Connections")
async def list_aws_connections(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    res = await db.execute(
        select(AWSConnection)
        .where(AWSConnection.tenant_id == tenant_id)
        .order_by(AWSConnection.created_at.desc())
    )
    items = [_serialize_conn(c) for c in res.scalars().all()]
    any_connected = any(i["status"] == "connected" for i in items)
    return {
        "overall_status": "CONNECTED" if any_connected else "NOT CONNECTED",
        "connections": items,
        "security_note": "ATLAS uses temporary STS credentials via IAM Role assumption and never stores permanent AWS secret keys.",
    }


@router.post("/connections", status_code=status.HTTP_201_CREATED, summary="Register Read-Only AWS Connection")
async def create_aws_connection(
    payload: AWSConnectionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    if payload.connection_mode not in ("sts_assume_role", "ambient_iam"):
        raise HTTPException(status_code=400, detail="connection_mode must be 'sts_assume_role' or 'ambient_iam'.")

    cleaned_arn = None
    if payload.connection_mode == "sts_assume_role":
        if not payload.role_arn:
            raise HTTPException(status_code=400, detail="role_arn is required for sts_assume_role connections.")
        try:
            cleaned_arn = validate_role_arn(payload.role_arn)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    tenant_id = getattr(current_user, "tenant_id", "default")
    conn = AWSConnection(
        tenant_id=tenant_id,
        created_by_id=current_user.id,
        name=payload.name.strip(),
        role_arn=cleaned_arn,
        external_id=payload.external_id.strip() if payload.external_id else None,
        region=payload.region.strip() or "us-east-1",
        connection_mode=payload.connection_mode,
        status="not_connected",
        service_permissions={},
    )
    db.add(conn)
    await db.flush()
    await record_audit_event(
        db=db,
        user=current_user,
        action="aws_connection_created",
        resource_type="aws_connection",
        resource_id=str(conn.id),
        after_state={"name": conn.name, "mode": conn.connection_mode, "region": conn.region},
    )
    await db.commit()
    await db.refresh(conn)
    return _serialize_conn(conn)


@router.post("/connections/{conn_id}/validate", summary="Validate AWS STS Connection")
async def validate_aws_connection(
    conn_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    res = await db.execute(
        select(AWSConnection).where(AWSConnection.id == conn_id, AWSConnection.tenant_id == tenant_id)
    )
    conn = res.scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=404, detail="AWS connection not found")

    factory = AWSClientFactory()
    check = factory.create_and_validate_session(
        region=conn.region,
        connection_mode=conn.connection_mode,
        role_arn=conn.role_arn,
        external_id=conn.external_id,
    )

    conn.status = check.status
    conn.last_validated_at = datetime.now(UTC)
    if check.connected:
        conn.account_id = check.account_id
        conn.last_error = None
    else:
        conn.last_error = check.reason

    await record_audit_event(
        db=db,
        user=current_user,
        action="aws_connection_validated",
        resource_type="aws_connection",
        resource_id=str(conn.id),
        after_state={"status": conn.status, "account_id": conn.account_id},
    )
    await db.commit()
    await db.refresh(conn)

    return {
        "connected": check.connected,
        "connection": _serialize_conn(conn),
        "reason": check.reason,
    }


@router.post("/connections/{conn_id}/discover", summary="Run Paginated Read-Only AWS Resource Discovery & Security Scan")
async def discover_from_aws_connection(
    conn_id: UUID,
    snapshot_name: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    res = await db.execute(
        select(AWSConnection).where(AWSConnection.id == conn_id, AWSConnection.tenant_id == tenant_id)
    )
    conn = res.scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=404, detail="AWS connection not found")

    factory = AWSClientFactory()
    check = factory.create_and_validate_session(
        region=conn.region,
        connection_mode=conn.connection_mode,
        role_arn=conn.role_arn,
        external_id=conn.external_id,
    )
    if not check.connected or check.session is None:
        conn.status = check.status
        conn.last_error = check.reason
        await db.commit()
        raise HTTPException(status_code=503, detail=check.reason or "AWS connection not validated.")

    conn.status = "connected"
    conn.account_id = check.account_id
    conn.last_validated_at = datetime.now(UTC)
    conn.last_error = None

    collector = AWSDiscoveryService(client_factory=factory)
    outcome = collector.collect_into_memory(
        aws_session=check.session,
        account_id=check.account_id or "unknown",
        region=conn.region,
    )
    conn.service_permissions = outcome.service_permissions

    snapshot = await collector.persist_discovery(
        db=db,
        outcome=outcome,
        tenant_id=tenant_id,
        user_id=current_user.id,
        snapshot_name=snapshot_name or f"AWS {conn.region} ({check.account_id})",
        account_id=check.account_id or "unknown",
        region=conn.region,
    )

    auditor = AWSSecurityAuditor()
    raw_findings = auditor.evaluate_resources(
        resources=outcome.resources,
        account_id=check.account_id or "unknown",
        region=conn.region,
        tenant_id=tenant_id,
        snapshot_id=str(snapshot.id),
    )
    added_findings = await auditor.persist_deduplicated_findings(
        db=db,
        findings=raw_findings,
        tenant_id=tenant_id,
    )

    await record_audit_event(
        db=db,
        user=current_user,
        action="aws_live_discovery",
        resource_type="infrastructure_snapshot",
        resource_id=str(snapshot.id),
        after_state={
            "account_id": check.account_id,
            "region": conn.region,
            "resources_discovered": len(outcome.resources),
            "security_findings_added": added_findings,
            "discovery_status": outcome.status,
        },
    )
    await db.commit()

    return {
        "status": outcome.status,
        "snapshot_id": str(snapshot.id),
        "snapshot_name": snapshot.name,
        "account_id": check.account_id,
        "region": conn.region,
        "resources_discovered": len(outcome.resources),
        "availability_zones": outcome.availability_zones,
        "service_permissions": outcome.service_permissions,
        "security_findings_added": added_findings,
    }


@router.get("/connections/{conn_id}/metrics", summary="Fetch Read-Only Live CloudWatch Metrics")
async def get_connection_cloudwatch_metrics(
    conn_id: UUID,
    lookback_minutes: int = 60,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    res = await db.execute(
        select(AWSConnection).where(AWSConnection.id == conn_id, AWSConnection.tenant_id == tenant_id)
    )
    conn = res.scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=404, detail="AWS connection not found")

    # Fetch latest tenant snapshot resources to query metrics cleanly
    snap_res = await db.execute(
        select(InfrastructureSnapshot)
        .where(InfrastructureSnapshot.tenant_id == tenant_id)
        .order_by(InfrastructureSnapshot.captured_at.desc())
        .limit(1)
    )
    snap = snap_res.scalar_one_or_none()
    resources = []
    if snap:
        r_res = await db.execute(
            select(InfrastructureResource).where(InfrastructureResource.snapshot_id == snap.id)
        )
        resources = [
            {"resource_type": r.resource_type, "resource_id": r.resource_id}
            for r in r_res.scalars().all()
        ]

    factory = AWSClientFactory()
    check = factory.create_and_validate_session(
        region=conn.region,
        connection_mode=conn.connection_mode,
        role_arn=conn.role_arn,
        external_id=conn.external_id,
    )
    provider = CloudWatchMetricsProvider()
    return provider.collect_for_resources(
        aws_session=check.session if check.connected else None,
        region=conn.region,
        resources=resources,
        lookback_minutes=max(5, min(lookback_minutes, 1440)),
    )


@router.delete("/connections/{conn_id}", summary="Delete AWS Connection")
async def delete_aws_connection(
    conn_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    res = await db.execute(
        select(AWSConnection).where(AWSConnection.id == conn_id, AWSConnection.tenant_id == tenant_id)
    )
    conn = res.scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=404, detail="AWS connection not found")

    await db.delete(conn)
    await record_audit_event(
        db=db,
        user=current_user,
        action="aws_connection_deleted",
        resource_type="aws_connection",
        resource_id=str(conn_id),
    )
    await db.commit()
    return {"deleted": True, "id": str(conn_id)}

