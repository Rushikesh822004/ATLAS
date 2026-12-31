# ATLAS Beginner Guide

**Tagline:** *"Know the consequences before you change the cloud."*

Welcome to **ATLAS** (Autonomous Cloud Consequence Intelligence & Resilience Engineering System). This guide explains how ATLAS works in plain English alongside exact, source-verified details so beginners and reviewers can set up, understand, and explore every part of the platform safely.

---

## Table of Contents

- [1. Project Introduction and Problem Statement](#1-project-introduction-and-problem-statement)
- [2. Why ATLAS Was Developed](#2-why-atlas-was-developed)
- [3. Key Features](#3-key-features)
- [4. Technology Stack and Why Each Technology Is Used](#4-technology-stack-and-why-each-technology-is-used)
- [5. Architecture Overview with Mermaid Diagram](#5-architecture-overview-with-mermaid-diagram)
- [6. Complete Explanation of All 12 Modules](#6-complete-explanation-of-all-12-modules)
- [7. End-to-End Project Workflow](#7-end-to-end-project-workflow)
- [8. Terraform Plan JSON Explanation](#8-terraform-plan-json-explanation)
- [9. Dependency Graph, NetworkX and DAG](#9-dependency-graph-networkx-and-dag)
- [10. Risk Analysis and Governance](#10-risk-analysis-and-governance)
- [11. Database Overview](#11-database-overview)
- [12. Authentication and RBAC](#12-authentication-and-rbac)
- [13. Local Installation Prerequisites](#13-local-installation-prerequisites)
- [14. Step-by-Step Windows Setup](#14-step-by-step-windows-setup)
- [15. Environment Configuration](#15-environment-configuration)
- [16. Starting and Stopping the Application](#16-starting-and-stopping-the-application)
- [17. Login and User Roles](#17-login-and-user-roles)
- [18. Complete Guided Demo](#18-complete-guided-demo)
- [19. Docker and Optional AWS Integration](#19-docker-and-optional-aws-integration)
- [20. Production Deployment Overview](#20-production-deployment-overview)
- [21. Troubleshooting](#21-troubleshooting)
- [22. Frequently Asked Questions](#22-frequently-asked-questions)

---

## 1. Project Introduction and Problem Statement

When teams manage cloud servers, databases, firewalls, and networks using **Infrastructure as Code (IaC)** tools like Terraform, changing a single configuration line can cause unintended damage:

- Deleting or replacing one database or VPC can silently knock downstream web applications offline (**Blast Radius** / **Single Point of Failure**).
- Opening a firewall port (`0.0.0.0/0`) or using wildcard IAM permissions (`*`) can expose sensitive resources to the internet (**Security Posture**).
- Upgrading compute tiers or storage volumes can double a monthly bill before anyone approves the spend (**Cost Intelligence**).
- Informal team reviews rarely tie human sign-off to an exact, tamper-evident snapshot of the analyzed risk (**Governance**).

**What ATLAS Does:** ATLAS analyzes **Terraform Plan JSON** (`terraform show -json`) *before* deployment. It never executes `terraform apply` and never modifies live cloud resources.

---

## 2. Why ATLAS Was Developed

Most cloud teams discover architecture or cost mistakes either during production outages or via security scanners after resources are already deployed. ATLAS was designed to bridge pre-deployment engineering checks and organizational accountability into one cohesive workspace:

1. **Catch Consequences Before Apply**: Turn dry JSON resource diffs into clear graphs, consequence scores, cost estimates, and security checks before cloud mutations happen.
2. **Teach Cloud Resilience Safely**: Built-in **Scenarios A–E** let students, junior engineers, and reviewers practice real architectural trade-offs with **zero AWS credentials** and **zero Terraform CLI installation**.
3. **Preserve Honest Boundaries**: Rather than hiding simulations behind vague labels, ATLAS explicitly distinguishes **live database records**, **static catalog cost estimates**, **simulated chaos/what-if models**, and **optional live AWS telemetry**.

---

## 3. Key Features

### Honest Feature Classification Matrix

| Category | Capability | Honest Execution Scope |
|---|---|---|
| **Implemented & Core** | Terraform Plan JSON traversal, `(sensitive)` masking & Scenarios A–E | Reads JSON from `terraform show -json` (does not parse raw `.tf` HCL). |
| **Implemented & Core** | NetworkX dependency graph, Kahn DAG sort & SPOF candidates | Uses explicit Terraform references first, then scoped architectural patterns (`is_inferred=true`). |
| **Implemented & Core** | Deterministic 6-category risk engine (`SEC-001`..`SEC-005`) & Resilience Debt | Persists findings, evidence, and remediations in PostgreSQL/SQLite. |
| **Implemented & Core** | Consequence Passports & RBAC Governance Gate | Canonical JSON sealed with SHA-256 + server HMAC-SHA256, PDF 1.4 export, 1-vs-2 reviewer sign-off. |
| **Implemented (Simulated / Static Default)** | Scenario Simulator & Cost Intelligence | Simulator uses static rates + heuristic availability math; Cost uses a static US-East-1 reference catalog (`2024-11-15`, `730 hr/mo`) by default. |
| **Implemented (Mode A Simulated / Mode B Local Docker)** | Chaos Laboratory & Recovery Proof | Mode A calculates modeled MTTD/MTTR metrics; Mode B runs isolated `--network none` `alpine:latest` containers (requires local Docker Desktop). |
| **Optional (Requires AWS Credentials)** | Live Read-Only AWS Discovery, Billing & CloudWatch | Requires read-only IAM Role ARN (`sts:AssumeRole`); displays `NOT CONNECTED` / `UNAVAILABLE` when unconfigured. |
| **Optional (`atlas-gate.yml`)** | GitHub Actions Pre-Merge Governance Gate | Submits plans to `POST /api/v1/ci/evaluate` when secrets (`ATLAS_API_URL`, `ATLAS_API_TOKEN`) are configured. |
| **Stubbed / Planned** | Celery Background Task Queue (`backend/app/workers/`) | Worker skeleton exists for future async jobs; core analysis runs synchronously in API requests today. |

---

## 4. Technology Stack and Why Each Technology Is Used

### Frontend (`frontend/`)
- **React 18 & TypeScript**: Builds modular screens (`14` pages) with strict compile-time checking (`tsc --noEmit`).
- **Vite**: Fast local development server on port `3000` (with `/api` proxy to `127.0.0.1:8080`) and optimized static production bundle (`dist/`).
- **Tailwind CSS**: Utility-first dark UI styling (`bg-gray-950` surface, responsive grids, status badges).
- **TanStack React Query & Axios**: Handles server data caching (`30s` stale time) and automatic JWT Bearer injection + single-flight `401` refresh rotation.
- **Zustand**: Minimal client session state (`atlas-auth` tracks authentication status cleanly while raw tokens stay in `localStorage`).
- **React Flow & Recharts**: Visualizes interactive dependency topologies and cost/risk charts.

### Backend & Persistence (`backend/`)
- **Python 3.11+ & FastAPI (`0.115.5`)**: Async REST API with automatic Pydantic v2 validation and dev Swagger docs (`/api/docs`).
- **SQLAlchemy 2.x (Async) & Alembic (`1.14.0`)**: Object-Relational Mapping across `21` database tables with `6` versioned schema migrations (`001`–`006`).
- **PostgreSQL (`asyncpg` / `psycopg2`) & SQLite (`aiosqlite`)**: Local development uses SQLite WAL (`data/atlas_persistent.db`) with zero database install; production connects to **Neon PostgreSQL** over TLS.
- **NetworkX (`3.4.2`)**: Builds directed dependency graphs, computes blast radius, checks DAG acyclicity, and detects articulation-point SPOF candidates.
- **Cryptography (`44.0.0`), `bcrypt` (`4.0.1`), `python-jose`, Python stdlib `hmac` & `hashlib`**: Password hashing (cost `12`), HS256 JWTs, Fernet encryption for AWS External IDs, and HMAC Passport signing.
- **Boto3 (`1.35.80`) & Redis (`5.2.1`)**: Optional read-only AWS integration (`STS AssumeRole`) and optional distributed rate-limit store (with built-in bounded in-memory fallback).

---

## 5. Architecture Overview with Mermaid Diagram

### Runtime System View (How Browsers, Hosting & APIs Connect)

```mermaid
flowchart TB
    Browser["User Browser"] -->|HTTPS| Frontend["Frontend Web App: Cloudflare Pages (React 18 + Vite)"]
    Frontend -->|"REST JSON /api/v1/* (Bearer JWT)"| API["Backend API: Render Free (FastAPI + 1 Uvicorn Worker)"]
    Gate["Optional CI CLI (atlas-gate.yml)"] -->|"POST /api/v1/ci/evaluate (ATLAS_API_TOKEN)"| API
    API -->|"SQLAlchemy 2 Async + TLS"| DB[("Neon PostgreSQL (Prod) / SQLite WAL (Local Dev)")]
    API -.->|"Optional Read-Only STS AssumeRole"| AWS["Customer AWS Account"]
    API -.->|"Mode B Only (Local Host)"| Docker["Local Docker Alpine Container"]
```

### Internal Code Flow (`frontend/src/` → `backend/app/`)

```mermaid
flowchart LR
    Pages["React Pages (14 Screens)"] --> APIClient["Axios API Client (services/api.ts)"]
    APIClient -->|"/api/v1/*"| Routes["FastAPI Routes (19 Routers)"]
    Routes --> Schemas["Pydantic Schemas (Validation)"]
    Routes --> Services["Domain Services (Parser, Graph, Consequence, Cost, Sim, Chaos, Passport, Gov)"]
    Services --> Core["Core Config, Security, Policy & Encryption"]
    Services --> Models["SQLAlchemy ORM (21 Tables)"]
    Models --> DB[("SQLite WAL / PostgreSQL")]
```

---

## 6. Complete Explanation of All 12 Modules

The left sidebar in [`MainLayout.tsx`](../frontend/src/layouts/MainLayout.tsx) organizes ATLAS's **12 domain modules** and guided workflows across these screens:

| # | UI Navigation / Module | Route | What It Does & Backend Service Domain | Data / Modeling Basis |
|---|---|---|---|---|
| 01 | **Change Intelligence** *(Discovery Engine)* | `/changes` | Reads `terraform show -json`, masks secrets as `"(sensitive)"`, normalizes resource actions, and saves `ChangeRequest` rows (`terraform_parser.py`). | Deterministic JSON traversal |
| 02 | **Change Intelligence** *(Dependency Graph)* | `/changes/:id`, `/infrastructure` | Builds directed dependency maps (`source -> target`), highlights Blast Radius & SPOF candidates (`dependency_graph.py`). | NetworkX + labeled fallback rules |
| 03 | **Change Intelligence** *(Consequence Engine)* | `/changes/:id` | Scores risks across 6 categories (`high_availability`, `data_durability`, `security_posture`, `financial_impact`, `dependency_impact`, `resilience_impact`) (`analyzer.py`). | Deterministic rules & `core/policy.py` |
| 04 | **Scenario Simulator** *(Counterfactual Simulator)* | `/simulator` | Compares baseline vs. alternative instance types, counts, and Multi-AZ availability (`simulator.py`). | **Simulated** (static catalog + heuristic) |
| 05 | **Chaos Laboratory** | `/chaos` | Tests failure hypotheses via **Mode A** deterministic simulation or **Mode B** isolated local Docker `alpine:latest` containers (`chaos_engine.py`). | **Mode A Simulated** / **Mode B Local Docker** |
| 06 | **Chaos Laboratory** *(Recovery Proof Engine)* | `/chaos` | Evaluates MTTD, MTTR, availability %, and RTO/RPO pass/fail objectives (`proof_engine.py`), plus optional CloudWatch telemetry checks. | Mode A/B metrics + optional CloudWatch |
| 07 | **Resilience Debt** | `/resilience` | Tracks architectural weaknesses across `open -> in_progress -> resolved / accepted_risk` with audit logs (`resilience.py`). | Live tenant DB records |
| 08 | **Cost Intelligence** | `/cost` | Projects BEFORE/AFTER monthly (`730 hr/mo`) & hourly costs across AWS regions and flags cost anomalies (`cost_engine.py`). | **Static Catalog (`2024-11-15`)** + optional AWS Billing |
| 09 | **Security** | `/security` | Flags Terraform misconfigurations (`SEC-001`..`SEC-005`) and optional AWS live issues (`AWS-SEC-001`..`005`) (`security.py`). | Deterministic security rules |
| 10 | **Overview** & **Infrastructure** *(Infrastructure Memory)* | `/dashboard`, `/infrastructure` | Displays tenant KPIs, snapshot inventories, historical plan comparisons, audit trail (`/memory/*`), and AWS STS connections. | Live DB + optional read-only AWS scan |
| 11 | **Passports** | `/passports` | Seals resources, risk findings, cost delta, and governance state into canonical JSON + SHA-256 + HMAC-SHA256 + PDF 1.4 (`passport_generator.py`). | Server-side HMAC cryptographic seal |
| 12 | **Governance** | `/governance` | Enforces human review quota (`1` reviewer `< 30` risk; `2` distinct reviewers `>= 30` or High/Critical risk + zero unresolved Critical/High security findings). | Server-enforced RBAC rules |

*(Sidebar also includes **Guided Demo** (`/welcome`) and Admin-only **Admin & Settings** (`/settings`) for tenant user/role CRUD and platform defaults.)*

---

## 7. End-to-End Project Workflow

1. **Submit**: Pick a Scenario A–E, upload a `.json` file (`MAX_UPLOAD_SIZE_MB=10`), or paste JSON at `/changes` → sends `POST /api/v1/changes/` (or `/changes/upload`).
2. **Parse & Redact**: `TerraformPlanParser` validates `format_version`/`terraform_version`, masks sensitive values in `parsed_changes`, extracts explicit configuration references, and computes SHA-256/HMAC digests.
3. **Graph & Consequence Pipeline**: `ConsequenceAnalyzer` calls `DependencyGraphEngine` and `CostIntelligenceEngine`, writes `ChangeAssessment`, `RiskFinding`, `SecurityFinding`, and `ResilienceDebt` rows to the database, and returns the analyzed change to `/changes/:id`.
4. **Simulate & Test**: Optionally open `/simulator` or `/chaos` to compare Multi-AZ upgrades or verify RTO/RPO resilience objectives against persisted changes.
5. **Seal Passport**: Generate a signed **Cloud Consequence Passport** on `/changes/:id` or `/passports`, test tamper verification (`/verify-tamper`), or download the synchronized PDF-1.4 artifact.
6. **Approve**: Reviewers open `/governance` (or CI runs `/api/v1/ci/evaluate`) to verify eligibility and submit `approved`, `rejected`, or `conditional` decisions persisted in `approval_records`.

---

## 8. Terraform Plan JSON Explanation

### What It Is & Why ATLAS Uses It
A **Terraform Plan JSON** file is the machine-readable output created by running:
```bash
terraform plan -out=tfplan.binary
terraform show -json tfplan.binary > tfplan.json
```
- **Why JSON instead of raw `.tf` files?** Raw `.tf` HCL files show what you wrote, whereas `terraform show -json` resolves variables, module calls, and exact **before/after** resource diffs computed by Terraform. Note: ATLAS validates and traverses JSON structures directly (it does **not** invoke Terraform CLI or `terraform apply`, and raw `.tf` HCL is rejected).

### Practical Example (From [`scripts/sample_terraform_plan.json`](../scripts/sample_terraform_plan.json))
Look at how ATLAS reads two blocks in a plan:
```json
{
  "address": "aws_security_group.frontend_sg",
  "type": "aws_security_group",
  "change": {
    "actions": ["update"],
    "before": { "ingress": [{ "from_port": 443, "cidr_blocks": ["10.0.0.0/16"] }] },
    "after":  { "ingress": [{ "from_port": 80,  "cidr_blocks": ["0.0.0.0/0"] }] }
  }
}
```
1. `actions: ["update"]` marks the security group as modified (while `["delete", "create"]` becomes `replace` and sets `is_destructive: true`).
2. `0.0.0.0/0` in `after.ingress` triggers Security rules when sensitive ports (`22`, `3389`, `5432`, etc.) or public exposure checks match.
3. Sensitive blocks marked in `before_sensitive` / `after_sensitive` (or keys like `password`, `secret`, `token`, `private_key`) are replaced recursively with `"(sensitive)"` inside `parsed_changes`.

---

## 9. Dependency Graph, NetworkX and DAG

### Key Concepts Explained Simply
- **Directed Graph (`DiGraph`)**: A network of nodes (cloud resources) connected by directional arrows. In ATLAS (`backend/app/services/graph/dependency_graph.py`), every edge **`source -> target`** strictly means **`source` depends on `target`**.
  - *Example*: `aws_instance.api_node -> aws_subnet.public_a -> aws_vpc.main` means `api_node` depends on `public_a`, which depends on `main`.
- **DAG (Directed Acyclic Graph)**: A directed graph with **no circular loops**. ATLAS runs **Kahn's topological sort** (`_compute_dag_and_critical_paths`) to verify acyclicity (`is_dag`) and extract up to `5` critical dependency paths.
- **Blast Radius**: By reversing graph edges (`nx.descendants(graph.reverse(), X)`), ATLAS finds every resource downstream that breaks if resource `X` is deleted or replaced.
  - *Practical example*: Deleting `aws_vpc.main` puts `aws_subnet.public_a`, `aws_instance.api_node`, and `aws_rds_instance.primary_db` inside its blast radius.
- **Articulation Points (Graph-Theoretic SPOF Candidates)**: Using `nx.articulation_points` on the undirected graph (or a pure-Python Hopcroft-Tarjan fallback), ATLAS flags nodes whose removal would split a connected graph component apart. *Important:* These are **graph-theoretic SPOF candidates** to review architecturally—not automatically proven runtime failures.
- **Explicit vs. Inferred Edges**: Solid links (`is_inferred: false`) come directly from Terraform `configuration.root_module` expressions or `depends_on`. Dashed links (`is_inferred: true`) use scoped AWS architectural patterns (`DEPENDENCY_RULES`) **only** when explicit references are missing.

---

## 10. Risk Analysis and Governance

- **Centralized Policy (`backend/app/core/policy.py`)**: Every risk score uses one authoritative threshold table shared by the backend Consequence Engine, Passports, Governance Gate, CI Gate, and UI badges:

| Risk Level | Score Range | Approval Requirement |
|---|---|---|
| `CRITICAL` | `>= 60` | **2 distinct reviewers** + Issued Passport + 0 Critical/High open Security Findings |
| `HIGH` | `30 – 59` | **2 distinct reviewers** + Issued Passport + 0 Critical/High open Security Findings |
| `MEDIUM` | `15 – 29` | **1 reviewer** + Issued Passport |
| `LOW` | `5 – 14` | **1 reviewer** + Issued Passport |
| `INFO` | `< 5` | **1 reviewer** + Issued Passport |

- **Cloud Consequence Passport**: A structured JSON report summarizing changed resources, findings, cost impact, recovery proof, and governance status, sealed with **SHA-256** content hashing and a server-side **HMAC-SHA256** signature (`ATLAS_PASSPORT_SECRET_KEY`). Clicking **Test Tamper Detection** on `/passports` alters a copy of the payload to prove tampered reports fail verification (`ISSUED != DEPLOYED`).
- **Governance Approval Gate (`/governance`)**: Prevents `viewer` or self-reviewing `reviewer` accounts from passing risky changes silently. Approving a `>= 30` risk change requires **two distinct** human reviewers (`admin` or `reviewer`).

---

## 11. Database Overview

- **Why Two Engines?** SQLite (`data/atlas_persistent.db`) requires zero external database installation for beginners on Windows, while **Neon PostgreSQL** provides multi-user cloud persistence in production—both managed through **SQLAlchemy 2.x** async sessions and **Alembic** migrations.
- **Schema Scope**: `21` ORM tables (`users`, `revoked_tokens`, `revoked_token_families`, `aws_connections`, `tenant_platform_settings`, `infrastructure_snapshots`, `infrastructure_resources`, `resource_relationships`, `cost_observations`, `change_requests`, `change_assessments`, `risk_findings`, `simulation_scenarios`, `chaos_experiments`, `recovery_objectives`, `recovery_evidence`, `resilience_debt`, `security_findings`, `consequence_passports`, `approval_records`, `audit_events`) across **6 sequential Alembic revisions** (`001_initial_19_models` through `006_aws_enc_tenant_iso`).
- *See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the complete 21-table ER diagram.*

---

## 12. Authentication and RBAC

- **Authentication**: Passwords are hashed using `bcrypt` (cost factor `12`). Login (`POST /api/v1/auth/login`) returns a short-lived **access JWT** (`60` min default) and a rotating **refresh JWT** (`7` days default) tracked by `jti` and `family_id` (`RevokedToken` & `RevokedTokenFamily`). Reusing an old refresh token triggers replay detection and revokes the whole session family.
- **RBAC (Role-Based Access Control)**: Every API route checks the user's database role (`require_role(...)` on the backend—not just hiding UI buttons!):
  - **Admin (`admin`)**: Full tenant access, user creation/role updates (`/users/*`), platform settings, AWS connections (`/aws/*`), Chaos Mode B, CI Passport issuance, and governance approvals.
  - **Engineer (`engineer`)**: Submit Terraform plans, inspect graphs/findings/costs, resolve security findings, update resilience debt, run simulations (when enabled) and Chaos Mode A; receives `403 Forbidden` on `/settings` APIs and Admin actions.
  - **Reviewer (`reviewer`)**: Review and approve/reject Governance requests (cannot approve their own created changes) and resolve security/debt items; blocked from Admin APIs.
  - **Viewer (`viewer`)**: Read-only viewing across modules; receives `403 Forbidden` on write mutations.

---

## 13. Local Installation Prerequisites

Before running ATLAS locally on Windows:
1. **Python `3.11+`**: Download from python.org (ensure `Add python.exe to PATH` is checked).
2. **Node.js `20.x` (or `18+`)**: Download LTS from nodejs.org.
3. **`pnpm` (`9.x`)**: Installed globally via `npm install -g pnpm` (the Windows setup script attempts this automatically if `pnpm` is missing).
4. **Docker Desktop** *(Optional)*: Needed only if you run **Docker Compose** or **Chaos Mode B** local sandbox containers.

---

## 14. Step-by-Step Windows Setup

Verified directly against [`scripts/setup_windows.ps1`](../scripts/setup_windows.ps1):

1. Open **PowerShell** in the project root (`d:\ATLAS`).
2. Run the automated setup script:
   ```powershell
   .\scripts\setup_windows.ps1
   ```
   What this script actually does in order:
   - Verifies `python`, `node`, and `pnpm` (`npm install -g pnpm` if absent).
   - Creates `.venv` (reused if already present) and installs `backend\requirements.txt`.
   - Runs `pnpm install` inside `frontend\` if `frontend\node_modules` is missing.
   - Copies `.env.example` to `.env` **only if `.env` does not already exist**.
   - Runs `alembic upgrade head` inside `backend\` to migrate `data\atlas_persistent.db` cleanly to revision `006_aws_enc_tenant_iso`.
   - Seeds demo users (`admin@atlas.local`, `engineer@atlas.local`), sample snapshot, analyzed change, and Passport via `scripts\seed_demo_data.py` **only if `data\atlas_persistent.db` does not exist or is `< 32 KB`**.

---

## 15. Environment Configuration

Settings are loaded from `.env` via [`backend/app/core/config.py`](../backend/app/core/config.py). Never commit `.env` or share secrets.

| Variable | Local Default | Production Rule (`ENVIRONMENT=production`) |
|---|---|---|
| `ENVIRONMENT` / `DEBUG` | `development` / `False` | Must set `production` and `DEBUG=false`. |
| `SECRET_KEY` | Dev default JWT HMAC key | Required, >= 32 chars, no dev default, distinct from all other keys. |
| `ATLAS_IDEMPOTENCY_SECRET` | Dev default plan HMAC key | Required, >= 32 chars, distinct from all other keys. |
| `ATLAS_PASSPORT_SECRET_KEY` | Falls back to dev Passport key | Required, >= 32 chars, distinct from all other keys. |
| `ATLAS_DATA_ENCRYPTION_KEY` | Dev Fernet fallback | Required valid 32-byte base64 Fernet key (encrypts AWS External IDs). |
| `DATABASE_URL` | `sqlite+aiosqlite:///.../data/atlas_persistent.db` | Neon/PostgreSQL URL (auto-normalized to `asyncpg` + TLS). |
| `CORS_ORIGINS` | Localhost dev ports (`:3000`, `:5173`, etc.) | Explicit frontend origins CSV (wildcard `*` rejected). |
| `VITE_API_URL` | Empty (`''` uses Vite `/api` proxy -> `:8080`) | Backend API URL (e.g. `https://atlas-api-dqfn.onrender.com`). |

---

## 16. Starting and Stopping the Application

### Start ATLAS (Verified against [`start_atlas.bat`](../start_atlas.bat) & [`start_atlas.ps1`](../start_atlas.ps1))
Double-click **`start_atlas.bat`** in `d:\ATLAS`, or run in PowerShell:
```powershell
.\start_atlas.ps1
```
- Starts FastAPI backend via `.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080`.
- Polls `http://127.0.0.1:8080/api/v1/health` until ready.
- Starts Vite dev server (`pnpm run dev`) on `http://localhost:3000`.
- Open **[http://localhost:3000/welcome](http://localhost:3000/welcome)** (API Swagger Docs in dev: `http://127.0.0.1:8080/api/docs`).

### Stop ATLAS (Verified against [`stop_atlas.ps1`](../stop_atlas.ps1))
```powershell
.\stop_atlas.ps1
```
Cleanly finds and terminates processes listening on ports `8080` and `3000`.

---

## 17. Login and User Roles

- **Local Development Only Credentials** (seeded by `scripts/seed_demo_data.py` on local SQLite):
  - **Admin**: `admin@atlas.local` / `Admin12345!`
  - **Engineer**: `engineer@atlas.local` / `Engineer12345!`
- **Production Environments**: Production PostgreSQL databases start with **zero users** and never seed demo credentials. First Admin creation uses [`backend/app/cli/bootstrap_admin.py`](../backend/app/cli/bootstrap_admin.py) (`--hash-only` + Render temporary bootstrap env vars; see [`DEPLOYMENT.md`](DEPLOYMENT.md)).
- **Creating New Users (`/settings` -> Admin & Settings)**: Passwords require **>= 8 characters**, **1 uppercase**, **1 lowercase**, and **1 digit** (`UserCreate` schema). Form validation errors display directly beneath each field without crashing the page.

---

## 18. Complete Guided Demo

Open **[http://localhost:3000/welcome](http://localhost:3000/welcome)** (requires login) and click **Start Guided Demo**. No AWS account or Terraform CLI is needed:

1. **Step 1 — Understand ATLAS**: Learn how dependency breaks create cascading blast radius.
2. **Step 2 — Try Sample Plan**: Choose **Scenario B (Dangerous Primary Database Replacement)** (or A, C, D, E) and click **Analyze Selected Scenario & Continue**.
3. **Step 3 — Analyse Infrastructure**: Review parsed actions (`create`, `delete`, `replace`, `no-op`) and masked `(sensitive)` fields.
4. **Step 4 — Explore Dependency Graph**: Inspect nodes, explicit Terraform links (`is_inferred=false`) vs. inferred rules (`is_inferred=true`), and SPOF candidates.
5. **Step 5 — Risk & Security**: Expand findings on `/changes/:id` to inspect Evidence, Cost Delta (`STATIC CATALOG ESTIMATE`), and `SEC-001`..`SEC-005`.
6. **Step 6 — Compare Scenarios**: Test a Single-AZ vs. Multi-AZ counterfactual model on `/simulator`.
7. **Step 7 — Safe Resilience Test**: Run a **Mode A Simulated** chaos test on `/chaos` and check MTTD, MTTR, and RTO results.
8. **Step 8 — Generate Passport**: Issue a Consequence Passport, download PDF-1.4, and click **Test Tamper Detection** on `/passports`.
9. **Step 9 — Review Governance**: Open `/governance` to check 1-vs-2 reviewer rules (`>= 30` risk requires `2` distinct reviewers).

---

## 19. Docker and Optional AWS Integration

### Option A: Local Docker Compose (`:8000` & `:3000`)
```powershell
Copy-Item .env.example .env
docker compose up --build
```
Starts `postgres:15-alpine`, `redis:7-alpine`, FastAPI `backend` (mapped on port **`8000`** with `VITE_API_URL=http://localhost:8000`), Celery `worker` (runs stubbed `tasks.py`), Vite `frontend` (`3000`), `prometheus` (`9090`), and `grafana` (`3001`).

### Option B: Optional Read-Only AWS Integration
- ATLAS never accepts permanent `aws_access_key_id` / `aws_secret_access_key` inputs via `/api/v1/aws/connections` (`extra="forbid"` returns HTTP `422`).
- Admins may register a read-only **IAM Role ARN** (`sts:AssumeRole`) + optional encrypted **External ID** to discover up to **15 AWS resource types**, audit `AWS-SEC-001`..`005`, read CloudWatch metrics (`LIVE` vs `UNAVAILABLE`), or query AWS Pricing / Cost Explorer. See [`AWS_INTEGRATION.md`](AWS_INTEGRATION.md).

---

## 20. Production Deployment Overview

ATLAS currently runs on **free-tier hosting** (no manual GitHub Actions auto-deploy):

- **Frontend (Cloudflare Pages)**: [`https://atlas-87r.pages.dev`](https://atlas-87r.pages.dev) serves `frontend/dist` (`pnpm run build` with `VITE_API_URL`).
- **Backend (Render Free)**: [`https://atlas-api-dqfn.onrender.com/api/v1/health`](https://atlas-api-dqfn.onrender.com/api/v1/health) runs `backend/Dockerfile` (`alembic -c alembic.ini upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1`), disables Swagger/ReDoc in production, and gates `/metrics` behind Admin JWT / `ATLAS_METRICS_TOKEN`.
- **Database (Neon PostgreSQL)**: Connected over TLS (`asyncpg` SSL + `psycopg2` for Alembic).
- **Cold Starts**: Idle Render Free backend services take ~30–40 seconds to wake on the first request (`34s` measured during health check verification). See [`DEPLOYMENT.md`](DEPLOYMENT.md).

---

## 21. Troubleshooting

| Symptom | Cause & Fix |
|---|---|
| Local frontend shows `"Network Error"` or API unreachable on port `8080` | Ensure `.\start_atlas.ps1` started Uvicorn on `127.0.0.1:8080` (`frontend/vite.config.ts` proxies `/api` to `127.0.0.1:8080`). |
| Live cloud demo login hangs for 30+ seconds | Render Free backend container is waking from idle; wait ~35s or open [`https://atlas-api-dqfn.onrender.com/api/v1/health`](https://atlas-api-dqfn.onrender.com/api/v1/health) first. |
| `"Incorrect email or password"` on a fresh production database | Production DBs do not seed `admin@atlas.local`; run the one-time [`bootstrap_admin.py`](../backend/app/cli/bootstrap_admin.py) process documented in [`DEPLOYMENT.md`](DEPLOYMENT.md). |
| Creating a user shows password validation error | Password must have >= 8 characters, at least 1 uppercase letter, 1 lowercase letter, and 1 digit (`UserCreate` schema). |
| `"No infrastructure snapshots"` locally | Run `cd backend; ..\.venv\Scripts\python.exe -m alembic upgrade head` and verify login tenant matches seeded snapshots. |
| **Mode B Docker Sandbox** reports `"Docker daemon unavailable"` | Docker Desktop is stopped or absent; switch to **Mode A: Simulation**. |
| `403 Forbidden` when visiting `/settings` or `/aws` as Engineer | Expected RBAC security behavior; User Management, Platform Settings, and AWS Connections require an `admin` account. |

---

## 22. Frequently Asked Questions

- **Does ATLAS ever run `terraform apply` or change my cloud resources?**
  **No.** ATLAS only reads `terraform show -json` files and optional read-only AWS STS `AssumeRole` metadata (`Describe`/`List`/`Get`).
- **Why does ATLAS ask for `terraform show -json` instead of `.tf` files?**
  Terraform HCL files do not resolve computed module dependencies, variable inputs, or exact `before`/`after` state diffs—`terraform show -json` provides the exact plan data ATLAS inspects.
- **Are Simulator costs and Chaos metrics live cloud numbers?**
  **No.** Scenario Simulator and Chaos Mode A are clearly labeled models, and Cost Intelligence uses a static US-East-1 reference catalog (`2024-11-15`) unless live AWS Pricing / Cost Explorer is explicitly configured.
- **Why are Celery background tasks marked stubbed?**
  `backend/app/workers/tasks.py` currently contains a Phase 2 skeleton that logs and returns `{"status": "queued"}`; all plan analysis executes synchronously inside FastAPI requests today.
- **Can an Engineer approve their own change in Governance?**
  High/Critical changes (`risk_score >= 30`) require `2` distinct reviewers (`admin` or `reviewer`), and reviewers cannot approve changes they created themselves.
