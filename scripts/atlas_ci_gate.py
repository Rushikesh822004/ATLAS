"""
ATLAS — CI/CD Consequence Gate CLI (`scripts/atlas_ci_gate.py`)
Submits a `terraform show -json` file to ATLAS `/api/v1/ci/evaluate`, writes a summary +
Consequence Passport artifact JSON, prints human-readable blocking reasons, and exits non-zero
when deployment governance blocks the change. Never prints secrets or runs `terraform apply`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx


def _get_token(client: httpx.Client, api_url: str) -> str:
    token = os.environ.get("ATLAS_API_TOKEN", "").strip()
    if token:
        return token

    email = os.environ.get("ATLAS_CI_EMAIL", "").strip()
    password = os.environ.get("ATLAS_CI_PASSWORD", "").strip()
    if not email or not password:
        raise RuntimeError(
            "Authentication required: set ATLAS_API_TOKEN or ATLAS_CI_EMAIL + ATLAS_CI_PASSWORD environment variables."
        )
    resp = client.post(f"{api_url}/api/v1/auth/login", json={"email": email, "password": password})
    if resp.status_code != 200:
        raise RuntimeError(f"ATLAS login failed (HTTP {resp.status_code}).")
    return resp.json()["access_token"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate a Terraform Plan JSON against ATLAS Governance Gate")
    parser.add_argument("--plan", required=True, help="Path to Terraform Plan JSON file (`terraform show -json`)")
    parser.add_argument("--title", default=os.environ.get("GITHUB_REF_NAME", "CI/CD Terraform Change"), help="Change title")
    parser.add_argument("--region", default=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"), help="Cost region")
    parser.add_argument("--api-url", default=os.environ.get("ATLAS_API_URL", "http://127.0.0.1:8080"), help="ATLAS backend URL")
    parser.add_argument("--passport-out", default="atlas-passport.json", help="Output path for Passport artifact JSON")
    parser.add_argument("--allow-warn-only", action="store_true", help="Exit 0 even if Governance BLOCKS (informational mode)")
    args = parser.parse_args()

    plan_path = Path(args.plan)
    if not plan_path.exists():
        sys.stderr.write(f"[ATLAS GATE ERROR] Plan file not found: {plan_path}\n")
        return 2

    plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
    api_url = args.api_url.rstrip("/")

    with httpx.Client(timeout=60.0) as client:
        token = _get_token(client, api_url)
        resp = client.post(
            f"{api_url}/api/v1/ci/evaluate",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "title": args.title,
                "terraform_plan": plan_data,
                "region": args.region,
                "auto_generate_passport": True,
                "force_reanalysis": True,
            },
        )
        if resp.status_code not in (200, 201):
            sys.stderr.write(f"[ATLAS GATE ERROR] API returned HTTP {resp.status_code}: {resp.text[:300]}\n")
            return 2

        verdict = resp.json()

    if verdict.get("passport_content"):
        Path(args.passport_out).write_text(json.dumps(verdict["passport_content"], indent=2), encoding="utf-8")

    print("============================================================")
    print(f" ATLAS CONSEQUENCE GATE : {verdict['gate_status']}")
    print("============================================================")
    print(f"Change Title            : {verdict['title']}")
    print(f"Change ID               : {verdict['change_id']}")
    print(f"Passport Number         : {verdict.get('passport_number')}")
    print(f"Risk Score / Level      : {verdict['risk_score']} / 100 ({str(verdict['risk_level']).upper()})")
    print(f"Security Findings       : {verdict['security_findings_count']}")
    print(f"Estimated Cost Delta    : ${float(verdict['monthly_cost_delta']):+.2f}/mo ({verdict['pricing_mode']})")
    print(f"Approvals               : {verdict['approvals_received']} / {verdict['approvals_required']}")
    if verdict.get("blocking_reasons"):
        print("Blocking Reasons:")
        for b in verdict["blocking_reasons"]:
            print(f"  - {b}")
    if verdict.get("warnings"):
        print("Warnings:")
        for w in verdict["warnings"]:
            print(f"  - {w}")

    if verdict["gate_status"] != "PASS" and not args.allow_warn_only:
        sys.stderr.write("\n[ATLAS GATE BLOCKED] Deployment governance checks not satisfied.\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

