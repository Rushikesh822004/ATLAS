# ATLAS Architecture & End-to-End Data Flow

## High-Level System Components

- **Frontend SPA (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, React Query, Zustand, React Flow (`DependencyGraphView`), Recharts.
- **Backend API (`backend/app/`)**: Python 3.11+ FastAPI application (`app.main:app`) on port `8080` (E2E tests isolated on port `8085`).
- **Database (`backend/app/models/__init__.py`)**: SQLAlchemy 2.x async engine with Alembic migrations (`001`–`004`), supporting PostgreSQL (`docker-compose.yml`) and local SQLite (`data/atlas_persistent.db`) with strict tenant isolation via `tenant_id`.
- **Policy Source of Truth (`backend/app/core/policy.py`)**: Centralized `RiskAndGovernancePolicy` thresholds (`CRITICAL >= 60`, `HIGH >= 30`, `MEDIUM >= 15`, `LOW >= 5`, dual approval at `>= 30.0`) shared across analyzer, governance gate, passports, CI gate, and frontend.
- **Standalone Console (`backend/app/static/`)**: Lightweight `/console` view served directly by FastAPI.
- **Background Worker Skeleton (`backend/app/workers/`)**: Celery configuration (`celery_app.py`, `tasks.py`) stubbed cleanly for optional external Redis/worker deployment; synchronous request lifecycle executes core parsing/analysis directly today.

---

## Connected End-to-End Pipeline

Every stage operates against the same persisted `ChangeRequest` (`change_id`) and downstream linked tables in PostgreSQL/SQLite:

```
Terraform Plan JSON (upload, Scenarios A–E, or Guided Demo)
   │
   ▼  [Module 01: TerraformPlanParser]
Parsed Resources + Actions + Sensitive Redaction + Dual-Digest Checksum
   │
   ├──▶ [Module 02: DependencyGraphEngine (NetworkX)]
   │      Explicit Terraform reference edges (is_inferred=false)
   │      Scoped type-rule edges (is_inferred=true)
   │      Articulation-point SPOF detection & BFS Blast Radius
   │
   ├──▶ [Module 08: CostIntelligenceEngine]
   │      Static US-East-1 reference pricing (2024-11-15), 730 hr/mo
   │      Regional multipliers, BEFORE/AFTER deltas, Anomaly alerts
   │
   ▼  [Module 03 & 09: ConsequenceAnalyzer]
6-Category Risk Findings + SEC-001..SEC-005 Findings + Resilience Debt Items
   │
   ├──▶ [Module 04: CounterfactualSimulator] (Optional linked what-if comparison)
   ├──▶ [Module 05 & 06: Chaos & Recovery Proof] (Mode A Simulated / Mode B Docker Sandbox)
   ├──▶ [Module 07: ResilienceDebt Ledger] (Open -> In Progress -> Resolved / Accepted Risk)
   ├──▶ [Module 10: Infrastructure Memory & Audit Log] (Snapshots, Comparisons, AuditEvent)
   │
   ▼  [Module 11: PassportGenerator]
Canonical JSON + SHA-256 + Server HMAC-SHA256 + Pure-Python PDF + Tamper Check
   │
   ▼  [Module 12: GovernanceEngine]
RBAC Human Sign-off Gate (1 reviewer < 30 risk; 2 distinct reviewers >= 30 or High/Critical)
```

---

## Repository Directory Map

- `backend/app/api/routes/` — FastAPI endpoints organized by domain module
- `backend/app/services/` — Core analytical engines (`aws/`, `discovery/`, `graph/`, `consequence/`, `simulation/`, `chaos/`, `recovery/`, `cost/`, `monitoring/`, `passport/`, `governance/`, `audit.py`, `demo_scenarios.py`)
- `backend/migrations/versions/` — Schema migrations (`001_initial_19_models`, `002_add_accepted_at_to_resilience_debt`, `003_add_tenant_id_to_infrastructure_snapshots`, `004_aws_connections`)
- `frontend/src/pages/` — 14 React SPA screens (`/welcome`, `/dashboard`, `/changes`, `/changes/:id`, `/infrastructure` [incl. AWS Connection tab], `/simulator`, `/chaos`, `/resilience`, `/cost`, `/security`, `/passports`, `/governance`, `/settings`, `/login`)
- `.github/workflows/atlas-gate.yml` & `scripts/atlas_ci_gate.py` — CI/CD governance gate uploading Passport artifacts without running `terraform apply`
- `scripts/` — Windows setup/test/seed/E2E isolation scripts (`setup_windows.ps1`, `run_tests.py`, `setup_e2e_db.py`, `start_e2e_backend.py`)
