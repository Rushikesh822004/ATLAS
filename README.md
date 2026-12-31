# ATLAS — Autonomous Cloud Consequence Intelligence & Resilience Engineering System

> **"Know the consequences before you change the cloud."**

[![ATLAS CI](https://github.com/Rushikesh822004/ATLAS/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Rushikesh822004/ATLAS/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115.5-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15_(Docker%2FCI)_%7C_Neon-4169E1?logo=postgresql&logoColor=white)

**Live Demo:** [ATLAS Web Application (Cloudflare Pages)](https://atlas-87r.pages.dev) · **Live API Health:** [`/api/v1/health` (Render)](https://atlas-api-dqfn.onrender.com/api/v1/health) · **Docs:** [Documentation Index](#28-documentation-index)

---

## 1. Introduction

**ATLAS** is a full-stack, pre-deployment cloud infrastructure consequence intelligence and resilience governance platform. Before running `terraform apply`, engineering teams submit a Terraform execution plan JSON (`terraform show -json`) so ATLAS can model resource dependencies, compute blast radius and graph-theoretic single points of failure (SPOFs), run deterministic risk and security checks, estimate cost deltas, test resilience scenarios, issue an HMAC-SHA256 **Cloud Consequence Passport**, and enforce RBAC human approvals.

ATLAS connects architecture discovery, risk analysis, cost modeling, and governance around persisted tenant-scoped `ChangeRequest` records. It **never** executes `terraform apply` or mutates live AWS infrastructure.

---

## 2. Problem Statement

When teams modify VPC networking, security groups, load balancers, compute nodes, or databases via Infrastructure as Code (IaC), Terraform diffs alone do not surface systemic operational risk:

- **Hidden Blast Radius**: Deleting or replacing a foundational resource (`aws_vpc`, `aws_subnet`, `aws_rds_instance`, or `aws_lb`) silently cascades to dependent services.
- **Unpriced Changes**: Attribute diffs omit projected regional monthly and hourly cost deltas.
- **Late Security Discovery**: Exposures (`0.0.0.0/0` administrative ports, wildcard IAM policies, public or unencrypted storage) are often caught only after provisioning.
- **Unbound Approvals**: Informal sign-offs rarely tie a tamper-evident snapshot of risk and security evidence to specific human reviewers.

---

## 3. Project Objectives

1. **Pre-Deployment Analysis**: Parse `terraform show -json` output, mask sensitive fields prior to downstream persistence in `parsed_changes`, and evaluate changes without running `terraform apply`.
2. **Graph-Grounded Blast Radius**: Model explicit Terraform references and labeled architectural rules via NetworkX to identify DAG ordering, critical paths, and graph-theoretic SPOF candidates.
3. **Deterministic Risk, Security & Cost Analysis**: Produce evidence-backed findings across 6 risk categories using shared policy thresholds (`backend/app/core/policy.py`).
4. **Tamper-Evident Accountability**: Seal evidence into canonical JSON + SHA-256 + server HMAC-SHA256 **Consequence Passports** with PDF export and RBAC approval tracking.
5. **Beginner Accessibility & Honest Disclosures**: Provide a zero-credential 9-step Guided Demo (`/welcome`, Scenarios A–E) while explicitly labeling simulated models, static pricing estimates, and live AWS telemetry.

---

## 4. Solution Overview

1. **Plan Ingestion & Redaction**: Validates `terraform show -json`, masks `before_sensitive`/`after_sensitive` trees and credential keys as `"(sensitive)"` in `parsed_changes`, and computes idempotency/redacted digests.
2. **Topological Mapping**: Constructs a directed dependency graph (`source -> target` means *source depends on target*) to trace downstream blast radius on the reversed graph and detect undirected articulation-point SPOF candidates.
3. **Consequence, Security & Cost Pipeline**: Executes deterministically during submission (`POST /api/v1/changes/` or `/api/v1/ci/evaluate`), creating `ChangeAssessment`, `RiskFinding`, `SecurityFinding`, and `ResilienceDebt` records alongside monthly/hourly cost estimates (`730 hr/mo`).
4. **Optional Resilience & Cloud Extensions**: Users can independently run counterfactual modeling (`/simulator`), Mode A/B chaos & recovery exercises (`/chaos`), read-only AWS discovery/CloudWatch/billing probes (`/infrastructure`, `/cost`), Passport generation (`/passports`), and RBAC sign-off (`/governance`).

---

## 5. Key Features & Capabilities

| Capability | Status | Scope & Disclosure |
|---|---|---|
| Terraform Plan JSON processing, redaction & Scenarios A–E | **Implemented** | Handles JSON from `terraform show -json` only (not raw `.tf` HCL). Verified in Pytest & Playwright. |
| NetworkX Dependency Graph, DAG sort & SPOF candidates | **Implemented** | Prefers explicit Terraform refs; uses scoped `DEPENDENCY_RULES` fallback; includes pure-Python parity engine. |
| 6-Category Consequence Engine + Shared Policy Thresholds | **Implemented** | Deterministic scoring via `backend/app/core/policy.py`. |
| Scenario Simulator (`/simulator`) | **Implemented (Simulated)** | Persists comparisons to DB using static pricing catalog & heuristic availability scoring (`+25/+35/+15`). |
| Cost Intelligence (`/cost`) | **Implemented (Static Default) + Optional AWS** | Uses static US-East-1 reference catalog (`2024-11-15`) + regional multipliers; optionally queries AWS Pricing / Cost Explorer. |
| Chaos Laboratory & Recovery Proof (`/chaos`) | **Implemented (Mode A) + Env-Dependent (Mode B)** | Mode A runs deterministic modeling; Mode B runs `--network none` `alpine:latest` containers (requires local Docker daemon). |
| Security & Resilience Debt (`SEC-001..005`) | **Implemented** | Deterministic Terraform & AWS live-config posture rules (`AWS-SEC-001..005`), RBAC resolution, audit trail. |
| Passports & Governance (`/passports`, `/governance`) | **Implemented** | Canonical JSON + SHA-256 + server HMAC-SHA256, `/verify-tamper`, PDF 1.4 export, 1-vs-2 reviewer RBAC gate. |
| Infrastructure & Read-Only AWS Discovery (`/infrastructure`) | **Implemented (Optional External AWS)** | SQL history/compare/audit log + Boto3 STS `AssumeRole` scan (`15` resource types). Live scans require customer IAM permissions. |
| GitHub Actions Consequence Gate (`atlas-gate.yml`) | **Implemented (Config-Driven)** | Evaluates Terraform Plan JSON via `POST /api/v1/ci/evaluate` when secrets are set and merges are gated via branch protection. |
| Celery Worker Task (`backend/app/workers/`) | **Stubbed / Planned** | Worker entrypoint exists in Compose, while `analyze_change_task` is a Phase 2 stub; routes execute synchronously today. |

---

## 6. ATLAS Modules & Navigation Mapping

ATLAS exposes **12 navigation views** in [`MainLayout.tsx`](frontend/src/layouts/MainLayout.tsx) mapped to the platform's backend domain engines (`14` total SPA pages including `/changes/:id` and `/login`, backed by `19` FastAPI route modules):

| # | UI Navigation View | Route | Domain Scope / Engines Covered | Primary Backend Endpoints | Data / Modeling Basis |
|---|---|---|---|---|---|
| 01 | **Guided Demo** | `/welcome` | 9-step beginner tour & Scenarios A–E launcher | Orchestrates `/changes/*`, `/cost/*`, `/security/*`, `/simulations/*`, `/chaos/*`, `/passports/*`, `/governance/*` | Persisted workflow over synthetic demo plans |
| 02 | **Overview** | `/dashboard` | Live tenant resilience summary & risk distribution | `GET /api/v1/dashboard/stats`, `GET /api/v1/aws/connections` | Live tenant SQL aggregations |
| 03 | **Infrastructure** | `/infrastructure` | Infrastructure Memory (snapshots, compare, audit log) & AWS STS Connection | `/api/v1/infrastructure/*`, `/api/v1/memory/*`, `/api/v1/aws/*` | SQL history + optional read-only AWS STS scan |
| 04 | **Change Intelligence** | `/changes`, `/changes/:id` | Module 01 Discovery, Module 02 Graph & Module 03 Consequence Engine | `/api/v1/changes/*`, `GET /api/v1/graph/topology`, `GET /api/v1/assessments/{id}` | Terraform JSON traversal, NetworkX, deterministic rules |
| 05 | **Scenario Simulator** | `/simulator` | Module 04 Counterfactual Simulator | `POST /api/v1/simulations/compare`, `GET /api/v1/simulations/history` | Simulated cost/availability comparison (DB-persisted) |
| 06 | **Cost Intelligence** | `/cost` | Module 08 Cloud Cost Intelligence | `GET /api/v1/cost/summary`, `/changes/{id}`, `/actual-billing` | Static catalog (`730 hr/mo`) + optional AWS Cost Explorer |
| 07 | **Chaos Laboratory** | `/chaos` | Module 05 Chaos Lab & Module 06 Recovery Proof Engine | `/api/v1/chaos/experiments*`, `/objectives`, `/sandbox-status`, `/cloudwatch-recovery` | Mode A deterministic model; Mode B local Docker; optional CloudWatch |
| 08 | **Security** | `/security` | Module 09 Security Intelligence (`SEC-001..005`, `AWS-SEC-001..005`) | `GET /api/v1/security/findings`, `PUT .../resolve` | Deterministic Terraform & AWS config rules |
| 09 | **Resilience Debt** | `/resilience` | Module 07 Resilience Debt Ledger | `GET /api/v1/resilience/debt`, `PUT .../status` | Live tenant SQL lifecycle (`open` -> `resolved`/`accepted_risk`) |
| 10 | **Passports** | `/passports` | Module 11 Cloud Consequence Passport | `POST .../generate/{id}`, `GET .../{id}`, `/pdf`, `/verify`, `/verify-tamper` | Canonical JSON, SHA-256, server HMAC-SHA256, PDF 1.4 |
| 11 | **Governance** | `/governance` | Module 12 Deployment Governance & Policy Gate | `GET .../policy`, `/eligibility/{id}`, `GET/POST .../approvals`, `POST /api/v1/ci/evaluate` | Server-enforced RBAC dual-approval & policy gate |
| 12 | **Admin & Settings** | `/settings` | RBAC Users, Tenant Defaults & Health (`adminOnly` link) | `/api/v1/users/*`, `/api/v1/settings/platform`, `/api/v1/health*` | Tenant user CRUD & platform defaults (`admin` role required) |

---

## 7. System Architecture

```mermaid
flowchart TB
    Client["Browser Client (SPA)"] -->|HTTPS| Frontend["Frontend Layer: Cloudflare Pages (React 18 + Vite)"]
    GateCI["GitHub Actions CLI (atlas-gate.yml -> scripts/atlas_ci_gate.py)"] -->|"POST /api/v1/ci/evaluate (Static Bearer ATLAS_API_TOKEN)"| APILayer
    Frontend -->|"REST /api/v1/* (Browser Access JWT + Refresh Rotation)"| APILayer

    subgraph Backend["Backend Service: Render Web Service (FastAPI + 1 Uvicorn Worker)"]
        APILayer["API & Middleware (Routes, Pydantic Validation, CORS, Security Headers)"]
        AuthRBAC["Auth & RBAC (JWT Validation, require_role, ci.py Admin Check for Auto-Passport, tenant_id)"]
        CorePipeline["Sync Ingestion & Analysis (Terraform Parser -> Dependency Graph -> Consequence Engine + Initial Cost/Security/Debt)"]
        FeatureServices["On-Demand Endpoints (Scenario Simulator, Chaos/Recovery Proof, Resilience Debt, Passports, Governance)"]

        APILayer --> AuthRBAC
        AuthRBAC --> CorePipeline
        AuthRBAC --> FeatureServices
    end

    CorePipeline -->|"SQLAlchemy 2 Async + TLS (asyncpg)"| DB[("Primary Database: Neon PostgreSQL (Prod) / SQLite WAL (Dev)")]
    FeatureServices -->|"SQLAlchemy 2 Async + TLS (asyncpg)"| DB

    subgraph Optional["Optional External & Host Integrations"]
        AWS["AWS Read-Only APIs (Boto3 STS AssumeRole: Discovery, Pricing, Cost Explorer, CloudWatch)"]
        Redis["Redis (Rate Limit Store; Falls Back to Bounded In-Memory)"]
        Docker["Local Docker Daemon (Chaos Mode B Alpine Container)"]
        Celery["Celery Worker Skeleton (backend/app/workers/ - Stubbed/Planned)"]
    end

    APILayer -.->|"Bounded TTL fallback if absent"| Redis
    FeatureServices -.->|"Connected AWS Role ARN only"| AWS
    FeatureServices -.->|"Mode B only"| Docker
    Backend -.->|"Planned async execution"| Celery
```

---

## 8. Project Architecture

While **System Architecture** (Section 7) shows runtime hosting and network boundaries across Cloudflare Pages, Render, and Neon PostgreSQL, **Project Architecture** documents the internal code organization and module dependencies inside [`frontend/src/`](frontend/src/) and [`backend/app/`](backend/app/).

```mermaid
flowchart TB
    subgraph FE["Frontend Codebase (frontend/src)"]
        MainApp["Entry & Routing (main.tsx, App.tsx, ErrorBoundary)"]
        Layouts["Layouts (layouts/MainLayout.tsx)"]
        Pages["Pages (pages/*.tsx - 14 Route Screens)"]
        Components["Reusable Components (ModuleGuide, TermTooltip, DependencyGraphView)"]
        State["State Management (app/store.ts Zustand + React Query Cache)"]
        APIClient["API Client (services/api.ts Axios + 401 Single-Flight Refresh)"]

        MainApp --> Layouts
        MainApp --> Pages
        MainApp --> State
        Layouts --> Pages
        Layouts --> State
        Pages --> Components
        Pages --> State
        Pages --> APIClient
        State <--> APIClient
    end

    APIClient -->|"HTTPS JSON /api/v1/* (Bearer JWT)"| Routes

    subgraph BE["Backend Codebase (backend/app)"]
        Entry["App Factory & Middleware (main.py: CORS, Headers, RateLimiter, /metrics)"]
        Routes["API Routes (api/routes/* - 19 Domain Routers)"]
        Schemas["Pydantic Schemas (schemas/__init__.py & Route Models)"]
        Services["Services Layer (discovery, graph, consequence, cost, sim, chaos, recovery, passport, governance, aws, audit)"]
        Core["Core Modules (config, database, security, policy, encryption, rate_limit, logging)"]
        Workers["Workers Skeleton (workers/celery_app.py, tasks.py - Stubbed/Planned, Not Wired to Routes)"]

        Entry --> Routes
        Entry --> Core
        Routes --> Schemas
        Routes --> Services
        Routes --> Core
        Services --> Core
        Workers -.->|"Reads config & logger only"| Core
    end

    subgraph Persist["Persistence Layer"]
        Models["SQLAlchemy Models (models/__init__.py - 21 ORM Tables)"]
        Alembic["Alembic Migrations (migrations/env.py + versions/001..006)"]
        DB[("PostgreSQL (Neon / CI) or SQLite WAL")]

        Models --> Alembic
        Core -->|"AsyncSession (asyncpg / aiosqlite)"| DB
        Alembic -->|"Sync DDL (psycopg2 / sqlite3)"| DB
    end

    Routes --> Models
    Services --> Models

    subgraph Ext["Optional Runtime Integrations"]
        AWSExt["AWS APIs (boto3 STS AssumeRole via aws/ & pricing/cloudwatch)"]
        RedisExt["Redis (rate_limit.py Store; Bounded In-Memory Fallback)"]
        DockerExt["Local Docker Daemon (chaos_engine.py Mode B Alpine)"]
    end

    Services -.->|"Connected Role ARN"| AWSExt
    Core -.->|"Optional"| RedisExt
    Services -.->|"Mode B only"| DockerExt
```

### Architecture Breakdown

1. **Frontend Architecture (`frontend/src/`)**:
   - [`main.tsx`](frontend/src/main.tsx) configures TanStack React Query (`retry: 2`, `staleTime: 30_000`) and mounts [`App.tsx`](frontend/src/App.tsx), which wraps all `<Routes>` in [`ErrorBoundary`](frontend/src/components/common/ErrorBoundary.tsx) and gates authenticated screens through `ProtectedRoute`.
   - [`layouts/MainLayout.tsx`](frontend/src/layouts/MainLayout.tsx) renders the responsive shell and filters navigation links by `user.role` (restricting **Admin & Settings** visually to `admin`), while `14` files in `pages/` consume shared primitives in `components/common/` (`ModuleGuide`, `TermTooltip`, `ErrorBoundary`) and `components/graph/` (`DependencyGraphView`).
   - State is split cleanly: [`app/store.ts`](frontend/src/app/store.ts) tracks user session state (`atlas-auth` persists only `isAuthenticated`, keeping access/refresh tokens in `localStorage`), and React Query caches API responses.

2. **Backend Architecture (`backend/app/`)**:
   - [`main.py`](backend/app/main.py) builds the FastAPI application (`create_app()`), mounts static `/static` console files if present, wires CORS/security headers/rate limits/`/metrics`, executes lifespan tasks (SQLite WAL check, metadata init, and optional one-time [`bootstrap_admin.py`](backend/app/cli/bootstrap_admin.py)), and registers `19` API routers under `/api/v1`.
   - Strict separation of concerns keeps HTTP route handlers in `api/routes/`, validation contracts in `schemas/__init__.py`, reusable business logic in `services/`, shared config/crypto/policy in `core/`, and ORM tables in `models/__init__.py`.
   - `workers/` (`celery_app.py`, `tasks.py`) defines a Celery skeleton (`analyze_change_task`) that only reads `config` and `logging` and returns `{"status": "queued"}`; no API route dispatches tasks to Celery yet.

3. **API Communication (`services/api.ts` ↔ `/api/v1/*`)**:
   - [`frontend/src/services/api.ts`](frontend/src/services/api.ts) binds a shared Axios client to `${VITE_API_URL || ''}/api/v1` (using Vite's dev proxy when `VITE_API_URL` is unset and cross-origin HTTPS in production), attaches `Authorization: Bearer <access_token>`, and coordinates single-flight `401` refresh rotation (`POST /auth/refresh`) with `store.ts` via `registerAuthLifecycleHandlers`.
   - Browser sessions use rotating refresh JWTs (`/auth/login` + `/auth/refresh`), whereas CI gates ([`scripts/atlas_ci_gate.py`](scripts/atlas_ci_gate.py)) authenticate to `POST /api/v1/ci/evaluate` with a static pre-issued `ATLAS_API_TOKEN` Bearer header (validated by `require_role("admin", "engineer", "reviewer")`, plus an explicit `admin` check in [`ci.py`](backend/app/api/routes/ci.py) when `auto_generate_passport=true`).
   - Backend handlers validate payloads with Pydantic v2 schemas (returning JSON `422` validation details parsed safely on the frontend via `getApiErrorMessage`).

4. **Business Logic & Service Layer (`backend/app/services/`)**:
   - Domain engines live outside route handlers: Terraform JSON parsing (`discovery/terraform_parser.py`), graph/SPOF analysis (`graph/dependency_graph.py`), 6-category consequence scoring (`consequence/analyzer.py`), counterfactual simulation (`simulation/simulator.py`), chaos execution (`chaos/chaos_engine.py`), recovery SLO proof (`recovery/proof_engine.py`), cost estimation (`cost/cost_engine.py`, `pricing_providers.py`), cryptographic Passports (`passport/passport_generator.py`), dual-approval checks (`governance/governance_engine.py`), and audit logging (`audit.py`).
   - Core thresholds in [`core/policy.py`](backend/app/core/policy.py) act as the single source of truth shared across Consequence Engine, Passports, Governance, and `/ci/evaluate`.

5. **Database & Persistence Layer (`models/`, `migrations/`, `core/database.py`)**:
   - [`backend/app/core/database.py`](backend/app/core/database.py) initializes `create_async_engine` (`asyncpg` with TLS normalization for Neon PostgreSQL or `aiosqlite` with `PRAGMA foreign_keys=ON` and WAL mode for local SQLite) and provides `AsyncSessionLocal` via `get_db()`.
   - [`backend/app/models/__init__.py`](backend/app/models/__init__.py) defines `21` ORM tables inheriting from `Base`. [`backend/migrations/env.py`](backend/migrations/env.py) and `migrations/versions/001`–`006` manage schema evolution synchronously via `psycopg2`/`sqlite3` (`sync_database_url`).

6. **Authentication & Authorization (`auth.py`, `core/security.py`, `users.py`, `settings.py`)**:
   - [`core/security.py`](backend/app/core/security.py) implements `bcrypt` cost-12 password hashing and HS256 JWT signing/decoding (`jti`, `family_id`, `gen`). [`api/routes/auth.py`](backend/app/api/routes/auth.py) enforces `RevokedToken` / `RevokedTokenFamily` replay and cutoff verification in `get_current_user` and resolves `tenant_id` via `resolve_user_tenant_id`.
   - `require_role(...)` enforces server-side RBAC across routes: `/users/*`, `/settings/platform` (`PUT`), `/aws/connections*`, Chaos Mode B, and CI auto-Passport issuance enforce `admin`, while state-changing governance/security/resilience/chaos routes block `viewer` with HTTP `403`.

7. **External Integrations (`aws/`, `cost/`, `monitoring/`, `rate_limit.py`, `chaos_engine.py`)**:
   - **AWS Integration (Optional)**: [`aws/client_factory.py`](backend/app/services/aws/client_factory.py), `aws/discovery_service.py`, `aws/security_auditor.py`, `monitoring/cloudwatch_provider.py`, and `cost/pricing_providers.py` use Boto3 STS `AssumeRole` (`ExternalId` encrypted via [`core/encryption.py`](backend/app/core/encryption.py) `ATLAS_DATA_ENCRYPTION_KEY`) for read-only discovery, CloudWatch telemetry, and AWS Pricing/Cost Explorer—disclosing `NOT CONNECTED` or `UNAVAILABLE` cleanly when unconfigured.
   - **Redis & Local Docker (Optional)**: [`core/rate_limit.py`](backend/app/core/rate_limit.py) connects to Redis when reachable and falls back to bounded-TTL in-memory counters otherwise (`max_memory_keys=10_000`); Mode B chaos invokes ephemeral `alpine:latest` containers through the host Docker CLI and returns HTTP `503` when Docker is absent.

---

## 9. Complete Technology Stack

| Layer | Technologies (Verified Dependencies) | Purpose in ATLAS |
|---|---|---|
| **Frontend Core** | `react` (`^18.3.1`), `react-dom` (`^18.3.1`), `typescript` (`^5.6.3`), `vite` (`^6.0.3`) | UI rendering, strict static typing, local `/api` proxy, production bundling |
| **State & Networking** | `react-router-dom` (`^6.28.0`), `@tanstack/react-query` (`^5.62.2`), `zustand` (`^5.0.1`), `axios` (`^1.7.9`) | Navigation, server cache, auth lifecycle, single-flight token refresh |
| **UI & Charts** | `tailwindcss` (`^3.4.16`), `reactflow` (`^11.11.4`), `recharts` (`^2.13.3`), `lucide-react`, `date-fns` | Styling, topology DAG view, risk/cost charts, local timestamps |
| **Backend API** | `fastapi` (`0.115.5`), `uvicorn[standard]` (`0.32.1`), `pydantic` (`2.10.3`), `pydantic-settings` | Async REST routes, schema validation, production startup checks |
| **Persistence** | `sqlalchemy` (`2.0.36`), `alembic` (`1.14.0`), `asyncpg` (`0.30.0`), `psycopg2-binary`, `aiosqlite` | Async ORM, schema migrations, Neon TLS pooling, local SQLite |
| **Graph Analysis** | `networkx` (`3.4.2`) | Directed graph traversal, weakly connected components, articulation points |
| **Security & Crypto** | `python-jose[cryptography]`, `bcrypt` (`4.0.1`), `cryptography` (`44.0.0`), plus Python stdlib `hmac` & `hashlib` | Cost-12 hashing, HS256 JWTs, Fernet field encryption, HMAC Passports |
| **Cloud & Reporting** | `boto3` (`1.35.80`), `botocore` (`1.35.80`), custom PDF-1.4 renderer (`passport_generator.py`) | Read-only AWS APIs, deterministic JSON & PDF Passports |
| **Cache, Queue & HTTP** | `redis` (`5.2.1`), `structlog` (`24.4.0`), `httpx` (`0.28.1`), `celery` (`5.4.0`) *(stubbed/planned)* | Rate-limit backend, logging, gate client; Celery tasks stubbed for Phase 2 |
| **Quality & Tests** | `pytest` (`8.3.4`), `ruff` (`0.8.4`), `vitest` (`^2.1.8`), `@playwright/test` (`^1.49.0`) | Backend tests, Python lint, frontend unit suites, E2E specs |

---

## 10. How ATLAS Works — Step-by-Step Workflow

1. **Authenticate** via `/login` (`POST /api/v1/auth/login`) for an access JWT + rotating refresh JWT.
2. **Submit Plan JSON** on `/changes` or `/welcome` (Scenarios A–E, JSON paste, or `.json` upload up to `10 MB`).
3. **Review Assessment (`/changes/:id`)**: Inspect normalized resources, NetworkX DAG graph, SPOF candidates, blast radius, 6-category risk findings, `SEC-001`..`SEC-005` findings, and cost deltas.
4. **Analyze Trade-offs & Proof**: Optionally model alternatives (`/simulator`), run Mode A/B chaos & recovery objective checks (`/chaos`), and triage security/resilience debt (`/security`, `/resilience`).
5. **Issue Passport & Govern**: Generate an HMAC-SHA256 Passport (`/passports`), test verification/PDF export, and submit human decisions (`/governance`) or CI gate evaluations (`POST /api/v1/ci/evaluate`).

---

## 11. Terraform Plan JSON Processing Workflow

Implemented in [`TerraformPlanParser`](backend/app/services/discovery/terraform_parser.py) as recursive **JSON dictionary/list traversal** (not compiler/HCL AST parsing):

- **Input Validation**: Requires JSON output from `terraform show -json <planfile>` (`format_version`/`terraform_version` plus `resource_changes` or `planned_values`); raw `.tf` HCL is rejected. `terraform apply` is never invoked.
- **Plan Traversal & Normalization**: Walks `resource_changes` (falling back to `planned_values.root_module` when needed), normalizes actions (`create`, `update`, `delete`, `replace`, `read`, `no-op`), computes attribute-level diffs, and flags `delete`/`replace` as `is_destructive=True`.
- **Recursive Reference Extraction**: Recursively traverses `configuration.root_module` and child module calls (`_extract_configuration_dependencies`) to extract `expressions.*.references` and `depends_on` arrays into explicit resource dependencies (`{target, attribute, source}`).
- **Sensitive Value Redaction**: Applies Terraform's `before_sensitive`/`after_sensitive` boolean trees (`_apply_sensitive_mask_tree`) plus key-name pattern matching (`password`, `secret`, `token`, `private_key`, etc.), writing `"(sensitive)"` in `parsed_changes` alongside `raw_content_hmac` (`ATLAS_IDEMPOTENCY_SECRET`) and `redacted_checksum` (SHA-256).

*Deep-dive workflow details live in [`docs/TERRAFORM_WORKFLOW.md`](docs/TERRAFORM_WORKFLOW.md).*

---

## 12. NetworkX, Dependency Graph & DAG Explanation

Implemented in [`DependencyGraphEngine`](backend/app/services/graph/dependency_graph.py) (with a pure-Python fallback preserving Hopcroft-Tarjan parity):

- **Edge Semantics**: Directed edges `source -> target` mean **`source` depends on `target`**. `graph.successors(X)` yields upstream requirements of `X`, while `nx.descendants(graph.reverse(), X)` traces downstream blast radius if `X` fails or changes.
- **Explicit vs. Scoped Inferred Edges**: Prioritizes explicit Terraform references (`is_inferred: false`); applies `DEPENDENCY_RULES` (`is_inferred: true`) only where no explicit reference exists for that dependency type, narrowed by module prefix (`_narrow_candidates`) to prevent N×M edge explosion.
- **DAG Sort & Critical Paths**: Kahn's topological sort (`_compute_dag_and_critical_paths`) verifies acyclicity (`is_dag`) and finds up to `5` longest directed paths hitting critical or destructive resources cleanly without crashing on cycles.
- **Graph-Theoretic SPOF Candidates**: `nx.articulation_points(graph.to_undirected())` (or Hopcroft-Tarjan DFS) identifies **structural articulation-point SPOF candidates** whose removal would disconnect an undirected graph component—these highlight architectural bottlenecks for engineer review rather than proving guaranteed runtime failure automatically.
- **Live AWS Snapshot Topology**: `build_snapshot_graph()` (`backend/app/api/routes/infrastructure.py`) builds snapshot topology from discovered AWS attribute links (`vpc_id`, `subnet_id`, `security_group_ids`, `route_table_id`, etc.) rendered in `DependencyGraphView.tsx`.

---

## 13. Risk Analysis & Consequence Analysis

Centralized in [`backend/app/core/policy.py`](backend/app/core/policy.py) (`RiskAndGovernancePolicy`) and evaluated by [`ConsequenceAnalyzer`](backend/app/services/consequence/analyzer.py):

- **Shared Thresholds**: `CRITICAL >= 60`, `HIGH >= 30`, `MEDIUM >= 15`, `LOW >= 5`, `INFO < 5` across Consequence Engine, Passports, Governance (`>= 30` triggers `2` distinct reviewers), CI Gate, and UI badges.
- **Six Categories**: `high_availability`, `data_durability`, `security_posture`, `financial_impact`, `dependency_impact`, and `resilience_impact`—each finding persisting evidence, severity, `why_it_matters`, blast-radius context, and remediation.

---

## 14. Authentication, Authorization & RBAC

- **Password & Token Lifecycle**: `bcrypt` cost factor `12` (`>= 8` chars with uppercase, lowercase, digit on `UserCreate`/`PasswordChangeRequest`); short-lived access + rotating refresh HS256 JWTs with `jti` and `family_id` replay revocation (`RevokedToken`, `RevokedTokenFamily`).
- **Verification & Revocation Behavior**:
  - `get_current_user` (all standard protected endpoints and `POST /auth/change-password`) checks JTI revocation (`RevokedToken`), family revocation (`RevokedTokenFamily`), and user-level cutoffs (`all-sessions-*` markers via `_is_revoked_by_user_cutoff`).
  - `POST /api/v1/auth/refresh` checks user cutoffs, family revocation, and consumed JTIs for replay detection.
  - `POST /api/v1/auth/logout` intentionally bypasses `get_current_user` for idempotency (`decode_token` + `User.is_active`), revokes the access JTI/family, and supports `all_sessions=true`. *Known security caveat*: because `logout` omits prior revocation/cutoff checks on the submitted bearer token, an already-revoked non-expired token replayed with `all_sessions=true` can record a new user cutoff marker.
- **Tenant Isolation**: Tenant IDs are resolved server-side via `resolve_user_tenant_id(current_user)` across queries and creates (`404` or `403` on cross-tenant access). *Known query caveats*: `chaos.py` resolves `RecoveryObjective` via `User` join (`owner_id`) instead of `RecoveryObjective.tenant_id`, and `passports.py` queries `ChaosExperiment` by `change_request_id` without adding `ChaosExperiment.tenant_id`.
- **RBAC Matrix**:

| Role | View Tenant Modules | Submit Changes, Sims, Chaos A, Resolve Security/Debt | Governance Decisions (`approved`/`rejected`/`conditional`) | Admin Users (`/users`), Platform Settings (`/settings/platform`), AWS Connections (`/aws`), Chaos Mode B, CI Passport |
|---|---|---|---|---|
| **`admin`** | Yes | Yes | Yes (can approve any change; cannot self-approve as reviewer) | **Allowed** |
| **`engineer`** | Yes | Yes (`simulations` gated by platform setting) | Blocked (`403 Forbidden`) | Blocked (`403 Forbidden`) |
| **`reviewer`** | Yes | Security & Debt resolution | Yes (cannot self-approve own created changes) | Blocked (`403 Forbidden`) |
| **`viewer`** | Yes (read-only) | Blocked (`403 Forbidden`) | Blocked (`403 Forbidden`) | Blocked (`403 Forbidden`) |

*See [`docs/SECURITY.md`](docs/SECURITY.md) for production bootstrap, Fernet encryption, and security backlog details.*

---

## 15. Database Structure & Persistence

ATLAS defines **21 SQLAlchemy tables** in [`backend/app/models/__init__.py`](backend/app/models/__init__.py) managed across **6 Alembic migrations** (`001_initial_19_models` -> `006_aws_enc_tenant_iso`). Every edge below reflects an actual SQLAlchemy `ForeignKey` constraint in `models/__init__.py`:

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

*Migration summary (`001`–`006`): initial schema + partial unique active-revision index (`001`), `resilience_debt.accepted_at` (`002`), `infrastructure_snapshots.tenant_id` (`003`), `aws_connections` (`004`), `tenant_platform_settings` & indexes (`005`), and Fernet `external_id_encrypted` + indexed `tenant_id` across 6 tables (`006`).*

---

## 16. AWS Integration & Actual Limitations

- **Read-Only STS Design**: `POST /api/v1/aws/connections` uses Pydantic `extra="forbid"` to reject permanent IAM keys (`422`), storing IAM Role ARNs + Fernet-encrypted `external_id_encrypted` (`ATLAS_DATA_ENCRYPTION_KEY`). Production disables ambient host fallback (`ATLAS_ALLOW_AMBIENT_IAM=false`).
- **Scope**: Read-only discovery across **15 AWS resource types**, `AWS-SEC-001`..`AWS-SEC-005` posture rules, CloudWatch `LIVE`/`UNAVAILABLE` probes, AWS Pricing API EC2 lookups, and 30-day Cost Explorer billing.
- **Limitations**: Live AWS paths depend on customer IAM permissions (reporting `LIVE AWS · PARTIAL` when sub-services return `AccessDenied`), fall back cleanly to `NOT CONNECTED` / `STATIC CATALOG ESTIMATE` when unconfigured, and are tested in CI using mocked Boto3 clients. See [`docs/AWS_INTEGRATION.md`](docs/AWS_INTEGRATION.md).

---

## 17. Testing Strategy & Verified Results

All automated unit/API tests use isolated temporary databases so `data/atlas_persistent.db` remains untouched. Full details and historical suites are tracked in [`docs/TESTING.md`](docs/TESTING.md) and [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md).

| Check (Executed on `HEAD` `5753d73`) | Command | Result |
|---|---|---|
| **Backend Ruff Lint** | `cd backend; ..\.venv\Scripts\ruff.exe check app` | **Passed (`0` errors)** |
| **Backend Pytest** | `cd backend; ..\.venv\Scripts\pytest.exe -q` | **72 passed (`42.34s`, `79.90%` coverage)** |
| **Frontend TypeScript** | `cd frontend; pnpm run typecheck` | **Passed (`0` errors)** |
| **Frontend Vitest** | `cd frontend; pnpm exec vitest run` | **25 passed (`3` files)** *(Node without `jsdom`)* |
| **Frontend Production Build** | `cd frontend; pnpm run build` | **Passed (`2453` modules)** |

*(Additional suites `scripts/run_tests.py` and `frontend/tests/e2e/` (`14` specs via `scripts/run_playwright_e2e.py`) exist locally and were last reported passing on Dec 19, not re-executed on Dec 25.)*

---

## 18. CI/CD Pipeline Architecture

Three independent planes handle code checks, optional PR governance checks, and live hosting—GitHub Actions performs **zero hosting deployments**:

```mermaid
flowchart LR
    CodePush["Git Push / Pull Request"] -->|"push (main, master, develop, feature/**) or PR (main, master)"| CIWorkflow["GitHub Actions: ci.yml"]
    CodePush -->|"PR touching infra/**/*.tf, terraform/**/*.tf, **/*.tfplan.json or manual dispatch"| GateWorkflow["GitHub Actions: atlas-gate.yml"]

    subgraph CIJobs["ci.yml (Independent Parallel Jobs - One Failure Does Not Cancel the Other)"]
        BE["backend-lint-and-test (Python 3.11; Postgres 15 & Redis 7 services defined; unit tests use SQLite)"]
        FE["frontend-check (Node 20 + pnpm 9): frozen-lockfile -> typecheck -> vitest atlas.test.tsx -> build"]
    end

    CIWorkflow --> BE
    CIWorkflow --> FE

    GateWorkflow -->|"atlas_ci_gate.py (Bearer ATLAS_API_TOKEN) -> POST /api/v1/ci/evaluate"| RenderAPI["Live Render Backend API"]
    RenderAPI -->|"exit 0 (PASS / warn-only), exit 1 (BLOCK or runtime/auth/network exception), exit 2 (input file or HTTP error)"| Artifact["Artifact: atlas-passport.json"]

    CodePush -.->|"Platform Integration / Manual Deploy (Separate from GitHub Actions)"| RenderHost["Render Free: alembic upgrade head + uvicorn (--workers 1)"]
    CodePush -.->|"Platform Integration / Manual Deploy (Separate from GitHub Actions)"| CFHost["Cloudflare Pages: pnpm run build -> dist/ (atlas-87r.pages.dev)"]
```

---

## 19. GitHub Actions Workflows Explained

- **1. Continuous Integration ([`.github/workflows/ci.yml`](.github/workflows/ci.yml))**:
  - **Triggers**: `push` (`main`, `master`, `develop`, `feature/**`) and `pull_request` (`main`, `master`).
  - **Parallel Independent Jobs**: `backend-lint-and-test` (`ruff check app`, `pytest -v app/tests/unit` with `--cov-fail-under=60`) and `frontend-check` (`pnpm install --frozen-lockfile`, `pnpm run typecheck`, `pnpm exec vitest run src/tests/atlas.test.tsx`, `pnpm run build`) have **no `needs:` dependency** and run independently.
  - **CI Services vs. Current Unit Test Scope**: `ci.yml` defines `postgres:15-alpine` and `redis:7-alpine` service containers and passes their connection URLs to `pytest`, **but the current unit tests execute against isolated temporary SQLite databases created inside the tests—this is not live PostgreSQL integration testing**.
  - **Failure Behavior**: Any failing check marks that job and the workflow run unsuccessful, **without canceling the sibling job**; failed checks prevent merging into protected branches only when branch protection rules or rulesets require those status checks. *(Note: `authLifecycle.test.ts`, `settingsCreateUser.test.tsx`, ESLint, `scripts/run_tests.py`, and Playwright E2E are not executed by `ci.yml`.)*
- **2. ATLAS Governance Gate ([`.github/workflows/atlas-gate.yml`](.github/workflows/atlas-gate.yml) + [`scripts/atlas_ci_gate.py`](scripts/atlas_ci_gate.py))**:
  - **Triggers**: PRs editing `'infra/**/*.tf'`, `'terraform/**/*.tf'`, or `'**/*.tfplan.json'`, plus `workflow_dispatch`.
  - **Action & Authorization**: Authenticates with `Authorization: Bearer <ATLAS_API_TOKEN>` (pre-issued static JWT from GitHub Secrets; no refresh rotation) to `POST /api/v1/ci/evaluate` (`ci.py` validates `require_role("admin", "engineer", "reviewer")` and requires `admin` when `auto_generate_passport=true`, which is the CLI default), then uploads `atlas-passport.json`. Never executes `terraform apply`.
  - **All Script Exit Codes (`atlas_ci_gate.py`)**:
    - `0`: Verdict is `PASS` (or `--allow-warn-only` explicitly set).
    - `1`: Governance returned `BLOCK` (`gate_status != "PASS"` without `--allow-warn-only`), or an unhandled runtime/auth/network exception occurred.
    - `2`: Local `--plan` file not found, or backend `/api/v1/ci/evaluate` returned a non-`200`/`201` HTTP response.
  - **PR Merge Impact**: Blocks pull-request merges **only** if `Evaluate Infrastructure Consequences (No Apply)` is configured as a required check in GitHub branch protection / rulesets.

*Full workflow walkthrough and local dry-run instructions live in [`docs/GITHUB_ACTIONS_INTEGRATION.md`](docs/GITHUB_ACTIONS_INTEGRATION.md).*

---

## 20. Local Installation & Setup

- **Windows One-Click Setup** (Python 3.11+, Node 20+/18+, pnpm):
  ```powershell
  .\scripts\setup_windows.ps1   # Creates .venv, installs deps, copies .env, migrates & seeds local SQLite
  .\start_atlas.ps1             # Starts Backend (:8080) & Frontend (:3000)
  .\stop_atlas.ps1              # Stops both local servers
  ```
- **Local Development Only Credentials** (`http://localhost:3000/login`): `admin@atlas.local` / `Admin12345!` and `engineer@atlas.local` / `Engineer12345!`. *(Production PostgreSQL does NOT seed these demo accounts.)*
- **Manual Dev / Docker Compose**: Backend `:8080` + Vite `:3000` (`VITE_API_URL=''` proxy) or `docker compose up --build` (Backend `:8000`, Frontend `:3000`, `postgres:15-alpine`, `redis:7-alpine`, Prometheus, Grafana; note the Compose `worker` container runs a stubbed Celery task while API routes run synchronously). Complete step-by-step instructions are in [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

---

## 21. Environment Variable Configuration

Validated at startup by [`backend/app/core/config.py`](backend/app/core/config.py) (never commit `.env` or secret files):

| Variable | Local Dev Default | Production Rule (`ENVIRONMENT=production`) |
|---|---|---|
| `ENVIRONMENT` / `DEBUG` | `development` / `False` | `production` / `false` (`DEBUG=True` fails startup) |
| `SECRET_KEY` | Dev default key | Required, >= 32 chars, distinct from all other keys |
| `ATLAS_IDEMPOTENCY_SECRET` | Dev default key | Required, >= 32 chars, distinct from all other keys |
| `ATLAS_PASSPORT_SECRET_KEY` | Dev default key | Required, >= 32 chars, distinct from all other keys |
| `ATLAS_DATA_ENCRYPTION_KEY` | Dev Fernet fallback | Required valid 32-byte Fernet key, distinct from all other keys |
| `DATABASE_URL` / `DATABASE_SYNC_URL` | `sqlite+aiosqlite` (`data/atlas_persistent.db`) | PostgreSQL/Neon URL (`asyncpg` + TLS normalized; `psycopg2` for Alembic) |
| `CORS_ORIGINS` | Localhost dev ports CSV | Explicit frontend origin CSV (e.g. `https://atlas-87r.pages.dev`); `*` rejected |
| `ATLAS_ALLOW_AMBIENT_IAM` / `ATLAS_METRICS_TOKEN` | `False` / `None` | Keep ambient IAM `false`; optional `/metrics` bearer/`X-Metrics-Token` |
| `ATLAS_BOOTSTRAP_ADMIN_EMAIL` / `_PASSWORD_HASH` | Unset (`None`) | Temporary cost-12 bcrypt pair for zero-user bootstrap; remove after setup |
| `VITE_API_URL` | Empty (Vite `/api` proxy) | Render API origin on Cloudflare Pages (`https://atlas-api-dqfn.onrender.com`) |

---

## 22. Production Deployment Architecture

Hosted on free-tier hosting (full runbook & [`docker-compose.prod.yml`](docker-compose.prod.yml) details in [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)):

- **Frontend (Cloudflare Pages)**: Builds `frontend/` (`pnpm run build` -> `dist/`) with `VITE_API_URL` pointing to Render.
- **Backend (Render Free Web Service)**: Non-root [`backend/Dockerfile`](backend/Dockerfile) runs `alembic -c alembic.ini upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1` (`ENVIRONMENT=production` disables Swagger/ReDoc/OpenAPI JSON).
- **Database (Neon PostgreSQL)**: Serverless PostgreSQL over TLS (`asyncpg` SSL enabled automatically for `?sslmode=require` or `*.neon.tech` hosts).
- **One-Time Admin Bootstrap**: Provisioned on empty DBs via `python -m app.cli.bootstrap_admin --hash-only` + temporary env vars serialized under PostgreSQL advisory lock `728391045`.

---

## 23. Verified Live Application & API Links

Verified live via read-only HTTP `GET` checks on December 25, 2026:

- **Frontend Web App**: [`https://atlas-87r.pages.dev`](https://atlas-87r.pages.dev) (`HTTP 200 OK`, Cloudflare Pages)
- **Backend Health Check**: [`https://atlas-api-dqfn.onrender.com/api/v1/health`](https://atlas-api-dqfn.onrender.com/api/v1/health) (`HTTP 200 OK`, `{"status": "healthy", "version": "1.0.0", "environment": "production", "services": {"database": {"status": "healthy"}}}`)

> **Render Free Cold Start**: Idle backend instances sleep and can take ~30–40 seconds on initial wake (`34s` observed during verification).

---

## 24. API Documentation & Health-Check Endpoints

| Endpoint | Local Dev | Production Behavior | Access Control |
|---|---|---|---|
| `GET /api/v1/health` | `http://127.0.0.1:8080/api/v1/health` | Active (`SELECT 1` DB check) | Public |
| `GET /api/v1/health/live` / `/ready` | `.../live`, `.../ready` | Active (`200` / `503`) | Public |
| `GET /api/docs` / `/api/redoc` | Swagger & ReDoc UI | **Disabled (`None`) in production** | Public in dev only |
| `GET /metrics` | Prometheus exposition | Active (strictly gated) | **Admin JWT or `ATLAS_METRICS_TOKEN`** in prod |

---

## 25. Project Folder Structure

```text
ATLAS/
├── .github/workflows/           # ci.yml (CI checks) & atlas-gate.yml (PR consequence gate)
├── backend/
│   ├── alembic.ini              # Alembic migration config
│   ├── Dockerfile               # Non-root Python 3.11 image: alembic upgrade head + 1 uvicorn worker
│   ├── pyproject.toml           # Ruff, Pytest (--cov-fail-under=60), mypy configuration
│   ├── requirements.txt         # Pinned backend Python 3.11 dependencies
│   ├── migrations/versions/     # 6 sequential migrations (001_initial_19_models -> 006_aws_enc_tenant_iso)
│   └── app/
│       ├── main.py              # FastAPI factory, CORS, CSP/HSTS headers, rate limits, /metrics
│       ├── api/routes/          # 19 REST routers
│       ├── cli/                 # Advisory-locked production Admin bootstrap CLI (bootstrap_admin.py)
│       ├── core/                # config, database, encryption (Fernet), policy, rate_limit, security
│       ├── models/              # 21 SQLAlchemy ORM models & enums
│       ├── schemas/             # Pydantic v2 schemas
│       ├── services/            # aws, discovery, graph, consequence, simulation, chaos, cost, passport, governance
│       ├── workers/             # Celery config & stubbed tasks.py (sync execution active)
│       └── tests/unit/          # 13 Pytest unit & security modules (72 tests)
├── frontend/
│   ├── Dockerfile               # Vite build -> Nginx container
│   ├── vite.config.ts           # Vite build + dev proxy (/api -> 127.0.0.1:8080)
│   ├── playwright.config.ts     # Isolated E2E config (ports 3005 / 8085)
│   ├── src/                     # App, ErrorBoundary, MainLayout, 14 pages, api.ts, store.ts, 3 Vitest specs
│   └── tests/e2e/               # 14 Playwright specs
├── docs/                        # Detailed architecture, API, AWS, beginner, deployment, security & test docs
├── monitoring/prometheus/       # Container Prometheus scrape config
├── scripts/                     # Setup scripts, atlas_ci_gate.py, demo seed, unittest & E2E runners
├── docker-compose.yml           # Local stack (Postgres 15, Redis 7, Backend:8000, Worker, Frontend:3000, Grafana)
├── docker-compose.prod.yml      # Internal DB/Redis isolated production Compose template
├── .env.example                 # Placeholder env template (no secrets)
├── CHANGELOG.md                 # Project release changelog
└── README.md                    # Project overview
```

---

## 26. Security Considerations

- Separate secrets enforced in production for JWT signing, plan HMAC idempotency, Passport HMAC signing, and Fernet AWS External ID encryption (`backend/app/core/config.py`, `encryption.py`).
- Security headers (`Content-Security-Policy`, `HSTS` over prod HTTPS, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`), Redis/in-memory rate limiting (`RateLimiter`), `(sensitive)` redaction in `parsed_changes`, target-allowlisted chaos runs, and fail-closed AWS key rejection (`extra="forbid"`).
- Known open hardening items (pre-cutoff token replay on `/auth/logout` `all_sessions=true`, `RecoveryObjective` owner join in `chaos.py`, unredacted `terraform_plan` column storage alongside `parsed_changes`, AWS SDK error formatting) are documented explicitly in [`docs/SECURITY.md`](docs/SECURITY.md).

---

## 27. Known Limitations & External Dependencies

1. **Free-Tier Operational Limits**: Render Free cold starts (~30–40s); Redis/Celery workers are optional/omitted on the free tier (`RateLimiter` uses bounded in-memory counters; `workers/tasks.py` is stubbed).
2. **Modeled vs. Live Cloud**: `Scenario Simulator`, `Cost Intelligence` (by default), and `Chaos Mode A` rely on deterministic mathematical/static-catalog models; `Chaos Mode B` requires local Docker; live AWS discovery/billing/CloudWatch require customer IAM permissions.
3. **CI Coverage Gap**: `ci.yml` runs `ruff`, unit Pytest (`72` SQLite-backed tests), `tsc`, `src/tests/atlas.test.tsx`, and `vite build`; remaining Vitest specs (`authLifecycle.test.ts`, `settingsCreateUser.test.tsx`), ESLint v9 flat config, real PostgreSQL migration integration tests, and Playwright E2E run manually/locally.
4. **Placeholder Directories & Code Backlog**: `infra/terraform/` contains empty placeholder directories only; UI pages beyond `SettingsPage.tsx` still pass raw `err?.response?.data?.detail` (caught safely by `ErrorBoundary`), `CostPage` `cost-changes-error` has Tailwind `flex` overriding `hidden`, and `POST /changes/upload` schema validation can return HTTP `500`.

---

## 28. Documentation Index

| Document | Topic |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Layered system diagram, pipeline, and 21-table ER model |
| [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md) | REST endpoints, auth headers, `/metrics` & prod Swagger rules |
| [`docs/BEGINNER_GUIDE.md`](docs/BEGINNER_GUIDE.md) | Module glossary, 9-step Guided Demo walkthrough & troubleshooting |
| [`docs/DEMO_SCENARIOS.md`](docs/DEMO_SCENARIOS.md) | Built-in Terraform Scenarios A–E details |
| [`docs/TERRAFORM_WORKFLOW.md`](docs/TERRAFORM_WORKFLOW.md) | End-to-end `terraform show -json` ingestion & governance workflow |
| [`docs/AWS_INTEGRATION.md`](docs/AWS_INTEGRATION.md) | Read-only STS AssumeRole setup, 15 resource types & IAM permissions |
| [`docs/GITHUB_ACTIONS_INTEGRATION.md`](docs/GITHUB_ACTIONS_INTEGRATION.md) | Complete guide to `ci.yml`, `atlas-gate.yml`, exit codes & hosting separation |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Render + Neon PostgreSQL + Cloudflare Pages + Docker Compose guide |
| [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) | Local Windows/cross-platform setup, ports, linters & tests |
| [`docs/SECURITY.md`](docs/SECURITY.md) | RBAC, token revocation, Fernet encryption, Passport HMAC & open items |
| [`docs/TESTING.md`](docs/TESTING.md) | Testing pyramid, isolated databases & CI vs. local scope |
| [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md) | December 25 executed checks & December 19 isolated E2E archive |
| [`docs/ATLAS_MODULE_STATUS.md`](docs/ATLAS_MODULE_STATUS.md) | Module implementation & verification status matrix |
| [`docs/ATLAS_AUDIT_REPORT.md`](docs/ATLAS_AUDIT_REPORT.md) | Historical December 18 pre-upgrade baseline audit |
| [`CHANGELOG.md`](CHANGELOG.md) | Project release changelog (synced summary in [`docs/CHANGELOG.md`](docs/CHANGELOG.md)) |

---

## 29. Future Scope (Not Yet Implemented)

- **CI/CD Hardening**: Run all Vitest files in `ci.yml`, add ESLint v9 flat config, test Alembic upgrades against CI PostgreSQL 15, add automated post-deploy health smoke checks, and replace raw error rendering across remaining SPA pages.
- **Async Background Workers**: Implement SQLAlchemy-backed async job processing in `backend/app/workers/tasks.py`.
- **Plan Format & Telemetry Expansion**: Support HCL / multi-cloud plans beyond `terraform show -json`, populate `cost_observations` historical telemetry, and fix remaining security/query edge cases tracked in [`docs/SECURITY.md`](docs/SECURITY.md).
- **OSS Repository Files**: Add root `LICENSE`, `CONTRIBUTING.md`, and pull request templates alongside GitHub branch rulesets.
