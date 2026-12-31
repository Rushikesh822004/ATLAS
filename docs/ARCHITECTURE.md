# ATLAS Architecture & End-to-End Data Flow

## High-Level System Components

- **Frontend SPA (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, TanStack React Query, Zustand (`atlas-auth` auth status flag + `localStorage` access/refresh tokens with single-flight refresh rotation), React Flow (`DependencyGraphView`), Recharts, and top-level `ErrorBoundary` wrapping `<Routes>`.
- **Backend API (`backend/app/`)**: Python 3.11+ FastAPI (`app.main:create_app`), listening on port `8080` locally (Docker builds bind `${PORT:-8000}`), protected by CORS allowlists, CSP/HSTS/security headers, Redis/in-memory rate limiting (`RateLimiter`), and structured `structlog` logging.
- **Database (`backend/app/models/__init__.py`)**: Async SQLAlchemy 2.x ORM defining **21 application tables** across **6 sequential Alembic migrations** (`001_initial_19_models` through `006_aws_enc_tenant_iso`), supporting **Neon PostgreSQL** (`asyncpg` + TLS, `psycopg2` for Alembic) in production and SQLite (`data/atlas_persistent.db`) for local development.
- **Policy Source of Truth (`backend/app/core/policy.py`)**: Centralized `RiskAndGovernancePolicy` thresholds (`CRITICAL >= 60`, `HIGH >= 30`, `MEDIUM >= 15`, `LOW >= 5`, dual reviewer requirement at `>= 30.0`) shared across Consequence Engine, Security gate, Passports, CI Gate, and UI.
- **Production Hosting Topology**: Cloudflare Pages (`https://atlas-87r.pages.dev`) serves the Vite bundle -> Render Free (`https://atlas-api-dqfn.onrender.com`) runs 1 Uvicorn worker -> Neon PostgreSQL handles persistent state; one-time production Admin creation uses `backend/app/cli/bootstrap_admin.py` (PostgreSQL advisory lock `728391045`).
- **Background Worker Skeleton (`backend/app/workers/`)**: Celery configuration (`celery_app.py`, `tasks.py`) stubbed for future asynchronous queues; synchronous FastAPI handlers execute core parsing and analysis today.
- **Legacy Static Console (`backend/app/static/`)**: Mounted at `/static`; legacy prototype `/console` interface retained without updates (the React SPA is the primary authenticated interface).

---

## Connected End-to-End Pipeline

Every module operates against the persisted tenant-scoped `ChangeRequest` (`change_id`) and linked database entities:

```mermaid
flowchart TB
    Client["Browser Client"] -->|HTTPS| Frontend["Frontend Layer: Cloudflare Pages SPA (React 18 + Vite)"]
    Gate["GitHub Actions CLI (atlas-gate.yml -> atlas_ci_gate.py)"] -->|"POST /api/v1/ci/evaluate (Static Bearer ATLAS_API_TOKEN)"| APILayer
    Frontend -->|"REST /api/v1/* (Browser JWT + Refresh Rotation)"| APILayer

    subgraph Backend["Backend Service: Render Web Service (FastAPI + 1 Uvicorn Worker)"]
        APILayer["API Layer (19 Route Modules, Pydantic Validation, CORS, Headers)"]
        Auth["Auth & RBAC Layer (JWT Validation, require_role, ci.py Admin Check for Auto-Passport, tenant_id)"]
        Ingest["Sync Ingestion & Core Analysis (Parser -> Graph -> Consequence Engine + Initial Cost/Security/Debt)"]
        Modules["On-Demand Endpoints (Simulator, Chaos & Recovery Proof, Resilience Debt, Passports, Governance)"]

        APILayer --> Auth
        Auth --> Ingest
        Auth --> Modules
    end

    Ingest -->|"SQLAlchemy 2 Async + TLS (asyncpg)"| DB[("Neon PostgreSQL (Prod) / SQLite WAL (Dev)")]
    Modules -->|"SQLAlchemy 2 Async + TLS (asyncpg)"| DB

    subgraph Optional["Optional External & Host Integrations"]
        AWS["AWS Read-Only APIs (Boto3 STS AssumeRole)"]
        Redis["Redis (Rate Limits; In-Memory Fallback)"]
        Docker["Local Docker Daemon (Chaos Mode B)"]
        Celery["Celery Worker Skeleton (Stubbed/Planned)"]
    end

    APILayer -.->|"Optional"| Redis
    Modules -.->|"Connected Role ARN"| AWS
    Modules -.->|"Mode B only"| Docker
    Backend -.->|"Planned async worker"| Celery
```

---

## Database Entity Relationship Overview (All 21 Tables — Verified Foreign Keys)

```mermaid
erDiagram
    users ||--o{ revoked_token_families : "owns_family"
    users ||--o{ revoked_tokens : "revokes"
    revoked_token_families |o--o{ revoked_tokens : "groups"
    users |o--o{ aws_connections : "created_by"
    users |o--o{ tenant_platform_settings : "updated_by_id"
    users |o--o{ infrastructure_snapshots : "created_by_id"
    users |o--o{ audit_events : "user_id"
    infrastructure_snapshots ||--o{ infrastructure_resources : "snapshot_id"
    infrastructure_resources ||--o{ resource_relationships : "source_resource_id"
    infrastructure_resources ||--o{ resource_relationships : "target_resource_id"
    infrastructure_resources |o--o{ cost_observations : "resource_id"
    users |o--o{ change_requests : "created_by_id"
    infrastructure_snapshots |o--o{ change_requests : "snapshot_id"
    change_requests |o--o{ change_requests : "parent_change_id"
    change_requests ||--o| change_assessments : "change_request_id"
    change_assessments ||--o{ risk_findings : "assessment_id"
    change_requests |o--o{ simulation_scenarios : "change_request_id"
    users |o--o{ simulation_scenarios : "created_by_id"
    change_requests |o--o{ chaos_experiments : "change_request_id"
    users |o--o{ chaos_experiments : "executed_by_id"
    users |o--o{ recovery_objectives : "owner_id"
    chaos_experiments ||--o{ recovery_evidence : "experiment_id"
    recovery_objectives |o--o{ recovery_evidence : "objective_id"
    change_requests |o--o{ resilience_debt : "change_request_id"
    users |o--o{ resilience_debt : "assigned_to_id"
    change_requests |o--o{ security_findings : "change_request_id"
    change_requests ||--o| consequence_passports : "change_request_id"
    users |o--o{ consequence_passports : "issued_by_id"
    consequence_passports ||--o{ approval_records : "passport_id"
    users |o--o{ approval_records : "reviewer_id"
```

---

## Repository Directory Map

- `backend/app/api/routes/` — 19 domain routers (`auth`, `users`, `settings`, `dashboard`, `aws`, `ci`, `infrastructure`, `changes`, `graph`, `assessments`, `simulations`, `chaos`, `passports`, `governance`, `resilience`, `security`, `cost`, `memory`, `health`)
- `backend/app/services/` — Core engines (`aws/`, `discovery/`, `graph/`, `consequence/`, `simulation/`, `chaos/`, `recovery/`, `cost/`, `monitoring/`, `passport/`, `governance/`, `audit.py`, `demo_scenarios.py`)
- `backend/app/cli/` — Secure advisory-locked Admin bootstrap CLI (`bootstrap_admin.py`)
- `backend/migrations/versions/` — Alembic migrations `001` through `006` (`006_aws_encryption_and_tenant_isolation.py` latest)
- `frontend/src/pages/` — 14 React SPA screens (`/welcome`, `/dashboard`, `/changes`, `/changes/:id`, `/infrastructure`, `/simulator`, `/chaos`, `/resilience`, `/cost`, `/security`, `/passports`, `/governance`, `/settings`, `/login`)
- `frontend/src/components/common/` — Shared UI guardrails (`ErrorBoundary`, `ModuleGuide`, `TermTooltip`)
- `.github/workflows/` — Verification CI (`ci.yml`) and PR Terraform Consequence Gate (`atlas-gate.yml` -> `scripts/atlas_ci_gate.py`)
- `scripts/` — Setup, CI gate CLI, seed data, unittest integration runner (`run_tests.py`), and Playwright isolation helpers (`setup_e2e_db.py`, `start_e2e_backend.py`)
