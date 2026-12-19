"""
ATLAS — Paginated Read-Only AWS Resource Discovery Service (Module 10 & Section 4)
Discovers EC2, VPC, Subnets, Security Groups, S3, RDS, IAM Roles, ELBv2 Load Balancers,
and Availability Zones without storing credentials or leaking sensitive values.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models import (
    HealthStatus,
    InfrastructureResource,
    InfrastructureSnapshot,
    ResourceRelationship,
)
from app.services.aws.client_factory import retry_on_throttle

logger = get_logger(__name__)


def _paginate_list(client: Any, op_name: str, result_key: str, **kwargs) -> list[dict]:
    """Use native Boto3 paginators when available; fall back cleanly for unit test mocks."""
    if hasattr(client, "get_paginator"):
        try:
            paginator = client.get_paginator(op_name)
            items: list[dict] = []
            for page in paginator.paginate(**kwargs):
                items.extend(page.get(result_key, []) or [])
            return items
        except Exception as exc:
            # If mock client doesn't register operation in get_paginator, fall back
            if "OperationNotFoundError" not in type(exc).__name__ and not isinstance(exc, NotImplementedError):
                raise
    fn = getattr(client, op_name)
    resp = retry_on_throttle(lambda: fn(**kwargs))
    return list(resp.get(result_key, []) or [])


def _tags_to_dict(tags: Any) -> dict:
    if isinstance(tags, dict):
        return {str(k): str(v) for k, v in tags.items()}
    if isinstance(tags, list):
        return {str(t.get("Key", "")): str(t.get("Value", "")) for t in tags if isinstance(t, dict) and t.get("Key")}
    return {}


@dataclass
class DiscoveryOutcome:
    snapshot: InfrastructureSnapshot | None
    resources: list[dict[str, Any]] = field(default_factory=list)
    service_permissions: dict[str, dict[str, Any]] = field(default_factory=dict)
    availability_zones: list[str] = field(default_factory=list)
    status: str = "completed"  # "completed" | "partial" | "error"
    error_message: str | None = None


class AWSDiscoveryService:
    """Paginated read-only AWS collector normalizing resources into ATLAS snapshots."""

    def __init__(self, client_factory: Any = None):
        self.client_factory = client_factory

    def collect_into_memory(
        self,
        *,
        aws_session: Any,
        account_id: str,
        region: str,
    ) -> DiscoveryOutcome:
        discovered: list[dict[str, Any]] = []
        service_status: dict[str, dict[str, Any]] = {}
        azs: list[str] = []

        # ── 1. EC2 / VPC / Subnets / Security Groups / AZs ────────────────────
        try:
            ec2 = aws_session.client("ec2", region_name=region)
            try:
                az_resp = retry_on_throttle(
                    lambda: ec2.describe_availability_zones(Filters=[{"Name": "region-name", "Values": [region]}])
                )
                azs = [z.get("ZoneName", "") for z in (az_resp.get("AvailabilityZones") or []) if z.get("ZoneName")]
            except Exception:
                azs = []

            # VPCs
            vpcs = _paginate_list(ec2, "describe_vpcs", "Vpcs")
            for v in vpcs:
                vid = v.get("VpcId", "")
                tags = _tags_to_dict(v.get("Tags"))
                discovered.append({
                    "resource_type": "aws_vpc",
                    "resource_id": vid,
                    "resource_name": tags.get("Name") or vid,
                    "region": region,
                    "availability_zone": None,
                    "health_status": HealthStatus.HEALTHY,
                    "tags": tags,
                    "configuration": {
                        "id": vid,
                        "cidr_block": v.get("CidrBlock"),
                        "is_default": v.get("IsDefault", False),
                        "state": v.get("State"),
                    },
                })
            service_status["ec2:vpcs"] = {"status": "accessible", "count": len(vpcs)}

            # Subnets
            subnets = _paginate_list(ec2, "describe_subnets", "Subnets")
            for s in subnets:
                sid = s.get("SubnetId", "")
                tags = _tags_to_dict(s.get("Tags"))
                discovered.append({
                    "resource_type": "aws_subnet",
                    "resource_id": sid,
                    "resource_name": tags.get("Name") or sid,
                    "region": region,
                    "availability_zone": s.get("AvailabilityZone"),
                    "health_status": HealthStatus.HEALTHY,
                    "tags": tags,
                    "configuration": {
                        "id": sid,
                        "vpc_id": s.get("VpcId"),
                        "cidr_block": s.get("CidrBlock"),
                        "map_public_ip_on_launch": s.get("MapPublicIpOnLaunch", False),
                    },
                })
            service_status["ec2:subnets"] = {"status": "accessible", "count": len(subnets)}

            # Security Groups
            sgs = _paginate_list(ec2, "describe_security_groups", "SecurityGroups")
            for sg in sgs:
                gid = sg.get("GroupId", "")
                ingress_norm = []
                for perm in sg.get("IpPermissions") or []:
                    cidrs = [r.get("CidrIp") for r in (perm.get("IpRanges") or []) if r.get("CidrIp")]
                    cidrs += [r.get("CidrIpv6") for r in (perm.get("Ipv6Ranges") or []) if r.get("CidrIpv6")]
                    ingress_norm.append({
                        "protocol": perm.get("IpProtocol", "-1"),
                        "from_port": perm.get("FromPort"),
                        "to_port": perm.get("ToPort"),
                        "cidr_blocks": cidrs,
                    })
                discovered.append({
                    "resource_type": "aws_security_group",
                    "resource_id": gid,
                    "resource_name": sg.get("GroupName") or gid,
                    "region": region,
                    "availability_zone": None,
                    "health_status": HealthStatus.HEALTHY,
                    "tags": _tags_to_dict(sg.get("Tags")),
                    "configuration": {
                        "id": gid,
                        "vpc_id": sg.get("VpcId"),
                        "description": sg.get("Description", ""),
                        "ingress": ingress_norm,
                    },
                })
            service_status["ec2:security_groups"] = {"status": "accessible", "count": len(sgs)}

            # EC2 Instances
            reservations = _paginate_list(ec2, "describe_instances", "Reservations")
            inst_count = 0
            for res in reservations:
                for inst in res.get("Instances") or []:
                    iid = inst.get("InstanceId", "")
                    if not iid:
                        continue
                    inst_count += 1
                    tags = _tags_to_dict(inst.get("Tags"))
                    state = (inst.get("State") or {}).get("Name", "unknown")
                    sg_ids = [g.get("GroupId") for g in (inst.get("SecurityGroups") or []) if g.get("GroupId")]
                    discovered.append({
                        "resource_type": "aws_instance",
                        "resource_id": iid,
                        "resource_name": tags.get("Name") or iid,
                        "region": region,
                        "availability_zone": (inst.get("Placement") or {}).get("AvailabilityZone"),
                        "health_status": HealthStatus.HEALTHY if state == "running" else HealthStatus.DEGRADED,
                        "tags": tags,
                        "configuration": {
                            "id": iid,
                            "instance_type": inst.get("InstanceType"),
                            "state": state,
                            "subnet_id": inst.get("SubnetId"),
                            "vpc_id": inst.get("VpcId"),
                            "security_group_ids": sg_ids,
                        },
                    })
            service_status["ec2:instances"] = {"status": "accessible", "count": inst_count}
        except Exception as exc:
            service_status["ec2"] = {"status": "access_denied" if "AccessDenied" in str(exc) or "Unauthorized" in str(exc) else "error", "error": str(exc)}

        # ── 2. S3 Buckets ─────────────────────────────────────────────────────
        try:
            s3 = aws_session.client("s3", region_name=region)
            buckets_resp = retry_on_throttle(lambda: s3.list_buckets())
            buckets = buckets_resp.get("Buckets") or []
            for b in buckets:
                bname = b.get("Name", "")
                if not bname:
                    continue
                encrypted = False
                block_public = False
                try:
                    s3.get_bucket_encryption(Bucket=bname)
                    encrypted = True
                except Exception:
                    encrypted = False
                try:
                    pab = s3.get_public_access_block(Bucket=bname).get("PublicAccessBlockConfiguration", {})
                    block_public = bool(
                        pab.get("BlockPublicAcls")
                        and pab.get("BlockPublicPolicy")
                        and pab.get("IgnorePublicAcls")
                        and pab.get("RestrictPublicBuckets")
                    )
                except Exception:
                    block_public = False
                discovered.append({
                    "resource_type": "aws_s3_bucket",
                    "resource_id": bname,
                    "resource_name": bname,
                    "region": region,
                    "availability_zone": None,
                    "health_status": HealthStatus.HEALTHY,
                    "tags": {},
                    "configuration": {
                        "id": bname,
                        "bucket": bname,
                        "encryption_enabled": encrypted,
                        "public_access_blocked": block_public,
                    },
                })
            service_status["s3"] = {"status": "accessible", "count": len(buckets)}
        except Exception as exc:
            service_status["s3"] = {"status": "access_denied" if "AccessDenied" in str(exc) else "error", "error": str(exc)}

        # ── 3. RDS Databases ──────────────────────────────────────────────────
        try:
            rds = aws_session.client("rds", region_name=region)
            dbs = _paginate_list(rds, "describe_db_instances", "DBInstances")
            for db_inst in dbs:
                did = db_inst.get("DBInstanceIdentifier", "")
                status_str = str(db_inst.get("DBInstanceStatus", "available")).lower()
                sg_ids = [g.get("VpcSecurityGroupId") for g in (db_inst.get("VpcSecurityGroups") or []) if g.get("VpcSecurityGroupId")]
                subnets = [
                    sn.get("SubnetIdentifier")
                    for sn in ((db_inst.get("DBSubnetGroup") or {}).get("Subnets") or [])
                    if sn.get("SubnetIdentifier")
                ]
                discovered.append({
                    "resource_type": "aws_rds_instance",
                    "resource_id": did,
                    "resource_name": did,
                    "region": region,
                    "availability_zone": db_inst.get("AvailabilityZone"),
                    "health_status": HealthStatus.HEALTHY if status_str == "available" else HealthStatus.DEGRADED,
                    "tags": _tags_to_dict(db_inst.get("TagList")),
                    "configuration": {
                        "id": did,
                        "instance_class": db_inst.get("DBInstanceClass"),
                        "engine": db_inst.get("Engine"),
                        "multi_az": bool(db_inst.get("MultiAZ", False)),
                        "storage_encrypted": bool(db_inst.get("StorageEncrypted", False)),
                        "publicly_accessible": bool(db_inst.get("PubliclyAccessible", False)),
                        "subnet_id": subnets[0] if subnets else None,
                        "security_group_ids": sg_ids,
                    },
                })
            service_status["rds"] = {"status": "accessible", "count": len(dbs)}
        except Exception as exc:
            service_status["rds"] = {"status": "access_denied" if "AccessDenied" in str(exc) else "error", "error": str(exc)}

        # ── 4. Elastic Load Balancers (ELBv2 / ALB / NLB) ─────────────────────
        try:
            elbv2 = aws_session.client("elbv2", region_name=region)
            lbs = _paginate_list(elbv2, "describe_load_balancers", "LoadBalancers")
            for lb in lbs:
                lb_arn = lb.get("LoadBalancerArn", "")
                lb_name = lb.get("LoadBalancerName", lb_arn)
                state_code = (lb.get("State") or {}).get("Code", "active")
                discovered.append({
                    "resource_type": "aws_lb",
                    "resource_id": lb_arn,
                    "resource_name": lb_name,
                    "region": region,
                    "availability_zone": None,
                    "health_status": HealthStatus.HEALTHY if state_code == "active" else HealthStatus.DEGRADED,
                    "tags": {},
                    "configuration": {
                        "id": lb_arn,
                        "dns_name": lb.get("DNSName"),
                        "scheme": lb.get("Scheme"),
                        "type": lb.get("Type"),
                        "vpc_id": lb.get("VpcId"),
                        "security_group_ids": lb.get("SecurityGroups") or [],
                        "subnet_ids": [a.get("SubnetId") for a in (lb.get("AvailabilityZones") or []) if a.get("SubnetId")],
                    },
                })
            service_status["elbv2"] = {"status": "accessible", "count": len(lbs)}
        except Exception as exc:
            service_status["elbv2"] = {"status": "access_denied" if "AccessDenied" in str(exc) else "error", "error": str(exc)}

        # ── 5. IAM Roles ──────────────────────────────────────────────────────
        try:
            iam = aws_session.client("iam", region_name=region)
            roles = _paginate_list(iam, "list_roles", "Roles")
            for role in roles:
                rname = role.get("RoleName", "")
                attached = []
                try:
                    pol_resp = retry_on_throttle(lambda r=rname: iam.list_attached_role_policies(RoleName=r))
                    attached = [p.get("PolicyArn") for p in (pol_resp.get("AttachedPolicies") or []) if p.get("PolicyArn")]
                except Exception:
                    attached = []
                discovered.append({
                    "resource_type": "aws_iam_role",
                    "resource_id": role.get("RoleId") or rname,
                    "resource_name": rname,
                    "region": "global",
                    "availability_zone": None,
                    "health_status": HealthStatus.HEALTHY,
                    "tags": _tags_to_dict(role.get("Tags")),
                    "configuration": {
                        "id": role.get("RoleId") or rname,
                        "role_name": rname,
                        "arn": role.get("Arn"),
                        "attached_policy_arns": attached,
                    },
                })
            service_status["iam"] = {"status": "accessible", "count": len(roles)}
        except Exception as exc:
            service_status["iam"] = {"status": "access_denied" if "AccessDenied" in str(exc) else "error", "error": str(exc)}

        has_failures = any(v.get("status") != "accessible" for v in service_status.values())
        any_accessible = any(v.get("status") == "accessible" for v in service_status.values())
        overall_status = "completed" if not has_failures else ("partial" if any_accessible else "error")

        return DiscoveryOutcome(
            snapshot=None,
            resources=discovered,
            service_permissions=service_status,
            availability_zones=azs,
            status=overall_status,
        )

    async def persist_discovery(
        self,
        *,
        db: AsyncSession,
        outcome: DiscoveryOutcome,
        tenant_id: str,
        user_id: uuid.UUID | None,
        snapshot_name: str,
        account_id: str,
        region: str,
    ) -> InfrastructureSnapshot:
        """Persist discovered resources & explicit relationships into an InfrastructureSnapshot."""
        now = datetime.now(UTC)
        summary_payload = {
            "source": "aws_live_discovery",
            "account_id": account_id,
            "region": region,
            "availability_zones": outcome.availability_zones,
            "service_permissions": outcome.service_permissions,
            "resource_count": len(outcome.resources),
            "collected_at": now.isoformat(),
        }
        checksum = hashlib.sha256(
            json.dumps({"summary": summary_payload, "ids": sorted(r["resource_id"] for r in outcome.resources)}, sort_keys=True).encode()
        ).hexdigest()

        snapshot = InfrastructureSnapshot(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            created_by_id=user_id,
            name=snapshot_name,
            version=f"aws-{now.strftime('%Y%m%d%H%M')}",
            description=f"Live read-only AWS discovery (Account {account_id}, {region}) · Status: {outcome.status}",
            resource_data=summary_payload,
            checksum=checksum,
            captured_at=now,
        )
        db.add(snapshot)
        await db.flush()

        by_aws_id: dict[str, InfrastructureResource] = {}
        created_rows: list[InfrastructureResource] = []
        seen_res_ids: set[str] = set()
        for item in outcome.resources:
            rid = item["resource_id"]
            if not rid or rid in seen_res_ids:
                continue
            seen_res_ids.add(rid)
            row = InfrastructureResource(
                id=uuid.uuid4(),
                snapshot_id=snapshot.id,
                resource_type=item["resource_type"],
                resource_id=rid,
                resource_name=item["resource_name"],
                provider="aws",
                region=item.get("region"),
                availability_zone=item.get("availability_zone"),
                configuration=item.get("configuration", {}),
                tags=item.get("tags", {}),
                health_status=item.get("health_status", HealthStatus.HEALTHY),
            )
            db.add(row)
            by_aws_id[rid] = row
            created_rows.append(row)

        await db.flush()

        # Persist explicit AWS relationships (subnet_id, vpc_id, security_group_ids)
        for row in created_rows:
            cfg = row.configuration or {}
            rel_pairs: list[tuple[str, str]] = []
            for key in ("vpc_id", "subnet_id"):
                val = cfg.get(key)
                if val and val in by_aws_id and by_aws_id[val].id != row.id:
                    rel_pairs.append((val, f"explicit_{key}"))
            for list_key, rel_label in (("subnet_ids", "explicit_subnet"), ("security_group_ids", "explicit_security_group")):
                for target_aws_id in cfg.get(list_key) or []:
                    if target_aws_id in by_aws_id and by_aws_id[target_aws_id].id != row.id:
                        rel_pairs.append((target_aws_id, rel_label))

            for tgt_id_str, rel_type in rel_pairs:
                db.add(ResourceRelationship(
                    source_resource_id=row.id,
                    target_resource_id=by_aws_id[tgt_id_str].id,
                    relationship_type=rel_type,
                    weight=1.5,
                ))

        await db.flush()
        outcome.snapshot = snapshot
        return snapshot
