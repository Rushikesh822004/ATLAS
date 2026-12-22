"""
ATLAS — Infrastructure Routes (Module 10)
Snapshots, resource discovery, and Boto3 credential chain integration.
"""
from __future__ import annotations

import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user, require_role
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.models import (
    InfrastructureResource,
    InfrastructureSnapshot,
    ResourceRelationship,
    User,
)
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
    "aws_network_interface": "network",
    "aws_network_acl": "network",
    "aws_db_subnet_group": "database",
    "aws_lb": "load_balancer",
    "aws_alb": "load_balancer",
    "aws_lb_target_group": "load_balancer",
    "aws_lb_listener": "load_balancer",
}

_NON_REL_CONFIG_KEYS = {
    "id",
    "arn",
    "role_name",
    "bucket",
    "dns_name",
    "cidr_block",
    "tags",
    "environment",
    "state",
    "status",
    "is_default",
    "is_main",
    "region",
    "protocol",
    "port",
    "health_status",
    "type",
    "scheme",
    "engine",
    "instance_type",
    "instance_class",
    "interface_type",
    "connectivity_type",
    "target_type",
    "description",
    "name",
}


def _collect_config_references(cfg: object, parent_key: str = "") -> list[tuple[str, str]]:
    """
    Recursively collect candidate (field_name, string_value) pairs from scalar,
    array, and nested dict attributes in resource configuration.
    """
    refs: list[tuple[str, str]] = []
    if isinstance(cfg, dict):
        for k, v in cfg.items():
            if not parent_key and k in _NON_REL_CONFIG_KEYS:
                continue
            field_name = k if not parent_key else parent_key
            refs.extend(_collect_config_references(v, field_name))
    elif isinstance(cfg, list | tuple | set):
        for item in cfg:
            refs.extend(_collect_config_references(item, parent_key))
    elif isinstance(cfg, str):
        val = cfg.strip()
        if val:
            refs.append((parent_key or "ref", val))
    return refs


def _compute_undirected_connected_components(adj: dict[str, set[str]]) -> int:
    visited: set[str] = set()
    components = 0
    for node in adj:
        if node in visited:
            continue
        components += 1
        stack = [node]
        while stack:
            curr = stack.pop()
            if curr in visited:
                continue
            visited.add(curr)
            for nxt in adj.get(curr, set()):
                if nxt not in visited:
                    stack.append(nxt)
    return components


def _compute_is_dag(nodes: list[str], directed_adj: dict[str, set[str]]) -> bool:
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done

    def has_cycle(u: str) -> bool:
        state[u] = 1
        for v in directed_adj.get(u, set()):
            st = state.get(v, 0)
            if st == 1:
                return True
            if st == 0 and has_cycle(v):
                return True
        state[u] = 2
        return False

    return not any(state.get(n, 0) == 0 and has_cycle(n) for n in nodes)


def build_snapshot_graph(
    resources: list[InfrastructureResource],
    relationships: list[ResourceRelationship] | None = None,
) -> dict:
    """
    Constructs dependency graph from stored infrastructure resources & relationships.
    Convention: directed edge `source -> target` means `source` DEPENDS ON `target`.
    1. Incorporates persisted ResourceRelationship rows and explicit scalar/array/nested config refs.
    2. Infers architectural dependency relationships ONLY where an explicit reference of that
       dependency resource type is absent (never fabricates unattached IAM role links).
    3. Computes true undirected connected components, DAG check, node upstream/downstream sets,
       and topological articulation points.
    """
    nodes = []
    undirected_adj: dict[str, set[str]] = {}
    directed_adj: dict[str, set[str]] = {}
    dependents_map: dict[str, set[str]] = {}

    raw_addrs = [f"{r.resource_type}.{r.resource_name}" for r in resources]
    addr_counts: dict[str, int] = {}
    for a in raw_addrs:
        addr_counts[a] = addr_counts.get(a, 0) + 1

    name_counts: dict[str, int] = {}
    for r in resources:
        if r.resource_name:
            name_counts[r.resource_name] = name_counts.get(r.resource_name, 0) + 1

    res_dicts = []
    by_db_uuid: dict[str, dict] = {}
    by_resource_id: dict[str, dict] = {}
    by_arn: dict[str, dict] = {}
    by_unique_name: dict[str, dict] = {}

    for r in resources:
        base_addr = f"{r.resource_type}.{r.resource_name}"
        addr = base_addr if addr_counts.get(base_addr, 0) <= 1 else f"{base_addr} ({r.resource_id})"
        config = r.configuration if isinstance(r.configuration, dict) else {}
        entry = {
            "db_id": str(r.id),
            "address": addr,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "resource_name": r.resource_name,
            "region": r.region,
            "health_status": r.health_status.value if hasattr(r.health_status, "value") else str(r.health_status),
            "configuration": config,
        }
        res_dicts.append(entry)
        by_db_uuid[entry["db_id"]] = entry
        if r.resource_id:
            by_resource_id[r.resource_id] = entry
        if isinstance(config.get("arn"), str) and config["arn"]:
            by_arn[config["arn"]] = entry
        if (
            r.resource_name
            and name_counts.get(r.resource_name, 0) == 1
            and r.resource_name.lower() not in ("default", "main", "primary")
        ):
            by_unique_name[r.resource_name] = entry
        undirected_adj[addr] = set()
        directed_adj[addr] = set()
        dependents_map[addr] = set()

    by_addr = {r["address"]: r for r in res_dicts}
    edge_map: dict[tuple[str, str], dict] = {}
    explicit_dep_types_by_source: dict[str, set[str]] = {r["address"]: set() for r in res_dicts}

    def _add_edge(
        src_addr: str,
        tgt_addr: str,
        *,
        relationship: str,
        is_inferred: bool,
        label: str,
        reason: str,
        source_field: str | None = None,
    ) -> None:
        if src_addr == tgt_addr or src_addr not in by_addr or tgt_addr not in by_addr:
            return
        tgt_entry = by_addr[tgt_addr]
        key = (src_addr, tgt_addr)
        existing = edge_map.get(key)
        # Never overwrite an explicit edge with an inferred edge or create duplicates
        if existing is not None:
            if not existing["is_inferred"] or is_inferred:
                return
        edge_obj: dict = {
            "id": f"{src_addr}->{tgt_addr}",
            "source": src_addr,
            "target": tgt_addr,
            "relationship": relationship,
            "is_inferred": is_inferred,
            "label": label,
            "reason": reason,
            "weight": 2.0 if tgt_entry["resource_type"] in CRITICAL_RESOURCE_TYPES else 1.0,
        }
        if source_field:
            edge_obj["source_field"] = source_field
        edge_map[key] = edge_obj
        if not is_inferred:
            explicit_dep_types_by_source[src_addr].add(tgt_entry["resource_type"])
        undirected_adj[src_addr].add(tgt_addr)
        undirected_adj[tgt_addr].add(src_addr)
        directed_adj[src_addr].add(tgt_addr)
        dependents_map[tgt_addr].add(src_addr)

    # 1A. Persisted ResourceRelationship records (authoritative explicit discovery links)
    for rel in relationships or []:
        src_e = by_db_uuid.get(str(rel.source_resource_id))
        tgt_e = by_db_uuid.get(str(rel.target_resource_id))
        if not src_e or not tgt_e:
            continue
        rel_type = rel.relationship_type or "explicit_reference"
        is_inf = rel_type.startswith("inferred")
        field_name = rel_type.removeprefix("explicit_") if rel_type.startswith("explicit_") else rel_type
        _add_edge(
            src_e["address"],
            tgt_e["address"],
            relationship="inferred_architectural_dependency" if is_inf else "explicit_reference",
            is_inferred=is_inf,
            label="Inferred Architectural Dependency" if is_inf else f"Explicit ({field_name})",
            reason=f"Persisted AWS relationship '{rel_type}'",
            source_field=None if is_inf else field_name,
        )

    # 1B. Explicit scalar, array, and nested configuration references
    for r in res_dicts:
        src_addr = r["address"]
        config = r.get("configuration", {})
        self_ids = {x for x in (r["resource_id"], r["resource_name"], config.get("arn")) if isinstance(x, str) and x}

        for field_key, ref_val in _collect_config_references(config):
            if ref_val in self_ids:
                continue
            target_entry = (
                by_resource_id.get(ref_val)
                or by_arn.get(ref_val)
                or by_unique_name.get(ref_val)
            )
            if target_entry and target_entry["address"] != src_addr:
                _add_edge(
                    src_addr,
                    target_entry["address"],
                    relationship="explicit_reference",
                    is_inferred=False,
                    label=f"Explicit ({field_key})",
                    reason=f"Explicit configuration reference in '{field_key}' -> '{ref_val}'",
                    source_field=field_key,
                )

    # 2. Inferred architectural relationships ONLY for unlinked resource types (never fabricate IAM links)
    by_type: dict[str, list[dict]] = {}
    for r in res_dicts:
        by_type.setdefault(r["resource_type"], []).append(r)

    for r in res_dicts:
        src_addr = r["address"]
        src_type = r["resource_type"]
        dep_types = DEPENDENCY_RULES.get(src_type, [])
        for dep_type in dep_types:
            # Never fabricate arbitrary workload -> IAM role links when no role attachment exists
            if dep_type == "aws_iam_role":
                continue
            # If this source already explicitly references at least one resource of dep_type, do NOT infer extra siblings
            if dep_type in explicit_dep_types_by_source.get(src_addr, set()):
                continue
            candidates = sorted(
                [c["address"] for c in by_type.get(dep_type, []) if c["address"] != src_addr]
            )
            if not candidates:
                continue
            # Pick deterministic single architectural candidate to avoid false all-to-all mesh
            for tgt_addr in [candidates[0]]:
                _add_edge(
                    src_addr,
                    tgt_addr,
                    relationship="inferred_architectural_dependency",
                    is_inferred=True,
                    label="Inferred Architectural Dependency",
                    reason=f"Inferred from AWS architectural pattern ({src_type} typically depends on {dep_type}); no explicit reference present",
                )

    edges = list(edge_map.values())
    articulation_points = find_articulation_points_hopcroft_tarjan(undirected_adj)
    connected_components = _compute_undirected_connected_components(undirected_adj)
    node_ids = [r["address"] for r in res_dicts]
    is_dag = _compute_is_dag(node_ids, directed_adj)

    for r in res_dicts:
        addr = r["address"]
        r_type = r["resource_type"]
        is_art = addr in articulation_points
        is_crit = r_type in CRITICAL_RESOURCE_TYPES
        upstream = sorted(directed_adj.get(addr, set()))
        downstream = sorted(dependents_map.get(addr, set()))

        reasons: list[str] = []
        if is_crit:
            reasons.append(f"Core infrastructure tier ({r_type})")
        if is_art:
            reasons.append("Graph articulation point connecting independent infrastructure branches (not a confirmed production SPOF)")
        if downstream:
            reasons.append(f"{len(downstream)} resource(s) directly depend on this resource")
        if r_type == "aws_iam_role" and not upstream and not downstream:
            reasons.append("Standalone IAM role with no discovered workload or network attachments in this snapshot")

        nodes.append({
            "id": addr,
            "type": r_type,
            "category": CATEGORY_MAP.get(r_type, "other"),
            "action": "no-op",
            "is_critical": is_crit,
            "is_destructive": False,
            "is_spof": is_art,
            "is_topological_chokepoint": is_art,
            "criticality_reason": "; ".join(reasons) if reasons else "Snapshot resource node",
            "upstream": upstream,
            "downstream": downstream,
            "resource_id": r["resource_id"],
            "resource_name": r["resource_name"],
        })

    explicit_count = sum(1 for e in edges if not e.get("is_inferred"))
    inferred_count = sum(1 for e in edges if e.get("is_inferred"))
    subnet_count = sum(1 for r in res_dicts if r["resource_type"] == "aws_subnet")

    return {
        "nodes": nodes,
        "edges": edges,
        "direction_convention": "source -> target means 'source depends on target'.",
        "metrics": {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "density": round(len(edges) / (len(nodes) * (len(nodes) - 1)), 4) if len(nodes) > 1 else 0.0,
            "is_dag": is_dag,
            "explicit_edge_count": explicit_count,
            "inferred_edge_count": inferred_count,
            "connected_components": connected_components,
        },
        "single_points_of_failure": articulation_points,
        "topological_chokepoints": articulation_points,
        "spof_note": (
            f"Topological articulation point(s) derived from captured snapshot hierarchy ({subnet_count} subnet(s) discovered), not a confirmed production SPOF."
            if articulation_points
            else "No topological articulation points detected in captured snapshot graph."
        ),
        "connected_components": connected_components,
        "inferred_relationships_count": inferred_count,
        "explicit_relationships_count": explicit_count,
    }


def _serialize_snapshot_summary(snapshot: InfrastructureSnapshot, resource_count: int) -> SnapshotResponse:
    """Populate SnapshotResponse with truthful source, status, account_id, and region metadata."""
    rdata = snapshot.resource_data if isinstance(snapshot.resource_data, dict) else {}
    raw_source = str(rdata.get("source") or "").strip().lower()
    is_live = raw_source == "aws_live_discovery" or str(snapshot.version or "").startswith("aws-")
    svc_perms = rdata.get("service_permissions") if isinstance(rdata.get("service_permissions"), dict) else {}

    discovery_status: str | None = None
    if is_live:
        desc = snapshot.description or ""
        if "Status: partial" in desc:
            discovery_status = "partial"
        elif "Status: error" in desc:
            discovery_status = "error"
        elif "Status: completed" in desc:
            discovery_status = "completed"
        elif svc_perms:
            statuses = [str(v.get("status", "")) for v in svc_perms.values() if isinstance(v, dict)]
            if any(st in ("access_denied", "error") for st in statuses):
                discovery_status = "partial" if any(st == "accessible" for st in statuses) else "error"
            elif any(st == "accessible" for st in statuses):
                discovery_status = "completed"
        if not discovery_status:
            discovery_status = "completed"
    else:
        discovery_status = "demo"

    item = SnapshotResponse.model_validate(snapshot)
    item.resource_count = resource_count
    item.source_type = "aws_live_discovery" if is_live else "seeded_demo"
    item.discovery_status = discovery_status
    item.account_id = str(rdata["account_id"]) if rdata.get("account_id") else None
    item.region = str(rdata["region"]) if rdata.get("region") else None
    return item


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
        output.append(_serialize_snapshot_summary(s, resource_count))
    return output


@router.post("/snapshots/trigger", response_model=SnapshotResponse, status_code=status.HTTP_201_CREATED, summary="Trigger Cloud Discovery Snapshot")
async def trigger_snapshot(
    name: str = "Live Cloud Discovery Snapshot",
    region: str = "us-east-1",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    """
    Triggers read-only cloud infrastructure discovery via standard IAM / STS credential chain.
    Persists discovered VPC, Subnet, SG, EC2, S3, RDS, ELBv2, and IAM resources + relationships.
    Returns graceful HTTP 503 if AWS credentials/library are unconfigured or unavailable.
    """
    from app.services.aws.client_factory import AWSClientFactory
    from app.services.aws.discovery_service import AWSDiscoveryService
    from app.services.aws.security_auditor import AWSSecurityAuditor

    check = await asyncio.to_thread(
        AWSClientFactory().create_and_validate_session,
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
    outcome = await asyncio.to_thread(
        collector.collect_into_memory,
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

    return _serialize_snapshot_summary(snapshot, len(outcome.resources))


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
    rel_result = await db.execute(
        select(ResourceRelationship)
        .join(InfrastructureResource, ResourceRelationship.source_resource_id == InfrastructureResource.id)
        .where(InfrastructureResource.snapshot_id == snapshot_id)
    )
    relationships = rel_result.scalars().all()
    return build_snapshot_graph(resources, relationships=relationships)
