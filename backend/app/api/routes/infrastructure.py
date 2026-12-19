"""
ATLAS — Infrastructure Routes (Module 10)
Snapshots, resource discovery, and Boto3 credential chain integration.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user, require_role
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.models import InfrastructureResource, InfrastructureSnapshot, User
from app.schemas import ResourceResponse, SnapshotResponse
from app.services.graph.dependency_graph import (
    CRITICAL_RESOURCE_TYPES,
    DEPENDENCY_RULES,
    find_articulation_points_hopcroft_tarjan,
)

router = APIRouter(prefix="/infrastructure")
settings = get_settings()
logger = get_logger(__name__)

CATEGORY_MAP: dict[str, str] = {
    "aws_instance": "compute",
    "aws_autoscaling_group": "compute",
    "aws_lambda_function": "compute",
    "aws_rds_instance": "database",
    "aws_rds_cluster": "database",
    "aws_elasticache_cluster": "database",
    "aws_security_group": "security",
    "aws_iam_role": "security",
    "aws_subnet": "network",
    "aws_vpc": "network",
    "aws_route_table": "network",
    "aws_internet_gateway": "network",
    "aws_nat_gateway": "network",
    "aws_lb": "network",
    "aws_alb": "network",
}


def build_snapshot_graph(resources: list[InfrastructureResource]) -> dict:
    """
    Constructs dependency graph from stored infrastructure resources.
    1. Checks explicit configuration references.
    2. Infers architectural dependency relationships based on AWS patterns.
    3. Analyzes articulation points and labels potential topological chokepoints.
    """
    nodes = []
    edges = []
    undirected_adj: dict[str, set[str]] = {}

    res_dicts = []
    for r in resources:
        addr = f"{r.resource_type}.{r.resource_name}"
        config = r.configuration if isinstance(r.configuration, dict) else {}
        res_dicts.append({
            "address": addr,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "resource_name": r.resource_name,
            "region": r.region,
            "health_status": r.health_status.value if hasattr(r.health_status, "value") else str(r.health_status),
            "configuration": config,
        })
        undirected_adj[addr] = set()

    for r in res_dicts:
        src_addr = r["address"]
        src_type = r["resource_type"]
        config = r.get("configuration", {})

        # 1. Check explicit references in configuration
        explicit_targets = set()
        for k, v in config.items():
            for other in res_dicts:
                if other["address"] != src_addr and (v == other["resource_id"] or v == other["resource_name"]):
                    explicit_targets.add(other["address"])
                    edges.append({
                        "id": f"{src_addr}->{other['address']}",
                        "source": src_addr,
                        "target": other["address"],
                        "relationship": "explicit_reference",
                        "is_inferred": False,
                        "label": f"Explicit ({k})",
                        "weight": 2.0 if other["resource_type"] in CRITICAL_RESOURCE_TYPES else 1.0,
                    })
                    undirected_adj[src_addr].add(other["address"])
                    undirected_adj[other["address"]].add(src_addr)

        # 2. Inferred architectural relationships for unlinked dependencies
        dep_types = DEPENDENCY_RULES.get(src_type, [])
        for dep_type in dep_types:
            for other in res_dicts:
                tgt_addr = other["address"]
                if tgt_addr != src_addr and other["resource_type"] == dep_type and tgt_addr not in explicit_targets:
                    edges.append({
                        "id": f"{src_addr}->{tgt_addr}",
                        "source": src_addr,
                        "target": tgt_addr,
                        "relationship": "inferred_architectural_dependency",
                        "is_inferred": True,
                        "label": "Inferred Architectural Dependency",
                        "weight": 2.0 if other["resource_type"] in CRITICAL_RESOURCE_TYPES else 1.0,
                    })
                    undirected_adj[src_addr].add(tgt_addr)
                    undirected_adj[tgt_addr].add(src_addr)

    articulation_points = find_articulation_points_hopcroft_tarjan(undirected_adj)

    for r in res_dicts:
        addr = r["address"]
        r_type = r["resource_type"]
        is_chokepoint = addr in articulation_points
        nodes.append({
            "id": addr,
            "type": r_type,
            "category": CATEGORY_MAP.get(r_type, "other"),
            "action": "no-op",
            "is_critical": r_type in CRITICAL_RESOURCE_TYPES,
            "is_destructive": False,
            "is_spof": is_chokepoint,
            "is_topological_chokepoint": is_chokepoint,
            "resource_id": r["resource_id"],
            "resource_name": r["resource_name"],
        })

    return {
        "nodes": nodes,
        "edges": edges,
        "metrics": {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "density": round(len(edges) / (len(nodes) * (len(nodes) - 1)), 4) if len(nodes) > 1 else 0.0,
            "is_dag": True,
        },
        "single_points_of_failure": articulation_points,
        "topological_chokepoints": articulation_points,
        "spof_note": "Potential topological chokepoint based on single-subnet architecture in snapshot, not a confirmed production SPOF.",
        "connected_components": 1 if nodes else 0,
        "inferred_relationships_count": sum(1 for e in edges if e.get("is_inferred")),
        "explicit_relationships_count": sum(1 for e in edges if not e.get("is_inferred")),
    }


@router.get("/snapshots", response_model=list[SnapshotResponse], summary="List Snapshots")
async def list_snapshots(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(InfrastructureSnapshot)
        .where(InfrastructureSnapshot.tenant_id == tenant_id)
        .order_by(InfrastructureSnapshot.captured_at.desc())
        .limit(50)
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


@router.post("/snapshots/trigger", response_model=SnapshotResponse, status_code=status.HTTP_201_CREATED, summary="Trigger Cloud Discovery Snapshot")
async def trigger_snapshot(
    name: str = "Live Cloud Discovery Snapshot",
    region: str = "us-east-1",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    """
    Triggers read-only cloud infrastructure discovery via standard IAM / STS credential chain.
    Persists discovered VPC, Subnet, SG, EC2, S3, RDS, ELBv2, and IAM resources + relationships.
    Returns graceful HTTP 503 if AWS credentials/library are unconfigured or unavailable.
    """
    from app.services.aws.client_factory import AWSClientFactory
    from app.services.aws.discovery_service import AWSDiscoveryService
    from app.services.aws.security_auditor import AWSSecurityAuditor

    check = AWSClientFactory().create_and_validate_session(
        region=region,
        connection_mode="ambient_iam",
    )
    if not check.connected or check.session is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=check.reason or "AWS Cloud Discovery unavailable.",
        )

    tenant_id = getattr(current_user, "tenant_id", "default")
    collector = AWSDiscoveryService()
    outcome = collector.collect_into_memory(
        aws_session=check.session,
        account_id=check.account_id or "unknown",
        region=check.region,
    )
    snapshot = await collector.persist_discovery(
        db=db,
        outcome=outcome,
        tenant_id=tenant_id,
        user_id=current_user.id,
        snapshot_name=name,
        account_id=check.account_id or "unknown",
        region=check.region,
    )
    auditor = AWSSecurityAuditor()
    raw_sec = auditor.evaluate_resources(
        resources=outcome.resources,
        account_id=check.account_id or "unknown",
        region=check.region,
        tenant_id=tenant_id,
        snapshot_id=str(snapshot.id),
    )
    await auditor.persist_deduplicated_findings(db=db, findings=raw_sec, tenant_id=tenant_id)
    await db.commit()
    await db.refresh(snapshot)

    item = SnapshotResponse.model_validate(snapshot)
    item.resource_count = len(outcome.resources)
    return item


@router.get("/snapshots/{snapshot_id}/resources", response_model=list[ResourceResponse])
async def list_resources(
    snapshot_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(InfrastructureSnapshot).where(
            InfrastructureSnapshot.id == snapshot_id,
            InfrastructureSnapshot.tenant_id == tenant_id,
        )
    )
    snapshot = result.scalar_one_or_none()
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Snapshot not found",
        )

    res_result = await db.execute(
        select(InfrastructureResource).where(InfrastructureResource.snapshot_id == snapshot_id)
    )
    return res_result.scalars().all()


@router.get("/snapshots/{snapshot_id}/topology", summary="Snapshot Dependency Topology")
async def get_snapshot_topology(
    snapshot_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Constructs and returns infrastructure dependency graph for the specified snapshot.
    Derives explicit configuration references and inferred architectural relationships.
    """
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(InfrastructureSnapshot).where(
            InfrastructureSnapshot.id == snapshot_id,
            InfrastructureSnapshot.tenant_id == tenant_id,
        )
    )
    snapshot = result.scalar_one_or_none()
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Snapshot not found",
        )

    res_result = await db.execute(
        select(InfrastructureResource).where(InfrastructureResource.snapshot_id == snapshot_id)
    )
    resources = res_result.scalars().all()
    return build_snapshot_graph(resources)
