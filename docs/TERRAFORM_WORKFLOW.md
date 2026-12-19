# ATLAS Terraform Pre-Deployment Workflow Guide

ATLAS integrates directly into standard Terraform plan review pipelines without executing `terraform apply` or altering live cloud state.

---

## 1. End-to-End Developer Workflow

1. Author or modify `.tf` files locally.
2. Generate a binary execution plan:
   ```bash
   terraform init
   terraform plan -out=tfplan.binary
   ```
3. Export machine-readable Terraform Plan JSON:
   ```bash
   terraform show -json tfplan.binary > tfplan.json
   ```
   > **Important**: Always export Plan JSON (`terraform show -json`). Raw `.tf` HCL files cannot be evaluated directly by ATLAS.
4. Submit `tfplan.json` to ATLAS via:
   - **UI**: Open **Change Intelligence -> New Analysis** (`/changes`) and upload `.json` (10 MB max) or paste JSON, **OR**
   - **API**: `POST /api/v1/changes/` or `POST /api/v1/changes/upload`, **OR**
   - **CI/CD**: Run `python scripts/atlas_ci_gate.py --plan tfplan.json` (or `.github/workflows/atlas-gate.yml`).

---

## 2. What ATLAS Executes on Every Submission

1. **Plan Validation & Redaction (`Module 01`)**: Validates `format_version`/`terraform_version`, extracts resource actions (`create`, `update`, `delete`, `replace`, `no-op`), parses `configuration.root_module` references, and masks `before_sensitive`/`after_sensitive` fields as `(sensitive)`.
2. **Dependency Topology & Blast Radius (`Module 02`)**: Builds NetworkX DAG prioritizing explicit Terraform references over scoped type rules, highlighting Single Points of Failure and blast radius.
3. **Consequence & Security Analysis (`Modules 03 & 09`)**: Evaluates 6 consequence categories (`high_availability`, `data_durability`, `security_posture`, `financial_impact`, `dependency_impact`, `resilience_impact`) and `SEC-001`..`SEC-005` security rules against the authoritative policy (`backend/app/core/policy.py`).
4. **Cost Estimate (`Module 08`)**: Models BEFORE/AFTER monthly and hourly delta across selected region multipliers (`STATIC CATALOG ESTIMATE`, `AWS PRICING API ESTIMATE`, or `UNKNOWN`).
5. **Cloud Consequence Passport (`Module 11`)**: Seals parsed resources, findings, blast radius, cost estimate, recovery proofs, and governance readiness into canonical SHA-256 + server HMAC-SHA256 JSON & PDF-1.4 artifacts.
6. **Governance Sign-Off (`Module 12`)**: Evaluates deployment eligibility (`PASS`/`ELIGIBLE` vs `BLOCK`), requiring `1` reviewer for `INFO`/`LOW`/`MEDIUM` (`risk_score < 30`) and `2` distinct human reviewers for `HIGH`/`CRITICAL` (`risk_score >= 30`) + zero unresolved High/Critical security findings.

