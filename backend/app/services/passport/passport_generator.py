"""
ATLAS — Cloud Consequence Passport (CCP) Generator & Verifier (Module 11)
The signature innovation of ATLAS.

Every evaluated infrastructure change is capable of generating a versioned,
machine-readable, auditable evidence report containing:
- Change identification & provenance
- Infrastructure diff summary
- Dependency graph topology metrics
- Blast-radius reachability analysis
- Security compliance findings
- Modeled cost impact
- Reliability & Resilience debt assessment
- Simulation results
- Chaos experiment outcomes & recovery proof
- Risk findings & prioritized recommendations
- Reviewer signatures & governance approval history
- SHA-256 cryptographic content digest & HMAC signature for tamper-proofing
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class PassportGenerator:
    """
    Builds, signs, and cryptographically verifies Cloud Consequence Passports.
    """

    def __init__(self, signing_key: Optional[str] = None):
        if signing_key:
            key_str = signing_key
        else:
            try:
                from app.core.config import get_settings
                key_str = get_settings().passport_key
            except Exception:
                key_str = "atlas-default-dev-signing-key-32-chars"
        self.signing_key = key_str.encode("utf-8")

    def build_passport_payload(
        self,
        change: Any,
        assessment: Optional[Any] = None,
        approvals: Optional[List[Any]] = None,
        cost_impact: Optional[Dict[str, Any]] = None,
        recovery_proofs: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Constructs the comprehensive machine-readable evidence passport payload.
        """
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

        assessment_data: Dict[str, Any] = {
            "risk_score": 0.0,
            "risk_level": "info",
            "findings_count": 0,
            "blast_radius": {},
            "graph_metrics": {},
        }
        findings_list: List[Dict[str, Any]] = []

        if assessment:
            risk_level_val = getattr(assessment, "risk_level", "info")
            assessment_data["risk_score"] = getattr(assessment, "risk_score", 0.0)
            assessment_data["risk_level"] = risk_level_val.value if hasattr(risk_level_val, "value") else str(risk_level_val)
            assessment_data["blast_radius"] = getattr(assessment, "blast_radius", {}) or {}

            dep_graph = getattr(assessment, "dependency_graph", None)
            if dep_graph and isinstance(dep_graph, dict):
                assessment_data["graph_metrics"] = dep_graph.get("metrics", {})

            for f in getattr(assessment, "risk_findings", []):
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

        security_findings: List[Dict[str, Any]] = []
        for sf in getattr(change, "security_findings", []) or []:
            sev_val = getattr(sf, "severity", "medium")
            security_findings.append({
                "check_id": getattr(sf, "check_id", ""),
                "title": getattr(sf, "title", ""),
                "severity": sev_val.value if hasattr(sev_val, "value") else str(sev_val),
                "remediation": getattr(sf, "remediation", ""),
                "is_resolved": getattr(sf, "is_resolved", False),
            })

        resilience_debt: List[Dict[str, Any]] = []
        for rd in getattr(change, "resilience_debt", []) or []:
            sev_val = getattr(rd, "severity", "medium")
            stat_val = getattr(rd, "status", "open")
            resilience_debt.append({
                "title": getattr(rd, "title", ""),
                "severity": sev_val.value if hasattr(sev_val, "value") else str(sev_val),
                "status": stat_val.value if hasattr(stat_val, "value") else str(stat_val),
                "suggested_remediation": getattr(rd, "suggested_remediation", ""),
            })

        approval_history: List[Dict[str, Any]] = []
        if approvals:
            for app in approvals:
                dec_val = getattr(app, "decision", "approved")
                rev_id = getattr(app, "reviewer_id", None)
                dec_at = getattr(app, "decided_at", None)
                approval_history.append({
                    "decision": dec_val.value if hasattr(dec_val, "value") else str(dec_val),
                    "reviewer_id": str(rev_id) if rev_id else None,
                    "comments": getattr(app, "comments", None),
                    "decided_at": dec_at.isoformat() if hasattr(dec_at, "isoformat") else str(dec_at or ""),
                })

        passport_content = {
            "passport_version": "1.0",
            "system": "ATLAS Cloud Consequence Intelligence",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "change": change_meta,
            "infrastructure_diff": diff_summary,
            "dependency_and_blast_radius": assessment_data,
            "risk_findings": findings_list,
            "security_findings": security_findings,
            "resilience_debt": resilience_debt,
            "cost_intelligence": cost_impact or {
                "estimated_monthly_delta_usd": 0.0,
                "status": "neutral",
            },
            "recovery_verification": recovery_proofs or [],
            "approval_history": approval_history,
            "provenance": {
                "algorithm": "HMAC-SHA256",
                "issuer": "ATLAS Consequence Engine v1.0",
            },
        }

        return passport_content

    def compute_hash(self, content: Dict[str, Any]) -> str:
        canonical_json = json.dumps(content, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_json).hexdigest()

    def generate_signature(self, content_hash: str) -> str:
        mac = hmac.new(self.signing_key, content_hash.encode("utf-8"), hashlib.sha256)
        return mac.hexdigest()

    def verify_integrity(self, content: Dict[str, Any], content_hash: str, signature: str) -> bool:
        expected_hash = self.compute_hash(content)
        if not hmac.compare_digest(expected_hash, content_hash):
            return False

        expected_sig = self.generate_signature(content_hash)
        return hmac.compare_digest(expected_sig, signature)

    def issue_passport(
        self,
        change: Any,
        assessment: Optional[Any] = None,
        generated_by: Optional[Any] = None,
        approvals: Optional[List[Any]] = None,
        cost_impact: Optional[Dict[str, Any]] = None,
        recovery_proofs: Optional[List[Dict[str, Any]]] = None,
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
        passport_number = f"CCP-{datetime.now(timezone.utc).year}-{str(getattr(change, 'id', ''))[:8].upper()}"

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
            issued_at=datetime.now(timezone.utc),
        )

        return passport
