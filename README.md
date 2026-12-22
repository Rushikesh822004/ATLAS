# ATLAS — Autonomous Cloud Consequence Intelligence & Resilience Engineering System

> **"Know the consequences before you change the cloud."**

ATLAS is a pre-deployment cloud infrastructure consequence analysis and resilience engineering platform. Instead of deploying a Terraform change blindly and hoping nothing breaks, ATLAS parses the Terraform plan JSON, maps resource dependencies, calculates Blast Radius, evaluates 6 risk categories, flags security exposures, estimates monthly/hourly AWS costs, compares counterfactual configurations, tests recovery objectives safely, issues a cryptographically signed **Cloud Consequence Passport**, and enforces role-based human approval gates before rollout.

---

## Key Capabilities & Honest Boundaries

- **12 Integrated Modules** linked around persisted `ChangeRequest` (`change_id`) workflows in SQLite / PostgreSQL, covering `/welcome`, `/dashboard`, `/infrastructure`, `/changes`, `/simulator`, `/cost`, `/chaos`, `/security`, `/resilience`, `/passports`, `/governance`, and `/settings`.
- **Beginner-First Guided Experience**: Protected Welcome Screen and 9-step Guided Demo (`/welcome`) with built-in **Scenarios A–E** requiring **zero AWS credentials** and **zero Terraform CLI installation**.
- **Interactive Dependency Graph**: NetworkX topological graph preferring explicit Terraform references and clearly labeling inferred edges & articulation-point chokepoints.
- **Unified Risk, Security & Governance Policy**: Authoritative thresholds in `backend/app/core/policy.py` (`critical >= 60`, `high >= 30`, `medium >= 15`, `low >= 5`) shared across Consequence Engine (`analyzer.py`), Security Findings, Passports, and Deployment Governance—enforcing dual distinct reviewers for `HIGH`/`CRITICAL` (`risk_score >= 30`) changes, Passport issuance, and unresolved Critical/High security checks.
- **Transparent Simulation & Cost Estimates**:
  - Cloud Cost Intelligence (`/cost`) computes BEFORE/AFTER monthly and hourly estimates (EC2, EBS, RDS) using a region-aware pricing provider backed by a static AWS reference catalog (`2024-11-15`, `730 hours/month`), optional AWS Cost Explorer integration, and explicit `STATIC CATALOG ESTIMATE` / `UNKNOWN` disclosure—never presenting estimates as live AWS billing.
  - Counterfactual Simulator (`/simulator`) compares baseline vs. alternative instance types, counts, and Multi-AZ configurations with transparent assumptions.
  - Chaos Engineering (`/chaos`) separates **Mode A (Deterministic Simulation)** from **Mode B (Disposable Local Docker Sandbox)** and never targets production cloud resources or executes `terraform apply`.
- **Read-Only AWS & CI/CD Integration**: Secure STS `AssumeRole` registration (`aws_connections`), read-only resource discovery, `AWS-SEC-001`..`005` checks, CloudWatch `LIVE`/`UNAVAILABLE` telemetry, and GitHub Actions PASS/BLOCK CI gate (`.github/workflows/atlas-gate.yml`). *(Offline tests use mocks; live AWS calls require `boto3` + IAM read-only role credentials.)*
- **Cryptographic Passports**: Canonical JSON + SHA-256 + server-side HMAC-SHA256 verification (`/passports`), tamper demonstration, and synchronized PDF/JSON exports.

---

## Quick Start on Windows (Beginner Setup)

### Option 1: One-Click Windows Setup & Launch
1. Ensure **Python 3.11+**, **Node.js 18+** (CI uses Node 20), and **pnpm** are installed.
2. Run initial setup once from PowerShell in `d:\ATLAS`:
   ```powershell
   .\scripts\setup_windows.ps1
   ```
3. Launch ATLAS anytime by double-clicking **`start_atlas.bat`** or running:
   ```powershell
   .\start_atlas.ps1
   ```
4. Open **http://localhost:3000/login** (or **http://localhost:3000/welcome**, which prompts for login if unauthenticated):
   - Seeded Admin: **`admin@atlas.local`** / **`Admin12345!`**
   - Seeded Engineer: **`engineer@atlas.local`** / **`Engineer12345!`**
   - API Swagger Docs: `http://127.0.0.1:8080/api/docs`
   - Health Check: `http://127.0.0.1:8080/api/v1/health`
   - Note: Both the backend (`8080`) and frontend (`3000`) must be running; if the backend is offline, the login screen reports that the backend API on port `8080` is unreachable.
5. Stop both local servers anytime via:
   ```powershell
   .\stop_atlas.ps1
   ```

### Option 2: Docker Compose
See `docker-compose.yml` and `.env.example` for full multi-container deployment (`postgres`, `redis`, `backend`, `frontend`, `prometheus`, `grafana`). *(Verify `.env` secrets are rotated before any non-local use.)*

---

## Verification & CI Checks

GitHub Actions (`.github/workflows/ci.yml`) runs on pushes and pull requests:
- **Backend CI (`backend/`)**: `ruff check app` and `pytest -v app/tests/unit`
- **Frontend CI (`frontend/`)**: `pnpm install --frozen-lockfile`, `pnpm run typecheck`, `pnpm exec vitest run src/tests/atlas.test.tsx`, and `pnpm run build`
- **Additional Suites**: Integration API suite (`scripts/run_tests.py`) and isolated Playwright E2E tests (`frontend/tests/e2e/`)

---

## Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Flow, Recharts, TanStack React Query, Zustand, Lucide Icons, Radix UI
- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2.x (async), Alembic, Pydantic v2, NetworkX, bcrypt, python-jose, structlog
- **Testing**: Pytest (`backend/app/tests/unit/`), Python `unittest` + `httpx` ASGITransport (`scripts/run_tests.py`), Vitest (`frontend/src/tests/`), Playwright (`frontend/tests/e2e/`)

---

## Documentation Index

- [`docs/BEGINNER_GUIDE.md`](docs/BEGINNER_GUIDE.md) — Step-by-step instructions, glossary & troubleshooting
- [`docs/DEMO_SCENARIOS.md`](docs/DEMO_SCENARIOS.md) — Built-in Terraform Scenarios A–E walkthrough
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — System architecture & connected module data flow
- [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md) — Verified FastAPI REST endpoints
- [`docs/AWS_INTEGRATION.md`](docs/AWS_INTEGRATION.md) — Read-only IAM STS AssumeRole setup, permissions & troubleshooting
- [`docs/TERRAFORM_WORKFLOW.md`](docs/TERRAFORM_WORKFLOW.md) — End-to-end `terraform show -json` ingestion & risk workflow
- [`docs/GITHUB_ACTIONS_INTEGRATION.md`](docs/GITHUB_ACTIONS_INTEGRATION.md) — CI/CD PASS/BLOCK gate setup using `atlas-gate.yml`
- [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) — Local development setup and conventions
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — Production/Docker deployment guidance
- [`docs/SECURITY.md`](docs/SECURITY.md) — RBAC, tenant isolation, HMAC Passports & Chaos safety rules
- [`docs/TESTING.md`](docs/TESTING.md) — How to run backend, frontend & E2E test suites
- [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md) — Executed test commands and observed results
- [`docs/ATLAS_AUDIT_REPORT.md`](docs/ATLAS_AUDIT_REPORT.md) — Original baseline audit findings
- [`docs/ATLAS_MODULE_STATUS.md`](docs/ATLAS_MODULE_STATUS.md) — Baseline vs upgraded module status table
- [`CHANGELOG.md`](CHANGELOG.md) — Upgrade changelog (see also [`docs/CHANGELOG.md`](docs/CHANGELOG.md))
