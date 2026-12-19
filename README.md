# ATLAS — Autonomous Cloud Consequence Intelligence & Resilience Engineering System

> **"Know the consequences before you change the cloud."**

ATLAS is a pre-deployment cloud infrastructure consequence analysis and resilience engineering platform. Instead of deploying a Terraform change blindly and hoping nothing breaks, ATLAS parses the Terraform plan JSON, maps resource dependencies, calculates Blast Radius, evaluates 6 risk categories, flags security exposures, estimates monthly/hourly AWS costs, compares counterfactual configurations, tests recovery objectives safely, issues a cryptographically signed **Cloud Consequence Passport**, and enforces role-based human approval gates before rollout.

---

## Key Capabilities & Honest Boundaries

- **12 Integrated Modules** linked around persisted `ChangeRequest` (`change_id`) workflows in SQLite / PostgreSQL.
- **Beginner-First Guided Experience**: Dedicated Welcome Screen and 9-step Guided Demo (`/welcome`) with built-in **Scenarios A–E** requiring **zero AWS credentials** and **zero Terraform CLI installation**.
- **Interactive Dependency Graph**: NetworkX topological graph preferring explicit Terraform references and clearly labeling inferred edges & articulation-point chokepoints.
- **Transparent Simulation & Estimates**:
  - Cloud Cost Intelligence (`/cost`) computes BEFORE/AFTER monthly and hourly estimates using a static AWS US-East-1 reference pricing table (`2024-11-15`, `730 hours/month`)—not live AWS billing.
  - Chaos Engineering (`/chaos`) separates **Mode A (Deterministic Simulation)** from **Mode B (Disposable Local Docker Sandbox)** and never touches production cloud resources or runs `terraform apply`.
- **Read-Only AWS & CI/CD Integration**: Secure STS `AssumeRole` registration (`aws_connections`), 9-resource discovery, `AWS-SEC-001`..`005` checks, CloudWatch `LIVE`/`UNAVAILABLE` telemetry, Cost Explorer actual billing hook, and GitHub Actions PASS/BLOCK CI gate (`.github/workflows/atlas-gate.yml`). *(Verified with mocks offline; live AWS calls require `boto3` + IAM read-only role credentials.)*
- **Cryptographic Passports & Governance**: Authoritative threshold policy (`backend/app/core/policy.py`), Canonical JSON + SHA-256 + server-side HMAC-SHA256 verification (`/verify-tamper`), synchronized PDF export, and RBAC dual-approver gates for High/Critical risk (`/governance`).

---

## Quick Start on Windows (Beginner Setup)

### Option 1: One-Click Windows Setup & Launch
1. Ensure **Python 3.11+**, **Node.js 18+**, and **pnpm** are installed.
2. Run initial setup once from PowerShell in `d:\ATLAS`:
   ```powershell
   .\scripts\setup_windows.ps1
   ```
3. Launch ATLAS anytime by double-clicking **`start_atlas.bat`** or running:
   ```powershell
   .\start_atlas.ps1
   ```
4. Open **http://localhost:3000/welcome** in your browser.
   - Demo Admin credentials: **`admin@atlas.local`** / **`Admin12345!`**
   - API Swagger Docs: `http://127.0.0.1:8080/api/docs`
5. Stop both local servers anytime via:
   ```powershell
   .\stop_atlas.ps1
   ```

### Option 2: Docker Compose
See `docker-compose.yml` and `.env.example` for full multi-container deployment (`postgres`, `redis`, `backend`, `frontend`, `prometheus`, `grafana`). *(Note: Verify `.env` secrets are rotated before any non-local use.)*

---

## Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Flow, Recharts, TanStack React Query, Zustand, Lucide Icons
- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2.x (async), Alembic, Pydantic v2, NetworkX, bcrypt, python-jose
- **Testing**: Python `unittest` + `httpx` ASGITransport API suite (`scripts/run_tests.py`), Vitest (`frontend/src/tests/`), Playwright (`frontend/tests/e2e/`)

---

## Documentation Index

- [`docs/AWS_INTEGRATION.md`](docs/AWS_INTEGRATION.md) — Read-only IAM STS AssumeRole setup, permissions & troubleshooting
- [`docs/TERRAFORM_WORKFLOW.md`](docs/TERRAFORM_WORKFLOW.md) — End-to-end `terraform show -json` ingestion & risk workflow
- [`docs/GITHUB_ACTIONS_INTEGRATION.md`](docs/GITHUB_ACTIONS_INTEGRATION.md) — CI/CD PASS/BLOCK gate setup using `atlas-gate.yml`
- [`docs/BEGINNER_GUIDE.md`](docs/BEGINNER_GUIDE.md) — Step-by-step instructions, glossary & troubleshooting
- [`docs/DEMO_SCENARIOS.md`](docs/DEMO_SCENARIOS.md) — Built-in Terraform Scenarios A–E walkthrough
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — System architecture & connected module data flow
- [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md) — Verified FastAPI REST endpoints
- [`docs/ATLAS_AUDIT_REPORT.md`](docs/ATLAS_AUDIT_REPORT.md) — Original baseline audit findings
- [`docs/ATLAS_MODULE_STATUS.md`](docs/ATLAS_MODULE_STATUS.md) — Baseline vs upgraded module status table
- [`docs/SECURITY.md`](docs/SECURITY.md) — RBAC, tenant isolation, HMAC Passports & Chaos safety rules
- [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md) — Executed test commands and observed results
- [`CHANGELOG.md`](CHANGELOG.md) — Complete upgrade changelog
