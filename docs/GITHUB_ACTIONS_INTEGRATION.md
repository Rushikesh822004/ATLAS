# ATLAS GitHub Actions CI/CD Integration Guide

ATLAS provides an automated pre-merge / pre-apply CI/CD Consequence Gate so engineering teams receive an objective `PASS` or `BLOCK` verdict before running `terraform apply`.

---

## 1. Workflow Components

- **Workflow File**: [`.github/workflows/atlas-gate.yml`](../.github/workflows/atlas-gate.yml)
- **CLI Runner**: [`scripts/atlas_ci_gate.py`](../scripts/atlas_ci_gate.py)
- **Backend API Endpoint**: `POST /api/v1/ci/evaluate`

---

## 2. How the Gate Works

```
Terraform Plan JSON (terraform show -json)
  └─▶ POST /api/v1/ci/evaluate
        ├─▶ Parse Plan + Redact Secrets
        ├─▶ Build Dependency Graph + Blast Radius
        ├─▶ Evaluate Consequence & Security Rules (Authoritative Policy)
        ├─▶ Compute Cost Impact & Anomalies
        ├─▶ Auto-issue HMAC-SHA256 Consequence Passport
        └─▶ Evaluate Governance Eligibility
              ├─▶ ELIGIBLE -> exit 0 (PASS) + upload atlas-passport.json
              └─▶ BLOCKED  -> exit 1 (BLOCK) + print blocking reasons + upload atlas-passport.json
```

---

## 3. Required GitHub Secrets (Never Printed in Logs)

Configure these secrets under **Repository Settings -> Secrets and variables -> Actions**:
- `ATLAS_API_URL`: Base HTTPS URL of your ATLAS backend API (e.g., `https://atlas.internal.example.com`)
- `ATLAS_API_TOKEN`: Short-lived or scoped Engineer/Admin JWT token (or set `ATLAS_CI_EMAIL` + `ATLAS_CI_PASSWORD` in restricted environments)

---

## 4. Local Dry-Run Example

```bash
export ATLAS_API_URL="http://127.0.0.1:8080"
export ATLAS_CI_EMAIL="admin@atlas.local"
export ATLAS_CI_PASSWORD="Admin12345!"

python scripts/atlas_ci_gate.py \
  --plan scripts/sample_terraform_plan.json \
  --title "Local Dry Run Gate" \
  --passport-out atlas-passport.json
```

- When deployment eligibility returns `BLOCKED`, `atlas_ci_gate.py` prints every blocking reason and exits with status code `1` (blocking pull requests/deploys cleanly without running `terraform apply`).
- Pass `--allow-warn-only` for informational PR comments without failing the pipeline.

