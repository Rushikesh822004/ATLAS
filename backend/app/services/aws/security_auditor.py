"""
ATLAS — Live AWS Configuration Security Posture Auditor (Module 09 / Section 8)
Evaluates discovered AWS resources cleanly separated as `detection_source = "aws_live_config"`
and prevents duplicate open findings for the same resource and rule.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SecurityFinding, Severity

SENSITIVE_ADMIN_PORTS = {22, 3389, 5432, 3306, 27017, 6379}


class AWSSecurityAuditor:
    """Deterministic security posture evaluator for discovered AWS account resources."""

    def evaluate_resources(
        self,
        *,
        resources: list[dict[str, Any]],
        account_id: str,
        region: str,
        tenant_id: str,
        snapshot_id: str,
    ) -> list[dict[str, Any]]:
        findings: list[dict[str, Any]] = []
        now_iso = datetime.now(UTC).isoformat()

        for r in resources:
            rtype = r.get("resource_type", "")
            rid = r.get("resource_id", "")
            rname = r.get("resource_name") or rid
            cfg = r.get("configuration") or {}

            base_ev = {
                "detection_source": "aws_live_config",
                "account_id": account_id,
                "region": region,
                "tenant_id": tenant_id,
                "snapshot_id": snapshot_id,
                "detected_at": now_iso,
            }

            if rtype == "aws_security_group":
                for rule in cfg.get("ingress") or []:
                    cidrs = rule.get("cidr_blocks") or []
                    if any(c in ("0.0.0.0/0", "::/0") for c in cidrs):
                        from_p = rule.get("from_port")
                        to_p = rule.get("to_port")
                        proto = str(rule.get("protocol", "-1"))
                        is_critical_port = (
                            proto == "-1"
                            or from_p in SENSITIVE_ADMIN_PORTS
                            or to_p in SENSITIVE_ADMIN_PORTS
                            or (
                                isinstance(from_p, int)
                                and not isinstance(from_p, bool)
                                and isinstance(to_p, int)
                                and not isinstance(to_p, bool)
                                and any(from_p <= p <= to_p for p in SENSITIVE_ADMIN_PORTS)
                            )
                        )
                        findings.append({
                            "check_id": "AWS-SEC-001",
                            "title": f"Live Security Group '{rname}' exposes ingress to the public internet",
                            "description": f"Security group {rid} permits {proto} traffic from {', '.join(cidrs)} (ports {from_p}-{to_p}).",
                            "severity": "critical" if is_critical_port else "high",
                            "affected_resources": [rid],
                            "evidence": {
                                **base_ev,
                                "rule": rule,
                                "confidence": 0.98,
                                "potential_impact": "Allows arbitrary external attackers on the internet to probe or access exposed ports.",
                                "why_it_matters": "0.0.0.0/0 exposes live cloud endpoints directly to internet-wide automated exploitation.",
                            },
                            "remediation": f"Restrict ingress CIDR blocks on {rid} to trusted corporate/VPC CIDR ranges.",
                        })

            elif rtype == "aws_s3_bucket":
                if not cfg.get("public_access_blocked", False):
                    findings.append({
                        "check_id": "AWS-SEC-004",
                        "title": f"Live S3 bucket '{rname}' lacks full Public Access Block",
                        "description": f"S3 bucket {rid} does not have all four Public Access Block protections enabled.",
                        "severity": "high",
                        "affected_resources": [rid],
                        "evidence": {
                            **base_ev,
                            "public_access_blocked": cfg.get("public_access_blocked", False),
                            "confidence": 0.95,
                            "potential_impact": "Bucket objects could become publicly readable if an ACL or bucket policy permits it.",
                            "why_it_matters": "Missing S3 Public Access Block is a leading cause of cloud data leaks.",
                        },
                        "remediation": f"Enable BlockPublicAcls, IgnorePublicAcls, BlockPublicPolicy, and RestrictPublicBuckets on {rid}.",
                    })
                if not cfg.get("encryption_enabled", False):
                    findings.append({
                        "check_id": "AWS-SEC-003",
                        "title": f"Live S3 bucket '{rname}' lacks explicit server-side encryption config",
                        "description": f"GetBucketEncryption did not return an active SSE configuration for {rid}.",
                        "severity": "medium",
                        "affected_resources": [rid],
                        "evidence": {
                            **base_ev,
                            "encryption_enabled": False,
                            "confidence": 0.9,
                            "potential_impact": "Unencrypted objects fail compliance standards and weaken defense-in-depth.",
                            "why_it_matters": "Explicit KMS or AES256 bucket encryption guarantees data at rest protection.",
                        },
                        "remediation": f"Configure default KMS or SSE-S3 encryption on bucket {rid}.",
                    })

            elif rtype == "aws_rds_instance":
                if cfg.get("publicly_accessible"):
                    findings.append({
                        "check_id": "AWS-SEC-005",
                        "title": f"Live RDS instance '{rname}' is publicly accessible",
                        "description": f"RDS instance {rid} has PubliclyAccessible=True.",
                        "severity": "critical",
                        "affected_resources": [rid],
                        "evidence": {
                            **base_ev,
                            "publicly_accessible": True,
                            "confidence": 0.99,
                            "potential_impact": "Database endpoint resolves to a public IP reachable outside the private VPC.",
                            "why_it_matters": "Production databases should stay in private subnets reachable only by application tiers.",
                        },
                        "remediation": f"Modify RDS instance {rid} to set PubliclyAccessible=False and place it in private subnets.",
                    })
                if not cfg.get("storage_encrypted"):
                    findings.append({
                        "check_id": "AWS-SEC-003",
                        "title": f"Live RDS instance '{rname}' storage is unencrypted",
                        "description": f"RDS database {rid} reports StorageEncrypted=False.",
                        "severity": "high",
                        "affected_resources": [rid],
                        "evidence": {
                            **base_ev,
                            "storage_encrypted": False,
                            "confidence": 0.99,
                            "potential_impact": "Underlying snapshots and database volumes are not KMS-encrypted.",
                            "why_it_matters": "Enabling storage encryption protects backups and snapshots against storage media exposure.",
                        },
                        "remediation": f"Snapshot {rid}, encrypt the copy with KMS, and restore into an encrypted RDS instance.",
                    })

            elif rtype == "aws_iam_role":
                attached = cfg.get("attached_policy_arns") or []
                if any(str(a).endswith(":policy/AdministratorAccess") for a in attached):
                    findings.append({
                        "check_id": "AWS-SEC-002",
                        "title": f"Live IAM Role '{rname}' has AdministratorAccess attached",
                        "description": f"IAM Role {rname} carries AWS managed AdministratorAccess policy (*:*).",
                        "severity": "high",
                        "affected_resources": [rid],
                        "evidence": {
                            **base_ev,
                            "attached_policy_arns": attached,
                            "confidence": 0.95,
                            "potential_impact": "Compromising any workload using this role grants unrestricted AWS account control.",
                            "why_it_matters": "Least-privilege IAM policies limit blast radius if role credentials are leaked.",
                        },
                        "remediation": f"Replace AdministratorAccess on {rname} with scoped service-specific permissions.",
                    })

        return findings

    async def persist_deduplicated_findings(
        self,
        *,
        db: AsyncSession,
        findings: list[dict[str, Any]],
        tenant_id: str,
    ) -> int:
        """Persist new live AWS findings while skipping already-open duplicate (check_id, resource) entries."""
        existing_res = await db.execute(
            select(SecurityFinding).where(
                SecurityFinding.tenant_id == tenant_id,
                SecurityFinding.is_resolved.is_(False),
            )
        )
        existing_keys: set[tuple[str, str]] = set()
        for ef in existing_res.scalars().all():
            ev = ef.evidence if isinstance(ef.evidence, dict) else {}
            if ev.get("detection_source") != "aws_live_config":
                continue
            for res_id in (ef.affected_resources or []):
                existing_keys.add((ef.check_id, str(res_id)))

        added = 0
        for f in findings:
            res_list = [str(x) for x in (f.get("affected_resources") or [])]
            key = (f["check_id"], res_list[0] if res_list else "")
            if key in existing_keys:
                continue
            existing_keys.add(key)
            db.add(SecurityFinding(
                tenant_id=tenant_id,
                change_request_id=None,
                check_id=f["check_id"],
                title=f["title"],
                description=f["description"],
                severity=Severity(f["severity"]),
                affected_resources=res_list,
                evidence=f["evidence"],
                remediation=f["remediation"],
                is_resolved=False,
            ))
            added += 1

        if added:
            await db.flush()
        return added

