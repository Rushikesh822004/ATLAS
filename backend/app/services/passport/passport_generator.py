"""
ATLAS — Cloud Consequence Passport (CCP) Generator & Verifier (Module 11)
Generates versioned, machine-readable assessment Passports with canonical SHA-256
and HMAC-SHA256 cryptographic tamper-detection, plus readable PDF export.

Note: Database rows are cryptographically sealed with HMAC-SHA256 for tamper
detection (any modification invalidates the digest/signature); normal relational DB
records are not claimed to be physically immutable hardware storage.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def secure_key_file(file_path: Path) -> None:
    """Ensure key file permissions are restricted to current user (NTFS/POSIX)."""
    file_path = file_path.resolve()
    try:
        if os.name == "nt":
            import subprocess
            username = os.environ.get("USERNAME", "")
            if username:
                subprocess.run(
                    ["icacls", str(file_path), "/inheritance:r", "/grant:r", f"{username}:(R,W)"],
                    capture_output=True, check=False
                )
        else:
            os.chmod(file_path, 0o600)
    except Exception as e:
        logger.warning(f"Could not enforce strict ACL on key file {file_path}: {e}")


def _get_loaded_relation(obj: Any, rel_name: str) -> list:
    """Safely retrieves a model relationship only if loaded, preventing async MissingGreenlet errors."""
    if obj is None:
        return []
    try:
        from sqlalchemy import inspect as sa_inspect
        insp = sa_inspect(obj)
        if hasattr(insp, "unloaded") and rel_name in insp.unloaded:
            return []
    except Exception:
        pass
    val = getattr(obj, rel_name, [])
    return val if val is not None else []


def _pdf_escape(text: str) -> str:
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else "?" for ch in str(text))
    return cleaned.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_passport_pdf(passport: Any) -> bytes:
    """
    Generate a clean, standards-compliant PDF 1.4 summary of a Cloud Consequence Passport
    without relying on external native libraries.
    """
    content = getattr(passport, "content", None) or {}
    change = content.get("change", {})
    diff = content.get("infrastructure_diff", {})
    dep = content.get("dependency_and_blast_radius", {})
    cost = content.get("cost_intelligence", {})
    findings = content.get("risk_findings", []) or []
    sec_findings = content.get("security_findings", []) or []
    resilience_debt = content.get("resilience_debt", []) or []
    infra_resources = content.get("infrastructure_resources", []) or []
    gov = content.get("governance_status", {}) or {}
    approvals = content.get("approval_history", []) or []
    recovery = content.get("recovery_verification", []) or []

    p_num = getattr(passport, "passport_number", "CCP-UNKNOWN")
    p_status = getattr(passport, "status", "issued")
    p_status_str = p_status.value if hasattr(p_status, "value") else str(p_status)
    p_hash = getattr(passport, "content_hash", "")
    p_sig = getattr(passport, "signature", "")

    lines = [
        "ATLAS - CLOUD CONSEQUENCE PASSPORT (CCP)",
        "Know the consequences before you change the cloud.",
        "================================================================",
        f"Passport Number : {p_num}",
        f"Passport State  : {p_status_str.upper()} (ISSUED != DEPLOYED)",
        f"Governance Gate : {gov.get('decision', 'BLOCKED')} ({gov.get('approvals_received', len(approvals))}/{gov.get('approvals_required', 1)} approvals)",
        f"Generated At    : {content.get('generated_at', '')}",
        f"Change ID       : {change.get('change_id', '')}",
        f"Change Title    : {change.get('title', 'N/A')[:55]}",
        f"Plan Checksum   : {change.get('plan_checksum', 'N/A')[:48]}",
        "----------------------------------------------------------------",
        "INFRASTRUCTURE & CONSEQUENCE SUMMARY",
        f"Total Resources : {diff.get('total_resources', len(infra_resources))}  |  Changes: {diff.get('total_changes', 0)}  |  Destructive: {diff.get('destructive_changes', 0)}",
        f"Risk Score      : {dep.get('risk_score', 0)} / 100  ({str(dep.get('risk_level', 'info')).upper()})",
        f"Risk Findings   : {dep.get('findings_count', len(findings))}  |  Security: {len(sec_findings)}  |  Debt: {len(resilience_debt)}",
        f"Cost Delta      : ${float(cost.get('estimated_monthly_delta_usd', 0.0)):+.2f}/mo ({cost.get('pricing_source', 'Reference Estimate')[:32]})",
        f"Recovery Proofs : {len(recovery)} linked experiment(s)",
        "----------------------------------------------------------------",
        "TOP RISK & SECURITY FINDINGS",
    ]

    for idx, f in enumerate(findings[:8], start=1):
        lines.append(f"  {idx}. [{str(f.get('severity', '')).upper()}] {f.get('title', '')[:78]}")
    if not findings:
        lines.append("  None recorded.")

    for idx, sf in enumerate(sec_findings[:5], start=1):
        lines.append(f"  S{idx}. [{str(sf.get('severity', '')).upper()}] {sf.get('check_id', '')}: {sf.get('title', '')[:68]}")

    lines.extend([
        "----------------------------------------------------------------",
        "CRYPTOGRAPHIC TAMPER-DETECTION SEAL (HMAC-SHA256)",
        f"Content SHA-256 : {p_hash[:64]}",
        f"HMAC Signature  : {p_sig[:64]}",
        "Note: Any alteration to Passport JSON invalidates this HMAC seal.",
    ])

    # Build simple PDF page streams (Helvetica + Courier style via F1)
    y = 760
    stream_cmds = ["BT", "/F1 11 Tf"]
    for i, line in enumerate(lines):
        if y < 50:
            break
        size = 14 if i == 0 else (9 if i in (1, 2, 10, 17, 29) else 10)
        stream_cmds.append(f"/F1 {size} Tf")
        stream_cmds.append(f"1 0 0 1 45 {y} Tm ({_pdf_escape(line)}) Tj")
        y -= 16 if i > 0 else 18
    stream_cmds.append("ET")
    stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")

    objs: list[bytes] = []
    objs.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objs.append(b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n")
    objs.append(b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n")
    objs.append(f"4 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream\nendobj\n")
    objs.append(b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n")

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


class PassportGenerator:
    """
    Builds, signs, and cryptographically verifies Cloud Consequence Passports.
    """

    def __init__(self, signing_key: str | None = None):
        settings = get_settings()
        if signing_key:
            key_str = signing_key
        else:
            key_str = settings.passport_key

        self.signing_key = key_str.encode("utf-8")
        self.key_version = settings.ATLAS_PASSPORT_KEY_VERSION
        try:
            self.key_ring: dict[str, str] = json.loads(settings.ATLAS_PASSPORT_KEY_RING) if settings.ATLAS_PASSPORT_KEY_RING else {}
        except Exception:
            self.key_ring = {}

    def build_passport_payload(
        self,
        change: Any,
        assessment: Any | None = None,
        approvals: list[Any] | None = None,
        cost_impact: dict[str, Any] | None = None,
        recovery_proofs: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Constructs the comprehensive machine-readable evidence passport payload."""
        parsed = getattr(change, "parsed_changes", None) or {}
        summary = parsed.get("summary", {})

        change_status = getattr(change, "status", None)
        status_val = change_status.value if hasattr(change_status, "value") else str(change_status or "pending")
        created_at_val = getattr(change, "created_at", None)

        change_meta = {
            "change_id": str(getattr(change, "id", "")),
            "title": getattr(change, "title", ""),
            "description": getattr(change, "description", None),
            "status": status_val,
            "terraform_version": parsed.get("terraform_version", "unknown"),
            "plan_format_version": parsed.get("format_version", "unknown"),
            "plan_checksum": parsed.get("checksum", ""),
            "created_at": created_at_val.isoformat() if hasattr(created_at_val, "isoformat") else str(created_at_val or ""),
        }

        diff_summary = {
            "total_resources": summary.get("total_resources", 0),
            "total_changes": summary.get("total_changes", 0),
            "destructive_changes": summary.get("destructive_changes", 0),
            "by_action": summary.get("by_action", {}),
            "by_category": summary.get("by_category", {}),
        }

        assessment_data: dict[str, Any] = {
            "risk_score": 0.0,
            "risk_level": "info",
            "findings_count": 0,
            "blast_radius": {},
            "graph_metrics": {},
        }
        findings_list: list[dict[str, Any]] = []

        if assessment:
            risk_level_val = getattr(assessment, "risk_level", "info")
            assessment_data["risk_score"] = getattr(assessment, "risk_score", 0.0)
            assessment_data["risk_level"] = risk_level_val.value if hasattr(risk_level_val, "value") else str(risk_level_val)
            assessment_data["blast_radius"] = getattr(assessment, "blast_radius", {}) or {}

            dep_graph = getattr(assessment, "dependency_graph", None)
            if dep_graph and isinstance(dep_graph, dict):
                assessment_data["graph_metrics"] = dep_graph.get("metrics", {})

            for f in _get_loaded_relation(assessment, "risk_findings"):
                sev_val = getattr(f, "severity", "medium")
                findings_list.append({
                    "id": str(getattr(f, "id", "")),
                    "category": getattr(f, "category", ""),
                    "severity": sev_val.value if hasattr(sev_val, "value") else str(sev_val),
                    "title": getattr(f, "title", ""),
                    "description": getattr(f, "description", ""),
                    "confidence": getattr(f, "confidence", 0.5),
                    "affected_resources": getattr(f, "affected_resources", []),
                    "recommended_action": getattr(f, "recommended_action", ""),
                })
            assessment_data["findings_count"] = len(findings_list)

        security_findings: list[dict[str, Any]] = []
        for sf in _get_loaded_relation(change, "security_findings"):
            sev_val = getattr(sf, "severity", "medium")
            security_findings.append({
                "check_id": getattr(sf, "check_id", ""),
                "title": getattr(sf, "title", ""),
                "severity": sev_val.value if hasattr(sev_val, "value") else str(sev_val),
                "remediation": getattr(sf, "remediation", ""),
                "is_resolved": getattr(sf, "is_resolved", False),
            })

        resilience_debt: list[dict[str, Any]] = []
        for rd in _get_loaded_relation(change, "resilience_debt"):
            sev_val = getattr(rd, "severity", "medium")
            stat_val = getattr(rd, "status", "open")
            resilience_debt.append({
                "title": getattr(rd, "title", ""),
                "severity": sev_val.value if hasattr(sev_val, "value") else str(sev_val),
                "status": stat_val.value if hasattr(stat_val, "value") else str(stat_val),
                "suggested_remediation": getattr(rd, "suggested_remediation", ""),
            })

        approval_history: list[dict[str, Any]] = []
        if approvals:
            for app_rec in approvals:
                dec_val = getattr(app_rec, "decision", "approved")
                rev_id = getattr(app_rec, "reviewer_id", None)
                dec_at = getattr(app_rec, "decided_at", None)
                approval_history.append({
                    "decision": dec_val.value if hasattr(dec_val, "value") else str(dec_val),
                    "reviewer_id": str(rev_id) if rev_id else None,
                    "comments": getattr(app_rec, "comments", None),
                    "decided_at": dec_at.isoformat() if hasattr(dec_at, "isoformat") else str(dec_at or ""),
                })

        parsed_resources = [
            {
                "address": r.get("address", ""),
                "resource_type": r.get("resource_type", ""),
                "action": r.get("action", "no-op"),
                "category": r.get("category", "other"),
                "is_destructive": bool(r.get("is_destructive", False)),
            }
            for r in (parsed.get("resources") or [])
            if isinstance(r, dict)
        ]

        from app.core.policy import get_active_policy
        policy = get_active_policy()
        req_approvals = policy.required_approvals(
            float(assessment_data.get("risk_score", 0.0) or 0.0),
            str(assessment_data.get("risk_level", "info")),
        )
        open_debt = sum(1 for rd in resilience_debt if str(rd.get("status", "")).lower() in ("open", "in_progress"))
        critical_sec_unresolved = sum(
            1 for sf in security_findings
            if not sf.get("is_resolved") and str(sf.get("severity", "")).lower() in ("critical", "high")
        )
        distinct_approved = {
            a.get("reviewer_id") or f"idx-{idx}"
            for idx, a in enumerate(approval_history)
            if a.get("decision") == "approved"
        }
        approved_cnt = len(distinct_approved)
        rejected_cnt = sum(1 for a in approval_history if a.get("decision") == "rejected")
        is_gov_eligible = approved_cnt >= req_approvals and rejected_cnt == 0 and critical_sec_unresolved == 0

        passport_content = {
            "passport_version": "1.1",
            "system": "ATLAS Cloud Consequence Intelligence",
            "generated_at": datetime.now(UTC).isoformat(),
            "change": change_meta,
            "infrastructure_diff": diff_summary,
            "infrastructure_resources": parsed_resources,
            "dependency_and_blast_radius": assessment_data,
            "risk_findings": findings_list,
            "security_findings": security_findings,
            "resilience_debt": resilience_debt,
            "resilience_assessment": {
                "open_debt_items": open_debt,
                "total_debt_items": len(resilience_debt),
                "unresolved_high_critical_security": critical_sec_unresolved,
            },
            "cost_intelligence": cost_impact or {
                "estimated_monthly_delta_usd": 0.0,
                "pricing_mode": "STATIC CATALOG ESTIMATE",
                "is_estimate": True,
                "status": "neutral",
            },
            "recovery_verification": recovery_proofs or [],
            "governance_status": {
                "decision": "ELIGIBLE" if is_gov_eligible else "BLOCKED",
                "approvals_required": req_approvals,
                "approvals_received": approved_cnt,
                "passport_vs_deployment_note": "Passport ISSUED certifies evidence snapshot; deployment still requires Governance ELIGIBLE status.",
            },
            "evidence_references": {
                "change_request_id": str(getattr(change, "id", "")),
                "assessment_id": str(getattr(assessment, "id", "")) if assessment else None,
                "plan_checksum": change_meta.get("plan_checksum", ""),
                "recovery_experiment_ids": [rp.get("experiment_id") for rp in (recovery_proofs or []) if rp.get("experiment_id")],
            },
            "approval_history": approval_history,
            "provenance": {
                "algorithm": "HMAC-SHA256",
                "issuer": "ATLAS Consequence Engine v1.0",
                "key_version": self.key_version,
                "storage_note": "Tamper-evident via canonical SHA-256 + server HMAC-SHA256 (not absolute hardware immutability).",
            },
        }

        return passport_content

    def compute_hash(self, content: dict[str, Any]) -> str:
        canonical_json = json.dumps(content, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_json).hexdigest()

    def generate_signature(self, content_hash: str, key: bytes | None = None) -> str:
        k = key or self.signing_key
        mac = hmac.new(k, content_hash.encode("utf-8"), hashlib.sha256)
        return mac.hexdigest()

    def verify_integrity(
        self,
        content: dict[str, Any],
        content_hash: str,
        signature: str,
        key_version: str | None = None
    ) -> bool:
        expected_hash = self.compute_hash(content)
        if not hmac.compare_digest(expected_hash, content_hash):
            return False

        current_sig = self.generate_signature(content_hash, self.signing_key)
        if hmac.compare_digest(current_sig, signature):
            return True

        target_version = key_version or content.get("provenance", {}).get("key_version")
        if target_version and target_version in self.key_ring:
            old_key = self.key_ring[target_version].encode("utf-8")
            old_sig = self.generate_signature(content_hash, old_key)
            if hmac.compare_digest(old_sig, signature):
                return True

        for v, k_str in self.key_ring.items():
            rot_sig = self.generate_signature(content_hash, k_str.encode("utf-8"))
            if hmac.compare_digest(rot_sig, signature):
                return True

        return False

    def issue_passport(
        self,
        change: Any,
        assessment: Any | None = None,
        generated_by: Any | None = None,
        approvals: list[Any] | None = None,
        cost_impact: dict[str, Any] | None = None,
        recovery_proofs: list[dict[str, Any]] | None = None,
    ) -> Any:
        payload = self.build_passport_payload(
            change=change,
            assessment=assessment,
            approvals=approvals,
            cost_impact=cost_impact,
            recovery_proofs=recovery_proofs,
        )

        content_hash = self.compute_hash(payload)
        signature = self.generate_signature(content_hash)
        passport_number = f"CCP-{datetime.now(UTC).year}-{str(getattr(change, 'id', ''))[:8].upper()}"

        try:
            from app.models import ConsequencePassport, PassportStatus
            status_val = PassportStatus.ISSUED
        except (ImportError, ModuleNotFoundError):
            class ConsequencePassport:
                def __init__(self, **kwargs):
                    for k, v in kwargs.items():
                        setattr(self, k, v)
            class PassportStatus:
                ISSUED = "issued"
            status_val = PassportStatus.ISSUED

        passport = ConsequencePassport(
            change_request_id=getattr(change, "id"),
            generated_by_id=getattr(generated_by, "id", None),
            version="1.0",
            passport_number=passport_number,
            content=payload,
            content_hash=content_hash,
            signature=signature,
            status=status_val,
            issued_at=datetime.now(UTC),
        )

        return passport
