# ATLAS — Complete Existing Codebase Audit Report

**Audit Date**: December 18, 2026  
**Workspace**: `d:\ATLAS` (Git branch: `feature/dynamic-dashboard-upgrade`, base commit `113df19`)  
**Methodology**: Full vertical code-trace audit (`Frontend UI -> API client -> Backend Route -> Business Service -> Database Model/Migration -> Actual Response`) combined with baseline execution of backend tests, frontend typecheck, frontend production build, and tool availability verification.

---

## 1. Executive Audit Summary & Baseline Execution Results

The existing ATLAS repository contains significant engineering work across 12 conceptual modules, 19 database models, a FastAPI backend, a React 18 TypeScript SPA, and a secondary standalone Flask server (`scripts/start_atlas_server.py`). However, tracing every workflow end-to-end and running the baseline checks revealed **blocking runtime failures, disconnected modules, parser-to-engine data loss, missing RBAC/governance UI, missing tenant isolation on several routes, and unimplemented claims in documentation**.

### Baseline Verification Commands Executed Before Any Upgrade

| Check | Command | Result | Exact Finding |
|---|---|---|---|
| **Backend Test Harness** | `d:\ATLAS\.venv\Scripts\python.exe scripts\run_tests.py` | **FAILED** (29 ok, **2 errors** out of 31) | Importing `app.api.routes.infrastructure` fails with `TypeError: <coroutine object require_role ...> is not a callable object` because `require_role` in `backend/app/api/routes/auth.py:97` is defined as `async def` instead of `def`. |
| **Pytest Suite** | `d:\ATLAS\.venv\Scripts\python.exe -m pytest app/tests/unit -v` | **UNAVAILABLE IN `.venv`** | `No module named pytest` in `d:\ATLAS\.venv`. `ruff`, `mypy`, `reportlab`, and `fpdf2` are also absent from `.venv`. |
| **Frontend Typecheck** | `pnpm run typecheck` (`tsc --noEmit`) | **FAILED** (Exit 2) | `src/pages/SecurityPage.tsx(5,39): error TS2305: Module '"@/utils"' has no exported member 'formatLocalDateTime'.` |
| **Frontend Build** | `pnpm run build` | **FAILED** (Exit 2) | Blocked by the same TypeScript compilation error in `SecurityPage.tsx`. |
| **Docker / Compose** | `docker --version; docker compose version` | **PARTIAL** | `Docker version 29.5.3` exists, but `docker compose` subcommand is unavailable (`unknown command: docker compose`). |

### Critical Cross-Cutting Bugs Discovered

1. **FastAPI Backend Cannot Boot (`BROKEN`)**:
   `backend/app/api/routes/auth.py:97` defines `async def require_role(*roles: str)`. FastAPI routes (`infrastructure.py:185`, `chaos.py:78,190`, `resilience.py:38`, `security.py:38`, `governance.py:91`) call `Depends(require_role(...))` at module import time. Calling an `async def` returns a coroutine object instead of the inner `_check` dependency function, crashing FastAPI route registration with `TypeError`.
2. **Parser Discards `before_config` & `after_config` (`BROKEN` Downstream Data Pipeline)**:
   In `backend/app/services/discovery/terraform_parser.py`:
   - `ParsedPlan.to_dict()` (lines 123–138) omits `before_config` and `after_config`.
   - `_compute_diff(None, raw_after)` (lines 366–369) returns only `{"_action": "created", "attributes": [...]}` for `create` and `{"_action": "deleted", "attributes": [...]}` for `delete`.
   - Result: Downstream **Cost Engine** (`cost_engine.py`), **Consequence Engine** (`analyzer.py`), and **Security Checks** cannot inspect resource attributes (such as `instance_type`, `instance_class`, `multi_az`, `size`, `ingress` rules, S3 encryption/ACL, or IAM policy documents) for newly created or deleted resources! Newly created EC2 instances default silently to `t3.medium`, newly created EBS volumes report `$0.00/mo` ("volume size missing"), and newly created public `0.0.0.0/0` Security Groups bypass `SEC-001`.
3. **Frontend TypeScript Build Broken (`BROKEN`)**:
   `frontend/src/pages/SecurityPage.tsx:5,146` imports and calls `formatLocalDateTime`, which does not exist in `frontend/src/utils/index.ts`.
4. **Dual Conflicting Backends & Stale Static Console (`BROKEN` Architecture Consistency)**:
   - `scripts/start_atlas_server.py` is a separate 954-line Flask in-memory server with hardcoded dashboard metrics (`total_resources: 18`, `open_resilience_debt: 3`, `risk_score: 65.0`) and no authentication.
   - `backend/app/static/index.html` + `console.js` also displays hardcoded static counts (`18 Monitored Resources`) and makes unauthenticated requests.
   - `frontend/playwright.config.ts:27` runs `scripts/start_atlas_server.py` instead of the canonical FastAPI backend (`uvicorn app.main:app`).
5. **Documentation Claims Not Backed by Code (`MISLEADING` / `NOT IMPLEMENTED`)**:
   - `README.md` claims `Scikit-learn` in Module 04 (neither `scikit-learn` nor `numpy` is imported or used in `simulator.py`, nor installed in `.venv`).
   - `README.md` claims `Vector` / `Infrastructure Memory` vector search (no vector DB or embedding code exists).
   - `SecurityPage.tsx` displays a `SEC-003` card ("Enforces SSE/KMS encryption for S3, EBS, and RDS"), but `SEC-003` does not exist anywhere in `backend/app/services/consequence/analyzer.py`.
   - `docs/DEPLOYMENT.md` references `infra/terraform/environments/staging`, which does not exist in the workspace.
   - `monitoring/prometheus/prometheus.yml` scrapes `/metrics` on backend, which is not mounted in `backend/app/main.py`.

---

## 2. Module-by-Module Audit (Modules 01–12)

### Module 01 — Infrastructure Discovery
- **Status Classification**: `PARTIALLY WORKING` (Validation & sensitive redaction work; downstream attribute preservation and Terraform config reference extraction are broken/incomplete)
- **Existing Implementation**: Parses Terraform plan JSON (`resource_changes` and `planned_values` fallback), normalizes actions (`create`, `update`, `delete`, `replace`, `read`, `no-op`), redacts sensitive fields recursively, and computes raw HMAC-SHA256 + sanitized redacted SHA-256.
- **Exact Source Files**:
  - `backend/app/services/discovery/terraform_parser.py`
  - `backend/app/api/routes/changes.py` (`POST /changes/`, `POST /changes/upload`)
  - `frontend/src/pages/ChangesPage.tsx` (`UploadModal`, `SAMPLE_PLAN`)
- **APIs Involved**: `POST /api/v1/changes/`, `POST /api/v1/changes/upload`, `GET /api/v1/changes/`, `GET /api/v1/changes/{change_id}`
- **Database Tables Involved**: `change_requests`
- **Missing Functionality**:
  - Preserving sanitized `before_config` / `after_config` in `parsed_changes` for downstream modules.
  - Extracting explicit dependencies from Terraform plan `configuration.root_module` (`expressions.*.references` and `depends_on`) and `planned_values`.
  - Beginner-friendly parsing error explanations and multi-scenario sample plans (Scenarios A–E).
- **Bugs and Incorrect Logic**:
  - `ParsedPlan.to_dict()` drops `before_config` and `after_config`, making `create`/`delete` attributes invisible to Cost, Consequence, and Security analyzers.
  - `_parse_planned_values()` creates `ParsedResource` with `action="create"` even for existing snapshot resources if `resource_changes` is absent, and doesn't populate `changes`.
- **Security Issues**: Upload extension check only verifies `.endswith(".json")` (filename could be spoofed; JSON structure is checked in Pydantic `validate_terraform_plan`, which is good). Sensitive keys inside lists/dicts are masked by `sanitize_sensitive_data`, though `raw_content_hmac` uses `settings.ATLAS_IDEMPOTENCY_SECRET` cleanly without exposing raw plan secrets in `parsed_changes` (Note: `ChangeRequest.terraform_plan` still stores `change_in.terraform_plan` raw in DB! Storing sanitized or checking exposure: `ChangeRequestDetail` schema doesn't return `terraform_plan`, which prevents API leakage, though sanitizing or warning is safer).
- **Tests Currently Available**: `backend/app/tests/unit/test_terraform_parser.py` (pytest not installed in `.venv`), `TestModule1TerraformParser` in `scripts/run_tests.py` (3 tests pass).
- **Tests That Must Be Added**: Unit tests for attribute preservation on `create`/`delete`, sensitive value masking in `before_config`/`after_config` and `before_sensitive`/`after_sensitive` boolean maps, invalid plan JSON error messages, and upload validation via FastAPI integration test.
- **Recommended Implementation**: Retain full sanitized `before_config`, `after_config`, and extracted `dependencies` (from `configuration.root_module` + attribute references) in `ParsedPlan.to_dict()`.

---

### Module 02 — Infrastructure Dependency Graph
- **Status Classification**: `PARTIALLY WORKING`
- **Existing Implementation**: Uses NetworkX (`DiGraph`) with pure-Python Hopcroft-Tarjan articulation point fallback; computes `blast_radius`, `is_critical`, `is_spof`, and renders via React Flow in `DependencyGraphView.tsx`.
- **Exact Source Files**:
  - `backend/app/services/graph/dependency_graph.py`
  - `backend/app/api/routes/graph.py` (stub!)
  - `backend/app/api/routes/infrastructure.py` (`build_snapshot_graph`)
  - `frontend/src/components/graph/DependencyGraphView.tsx`
- **APIs Involved**: `GET /api/v1/graph/topology` (stub), `GET /api/v1/changes/{change_id}` (embeds `assessment.dependency_graph`), `GET /api/v1/infrastructure/snapshots/{id}/topology`
- **Database Tables Involved**: `change_assessments` (`dependency_graph`, `blast_radius` JSON columns), `resource_relationships` (unused!), `infrastructure_resources`
- **Missing Functionality**:
  - Node selection inspector in `DependencyGraphView.tsx` (resource type, address, action, criticality explanation, upstream/downstream blast radius).
  - Graph search, category/action filtering, blast-radius highlighting per clicked node, critical path calculation.
  - Explicit vs inferred edge labeling in `DependencyGraphEngine` (currently only `infrastructure.py:build_snapshot_graph` marks `is_inferred`).
  - `/api/v1/graph/topology` integration (currently returns hardcoded empty list `"Graph engine initializing"`).
- **Bugs and Incorrect Logic**:
  - **All-to-all edge explosion**: `dependency_graph.py:155-163` links EVERY resource of type A to EVERY resource of type B using `DEPENDENCY_RULES`, ignoring actual IDs/references (`vpc_id`, `subnet_id`, `vpc_security_group_ids`, `db_subnet_group_name`, etc.).
  - `_analyze_graph` computes `nx.strongly_connected_components(G)` for `connected_components` instead of `nx.number_weakly_connected_components(G)` — in a DAG, every node is its own SCC, inflating component count to `N`.
  - `_compute_blast_radius` slices `dependents[:20]` instead of reporting full count/list or indicating truncation, and leaves `critical_paths` always empty `[]`.
  - `DependencyGraphView.tsx:135`: `n.id in highlightedBlastRadius` uses `in` on an Array (checks indices `"0"`, `"1"` rather than string IDs!).
  - `InfrastructurePage.tsx:177` hardcodes `"production-public-subnet-a"` in the UI banner regardless of snapshot data.
- **Security Issues**: `graph.py` returns stub; `assessments.py` has no tenant check.
- **Tests Currently Available**: `backend/app/tests/unit/test_dependency_graph.py`, `TestModule2DependencyGraph` in `scripts/run_tests.py` (1 test), `frontend/tests/e2e/infrastructure_drilldown.spec.ts`.
- **Tests That Must Be Added**: Explicit reference vs inferred edge tests (multi-VPC isolation test ensuring subnet-A does not attach to VPC-B), blast radius directionality tests, critical path & SPOF explanation tests, frontend node selection & search component/E2E tests.
- **Recommended Implementation**: Parse explicit Terraform references (`configuration.root_module` expressions + attribute matching), use type-rule fallback ONLY when explicit reference is absent and explicitly tag edges `is_inferred: true`, fix `weakly_connected_components`, populate `critical_paths`, fix `DependencyGraphView.tsx` array lookup & add rich inspector + search/filter controls.

---

### Module 03 — Cloud Consequence Engine
- **Status Classification**: `PARTIALLY WORKING`
- **Existing Implementation**: Deterministic rule engine evaluating destructive actions, RDS delete/replace/create-Multi-AZ, security group ingress `0.0.0.0/0`, IAM create/update, EC2 detailed monitoring debt, and high destructive ratio. Computes weighted `risk_score` (0–100) and `RiskLevel`.
- **Exact Source Files**:
  - `backend/app/services/consequence/analyzer.py`
  - `backend/app/api/routes/assessments.py`
  - `frontend/src/pages/ChangeDetailPage.tsx`
- **APIs Involved**: Executed during `POST /api/v1/changes/`, retrieved via `GET /api/v1/changes/{change_id}` and `GET /api/v1/assessments/{assessment_id}`
- **Database Tables Involved**: `change_assessments`, `risk_findings`, `security_findings`, `resilience_debt`
- **Missing Functionality**:
  - Linking graph blast-radius / topological SPOF impact into risk findings (e.g., modifying/deleting an articulation point or resource with `total_affected > 0` should generate a dependency impact finding referencing the graph).
  - Plain-English explanation and clickable deep-dive per finding in UI.
  - S3 encryption/public access checks, EBS encryption checks, actual `multi_az == false` attribute inspection, ALB/VPC deletion consequence rules.
  - High Availability, Data Durability, Security Posture, Financial Impact, Dependency Impact, and Resilience Impact category alignment.
- **Bugs and Incorrect Logic**:
  - Because `ParsedPlan.to_dict()` strips `after_config`/`before_config`, `_analyze_resource` cannot inspect attributes on `create` or `delete` (e.g., `SEC-001` never triggers on created `aws_security_group`).
  - `score_to_level` puts `CRITICAL >= 60`, `HIGH >= 30`, `MEDIUM >= 15`, `LOW >= 5`, whereas `SettingsPage.tsx:113` says `> 60`, and `GovernanceEngine` triggers dual-approval for `>= 60 or risk_level in ("critical", "high")` (effectively `>= 30`).
  - `RiskFinding.evidence` is returned in schema `RiskFindingResponse`, yet `assessments.py:33-42` omits `evidence` and `affected_resources`!
- **Security Issues**: `GET /api/v1/assessments/{assessment_id}` in `assessments.py` lacks tenant isolation (`ChangeRequest.tenant_id` check).
- **Tests Currently Available**: Minimal indirect coverage in `seed_demo_data.py` and `TestModule8CostIntelligence` / `Module 1` tests; no dedicated consequence unit tests for all 5 risk levels!
- **Tests That Must Be Added**: Unit tests covering CRITICAL, HIGH, MEDIUM, LOW, INFO findings, SPOF/blast-radius finding generation, category mapping, and score threshold consistency; tenant-isolation test on `/assessments/{id}`.
- **Recommended Implementation**: Read `before_config`/`after_config` cleanly, incorporate `blast_radius` into dependency/availability findings, standardize risk thresholds across backend + governance + UI, include financial impact findings from `CostIntelligenceEngine`, and add click-to-inspect explanation in `ChangeDetailPage.tsx`.

---

### Module 04 — Counterfactual Simulation
- **Status Classification**: `SIMULATED` (Transparent mathematical cost & heuristic resilience model; functional end-to-end with UI and DB persistence)
- **Existing Implementation**: Compares baseline vs alternative EC2/RDS instance type, count, and Multi-AZ buffer (`* 1.15`), computes cost delta, `%` change, heuristic resilience score (`+25` scale, `+35` multi-AZ, `+15` modern compute), persists `SimulationScenario`, renders in `SimulatorPage.tsx`.
- **Exact Source Files**:
  - `backend/app/services/simulation/simulator.py`
  - `backend/app/api/routes/simulations.py`
  - `frontend/src/pages/SimulatorPage.tsx`
- **APIs Involved**: `POST /api/v1/simulations/compare`, `GET /api/v1/simulations/history`, `GET /api/v1/simulations/scenarios`
- **Database Tables Involved**: `simulation_scenarios`
- **Missing Functionality**:
  - Resource-aware RDS Multi-AZ pricing (AWS RDS Multi-AZ doubles cost `2.0x`, whereas EC2 cross-AZ buffer is modeled as `1.15x`).
  - Trade-off explanation for risk changes (e.g., removing single point of failure vs cost increase) and autoscaling min/max comparison.
  - Viewing simulation results linked directly from `ChangeDetailPage.tsx` / Guided Workflow.
  - `GET /simulations/scenarios` returns 2 static dicts while `SimulatorPage.tsx` hardcodes 3 presets (`SCENARIO_PRESETS`).
- **Bugs and Incorrect Logic**:
  - `simulator.py:69-70` silently falls back to `$0.05/hr` for unknown instance types instead of flagging/raising or disclosing unknown pricing!
  - `README.md` falsely lists `Scikit-learn` as the simulation engine technology.
- **Security Issues**: `POST /simulations/compare` does not verify that `change_request_id` (if supplied) belongs to `current_user.tenant_id`.
- **Tests Currently Available**: 4 backend tests in `scripts/run_tests.py` (`TestModule4CounterfactualSimulator`), E2E suite `frontend/tests/e2e/simulator.spec.ts`.
- **Tests That Must Be Added**: Unknown instance type disclosure/handling test, tenant validation test for `change_request_id` association, DB RDS Multi-AZ preset calculation test.
- **Recommended Implementation**: Add clear unknown-rate validation/disclosure, distinguish RDS Multi-AZ (`2x`) vs compute cross-AZ buffer, validate tenant ownership of `change_request_id`, and allow launching simulation directly from Change Detail.

---

### Module 05 — Chaos Laboratory
- **Status Classification**: `BROKEN` (Backend router crashes on import due to `async def require_role`) / `SIMULATED` (When running, contains only hardcoded mock results — no Mode B Docker sandbox)
- **Existing Implementation**: Supports 6 experiment types with target allowlist (`fnmatch` against `ATLAS_CHAOS_ALLOWED_TARGETS`), stages `QUEUED` record and transitions to `COMPLETED` using hardcoded numbers (`mttd=3.8, mttr=11.2`, etc.), explicitly tagged `SIMULATED_MOCK_MEASUREMENT`.
- **Exact Source Files**:
  - `backend/app/services/chaos/chaos_engine.py`
  - `backend/app/api/routes/chaos.py`
  - `frontend/src/pages/ChaosPage.tsx`
- **APIs Involved**: `GET /api/v1/chaos/experiments`, `POST /api/v1/chaos/experiments`, `POST /api/v1/chaos/experiments/{id}/execute`, `GET /api/v1/chaos/experiments/{id}/recovery`
- **Database Tables Involved**: `chaos_experiments`, `recovery_evidence`
- **Missing Functionality**:
  - **Mode B — Isolated Local Sandbox Mode**: Disposable ATLAS-owned Docker container experiment execution with real observed telemetry, resource limits, emergency abort/stop endpoint, and automatic container cleanup (or clear "Docker Sandbox Unavailable" status when daemon isn't reachable).
  - Target input & Change Request selector in `ChaosPage.tsx` (currently UI hardcodes `'mock-sandbox-pod-1'` and never attaches `change_request_id`!).
  - Confirmation dialog before executing an experiment and abort/cleanup mechanism.
- **Bugs and Incorrect Logic**:
  - **Fatal import crash**: `chaos.py:78,190` uses `Depends(require_role("admin", "engineer"))` with broken `async def require_role`.
  - No tenant isolation on `GET /chaos/experiments`, `POST /chaos/experiments/{id}/execute`, `GET /chaos/experiments/{id}/recovery`, or `change_request_id` link!
- **Security Issues**: Cross-tenant experiment exposure; `authorized_sandbox_override` in `parameters` JSON could bypass target allowlist if accepted directly from user input without checking user role/config!
- **Tests Currently Available**: 2 tests in `scripts/run_tests.py` (`TestModule5ChaosEngineering`), `frontend/tests/e2e/chaos_execution.spec.ts` (note: ran against Flask or failed when FastAPI route loaded).
- **Tests That Must Be Added**: Allowlist enforcement (ensuring user cannot pass `authorized_sandbox_override: true` to bypass allowlist), Mode A simulation vs Mode B Docker sandbox availability/execution test, emergency stop & tenant isolation tests.
- **Recommended Implementation**: Fix `require_role`, strip/forbid user-supplied `authorized_sandbox_override`, enforce tenant scoping, add explicit Mode A (Simulated) vs Mode B (Docker Isolated Sandbox with graceful fallback check), confirmation modal, abort endpoint, and Change Request linking in UI.

---

### Module 06 — Recovery Proof Engine
- **Status Classification**: `PARTIALLY WORKING`
- **Existing Implementation**: `RecoveryProofEngine` evaluates `mttd_seconds`, `mttr_seconds`, `availability_percent`, `success_rate` against optional `RecoveryObjective`, and builds `RecoveryEvidence`.
- **Exact Source Files**:
  - `backend/app/services/recovery/proof_engine.py`
  - `backend/app/api/routes/chaos.py` (`GET /experiments/{id}/recovery`)
- **APIs Involved**: `GET /api/v1/chaos/experiments/{experiment_id}/recovery`
- **Database Tables Involved**: `recovery_objectives`, `recovery_evidence`
- **Missing Functionality**:
  - API endpoints to create, list, and manage `RecoveryObjective` (RTO/MTTD/MTTR/RPO/Availability SLO targets). Currently `recovery_objectives` table has **0 routes and 0 UI**.
  - RPO (Recovery Point Objective) compliance calculation and explicit RTO/RPO pass/fail indicators.
  - Plain-English explanations of MTTD, MTTR, RTO, RPO, and Availability in UI.
  - Dedicated Recovery Proof panel in `ChaosPage.tsx` and linking recovery proof into `ConsequencePassport`.
- **Bugs and Incorrect Logic**:
  - `chaos.py:150,244` never loads or passes a `RecoveryObjective` to `evaluate_experiment()`, so objective evaluation falls back to hardcoded `< 95.0%` baseline.
  - No separation labeling in `RecoveryEvidence` between real sandbox measurements and `SIMULATED_MOCK_MEASUREMENT` beyond a note in `observed_behavior`.
- **Security Issues**: `GET /chaos/experiments/{experiment_id}/recovery` has no tenant ownership check.
- **Tests Currently Available**: 2 tests in `scripts/run_tests.py` (`TestModule6RecoveryProof`).
- **Tests That Must Be Added**: RTO/RPO compliance calculation tests, SLO CRUD & evaluation integration tests, simulated vs real sandbox labeling tests.
- **Recommended Implementation**: Add `/api/v1/chaos/objectives` (or `/recovery/objectives`) CRUD routes with RPO field/metadata, pass selected objective to `evaluate_experiment`, render clear SLO pass/fail & plain-English metric glossary in UI, and feed linked recovery evidence into Passport generation.

---

### Module 07 — Resilience Debt Ledger
- **Status Classification**: `BROKEN` (Backend route crashes on import due to `async def require_role`) / `PARTIALLY WORKING` (Logic & UI exist once `require_role` is fixed)
- **Existing Implementation**: `ConsequenceAnalyzer` creates `ResilienceDebt` items; `resilience.py` exposes `GET /debt` and `PUT /debt/{id}/status`; `ResiliencePage.tsx` supports `open`, `in_progress`, `resolved`, `accepted` with confirmation modal, notes, and timestamps.
- **Exact Source Files**:
  - `backend/app/api/routes/resilience.py`
  - `frontend/src/pages/ResiliencePage.tsx`
  - `backend/migrations/versions/002_add_accepted_at_to_resilience_debt.py`
- **APIs Involved**: `GET /api/v1/resilience/debt`, `PUT /api/v1/resilience/debt/{debt_id}/status`
- **Database Tables Involved**: `resilience_debt` (`audit_events` unused!)
- **Missing Functionality**:
  - Audit trail (`AuditEvent`) creation whenever resilience debt status changes.
  - Filtering debt items by Change Request or status.
  - Tracking SPOF / missing backup / recovery weakness items consistently with links back to the source Change Request & risk finding.
- **Bugs and Incorrect Logic**:
  - **Fatal import crash**: `resilience.py:38` uses `Depends(require_role(...))` with broken `async def require_role`.
  - **Missing tenant isolation**: `GET /resilience/debt` returns ALL tenants' debt items; `PUT /resilience/debt/{id}/status` modifies any tenant's record.
- **Security Issues**: Cross-tenant read and mutation vulnerability in `resilience.py`.
- **Tests Currently Available**: `frontend/tests/e2e/resilience_debt.spec.ts` (note: backend unit coverage for tenant isolation/audit history missing).
- **Tests That Must Be Added**: Tenant isolation tests on debt list/update, audit record creation test, status transition & resolution history tests.
- **Recommended Implementation**: Fix `require_role`, add tenant scoping (via `ChangeRequest.tenant_id` join or `tenant_id` column on `ResilienceDebt`), persist `AuditEvent` on status transitions, and add Change Request / status filters + audit history drawer in `ResiliencePage.tsx`.

---

### Module 08 — Cloud Cost Intelligence
- **Status Classification**: `PARTIALLY WORKING`
- **Existing Implementation**: Static AWS US-East-1 reference rates (`AWS_MONTHLY_UNIT_RATES`), EC2/RDS/EBS/ALB/NAT estimation, anomaly detection (`> $500` spike or complete deletion), right-sizing alert for `xlarge`, tenant-isolated APIs, `CostPage.tsx`, and `ChangeDetailPage.tsx` integration.
- **Exact Source Files**:
  - `backend/app/services/cost/cost_engine.py`
  - `backend/app/api/routes/cost.py`
  - `frontend/src/pages/CostPage.tsx`
  - `frontend/src/pages/ChangeDetailPage.tsx`
- **APIs Involved**: `GET /api/v1/cost/summary`, `GET /api/v1/cost/changes/{change_id}`
- **Database Tables Involved**: `change_requests` (`cost_observations` table exists in models but is unused)
- **Missing Functionality**:
  - Hourly cost display alongside monthly cost (`cost / 730`).
  - Region selection (with transparent regional multiplier or regional pricing table) as requested in Phase 3 Module 08.
  - Selecting which Change Request / across-plan view on `CostPage.tsx` instead of only the single most recent plan (`limit(1)`).
  - Cost breakdown for S3 / DynamoDB / unsupported resources disclosure (present in `CostPage` banner, but unsupported resources appear in breakdown with `notes: ""` and `$0.00`, which looks like confirmed zero cost!).
- **Bugs and Incorrect Logic**:
  - **Broken on `create` and `delete` actions**: Because `ParsedPlan` strips `after_config` and `before_config`, `cost_engine.py:134-138` finds `type_before = None, type_after = None` for created/deleted EC2 instances and silently substitutes `"t3.medium"` (`$30.37/mo`), even when the plan created a `c6i.xlarge` (`$124.10/mo`)! Same bug breaks `db.r5.large` RDS and `aws_ebs_volume` on create/delete!
  - Unknown EC2/RDS instance types fall back silently to hardcoded `$30.0` / `$50.0` (`AWS_MONTHLY_UNIT_RATES.get(..., 30.0)`) instead of disclosing unknown pricing!
  - Unsupported resource types (like `aws_vpc`, `aws_subnet`, `aws_security_group`, `aws_s3_bucket`) emit breakdown items with `monthly_cost: 0.0` and empty `notes: ""`!
- **Security Issues**: Tenant isolation is properly enforced in `cost.py` (hardened in earlier task).
- **Tests Currently Available**: 7 tests in `scripts/run_tests.py` (`TestModule8CostIntelligence`), `frontend/tests/e2e/cost.spec.ts`. Note: existing `test_ec2_create_and_delete_calculations` only passed because it constructed synthetic dicts with `"changes": {"instance_type": ...}` directly rather than passing actual `TerraformPlanParser().parse()` output!
- **Tests That Must Be Added**: End-to-end `TerraformPlanParser -> CostIntelligenceEngine` tests for `create`, `update`, `delete`, `replace`, unknown instance type disclosure, unsupported resource disclosure, hourly cost & region parameter tests.
- **Recommended Implementation**: Read `before_config`/`after_config` in `CostIntelligenceEngine`, remove silent fallback prices for unknown instance types (disclose `"Rate unknown / unpriced"`), label free/networking vs unsupported resources explicitly, add hourly cost + region parameter + Change selector in `CostPage.tsx`.

---

### Module 09 — Security Intelligence
- **Status Classification**: `BROKEN` (Both backend `security.py` crashes on import due to `require_role` AND frontend `SecurityPage.tsx` fails TypeScript compilation due to missing `formatLocalDateTime`)
- **Existing Implementation**: `ConsequenceAnalyzer` creates `SecurityFinding` rows for `SEC-001` (SG `0.0.0.0/0` on update) and `SEC-002` (IAM create/update). `SecurityPage.tsx` lists findings and shows 3 policy cards (`SEC-001`, `SEC-002`, `SEC-003`).
- **Exact Source Files**:
  - `backend/app/api/routes/security.py`
  - `backend/app/services/consequence/analyzer.py` (rules)
  - `frontend/src/pages/SecurityPage.tsx`
- **APIs Involved**: `GET /api/v1/security/findings`, `PUT /api/v1/security/findings/{finding_id}/resolve`
- **Database Tables Involved**: `security_findings`
- **Missing Functionality**:
  - **False `SEC-003` Claim**: `SecurityPage.tsx:74-78` advertises `SEC-003` (S3/EBS/RDS encryption at rest), which is completely absent from backend analysis.
  - Real rule implementations for: S3 public access / missing server-side encryption, EBS encryption (`encrypted: false`), RDS encryption (`storage_encrypted: false`) / public accessibility (`publicly_accessible: true`), IAM wildcard `*` policy parsing, and broad CIDR checks (`::/0`, `0.0.0.0/0`) on both `create` and `update`.
  - Filtering by `change_request_id` in backend `GET /security/findings` (frontend already sends `?change_request_id=...`, backend ignores it!).
  - "Mark Resolved" button in `SecurityPage.tsx` (API client already has `securityApi.resolve()`, UI never calls it!).
  - Plain-English "Why it matters" + verification status UI + clear disclaimer that ATLAS rules do not replace a full CSPM/cloud security scanner.
- **Bugs and Incorrect Logic**:
  - `SecurityPage.tsx` fails `tsc` because `formatLocalDateTime` is not exported from `@/utils`.
  - `security.py` crashes on import (`require_role` coroutine bug).
  - `SEC-001` fails on `create` of public security groups because `changes` lacks `ingress.after`.
  - `SEC-002` flags every created/updated IAM resource blindly without even inspecting `assume_role_policy` or `policy` JSON for `*` wildcards.
- **Security Issues**: `GET /security/findings` and `PUT /security/findings/{id}/resolve` have **NO tenant isolation**.
- **Tests Currently Available**: None dedicated to Security Intelligence (`security.py` has 0 backend tests and 0 E2E tests).
- **Tests That Must Be Added**: Unit tests for `SEC-001`..`SEC-005` on both `create` and `update`, tenant isolation tests on `/security/findings` and `/resolve`, resolution audit & governance blocker re-evaluation tests, frontend E2E test.
- **Recommended Implementation**: Fix `formatLocalDateTime` & `require_role`, enforce tenant isolation & `change_request_id` filter in `security.py`, implement real evidence-based `SEC-001`..`SEC-005` rules inspecting `after_config`, wire Resolve button + AuditEvent logging in `SecurityPage.tsx`.

---

### Module 10 — Infrastructure Memory
- **Status Classification**: `PARTIALLY WORKING`
- **Existing Implementation**: `InfrastructureSnapshot` & `InfrastructureResource` persistence with tenant isolation (migration 003 applied to demo DB), `ChangeRequest` revision tracking (`parent_change_id`, `revision_number`, `is_active_revision`), `AuditEvent` SQLAlchemy model.
- **Exact Source Files**:
  - `backend/app/api/routes/infrastructure.py`
  - `backend/app/models/__init__.py` (`InfrastructureSnapshot`, `InfrastructureResource`, `AuditEvent`, `ChangeRequest`)
  - `frontend/src/pages/InfrastructurePage.tsx`
- **APIs Involved**: `GET /api/v1/infrastructure/snapshots`, `POST /api/v1/infrastructure/snapshots/trigger`, `GET /api/v1/infrastructure/snapshots/{id}/resources`, `GET /api/v1/infrastructure/snapshots/{id}/topology`
- **Database Tables Involved**: `infrastructure_snapshots`, `infrastructure_resources`, `resource_relationships`, `audit_events`, `change_requests`
- **Missing Functionality**:
  - Audit trail API & UI: `audit_events` table exists in DB, yet **nothing in `backend/app` inserts into or queries `AuditEvent`**.
  - Change Assessment comparison view (comparing two assessments or revisions of a Terraform plan).
  - Drift detection / comparison between baseline snapshot resources and a Terraform plan or revision history.
  - Searchable change/assessment history view connecting changes, findings, costs, and Passports.
- **Bugs and Incorrect Logic**:
  - `infrastructure.py:185` crashes on import due to `async def require_role`.
  - `InfrastructurePage.tsx:177` hardcodes `"production-public-subnet-a"` instead of dynamically listing `topology?.single_points_of_failure`.
  - `README.md` falsely advertises `PostgreSQL / Vector` when no vector database or pgvector exists.
- **Security Issues**: Snapshot tenant isolation was fixed in `infrastructure.py` (with migration 003), though `AuditEvent` has no `tenant_id` column yet and `trigger_snapshot` fails to save `InfrastructureResource` rows (line 229 returns `resource_count = 0`, only saves metadata dict).
- **Tests Currently Available**: 6 tests in `scripts/run_tests.py` (`TestModule10InfrastructureMemory` — 2 currently error on `require_role`), `frontend/tests/e2e/infrastructure_drilldown.spec.ts`.
- **Tests That Must Be Added**: Real assessment history search & comparison tests, audit trail write/read tenant-isolation tests, dynamic SPOF banner test.
- **Recommended Implementation**: Fix `require_role`, create `/api/v1/memory/` (or extend `/changes` + `/infrastructure`) for searchable assessment history, side-by-side change comparison, and tenant-scoped audit trail; remove hardcoded `production-public-subnet-a` in `InfrastructurePage.tsx` and remove false Vector claims.

---

### Module 11 — Cloud Consequence Passport
- **Status Classification**: `PARTIALLY WORKING`
- **Existing Implementation**: Canonical JSON serialization, SHA-256 hash, HMAC-SHA256 signature with key-ring support, `ConsequencePassport` persistence, `PassportsPage.tsx` (verify + JSON export), `ChangeDetailPage.tsx` (generate passport).
- **Exact Source Files**:
  - `backend/app/services/passport/passport_generator.py`
  - `backend/app/api/routes/passports.py`
  - `frontend/src/pages/PassportsPage.tsx`
  - `frontend/src/pages/ChangeDetailPage.tsx`
- **APIs Involved**: `GET /api/v1/passports/`, `GET /api/v1/passports/{id}`, `POST /api/v1/passports/generate/{change_id}`, `GET/POST /api/v1/passports/{id}/verify`
- **Database Tables Involved**: `consequence_passports`
- **Missing Functionality**:
  - **Readable PDF Export**: `reportlab` / `fpdf2` are listed in `requirements.txt` (though not installed in `.venv`), yet there is no PDF generation endpoint or UI download button!
  - **Tamper Verification Demonstration**: Prompt requires a real tamper verification demo where simulated/modified content fails verification (`verify_passport` currently only checks DB content against DB signature; `PassportsPage.tsx` tests tamper via Playwright route mock instead of a real user-facing verification/tamper-test flow!).
  - Linking `approvals` and `recovery_proofs` into Passport payload during generation (`passports.py:124` leaves `approvals=None` and `recovery_proofs=None`).
  - Clear UI explanation that database rows are cryptographically sealed for tamper detection (HMAC-SHA256), not falsely claiming the SQL row itself is physically immutable storage.
- **Bugs and Incorrect Logic**:
  - `seed_demo_data.py:153` creates demo passport `CCP-2026-0001` with a different non-HMAC formula `hashlib.sha256(f"atlas-sig:{c_hash}")` instead of `PassportGenerator.issue_passport()`, which would FAIL `PassportGenerator.verify_integrity()` on the seeded demo database!
  - `passports.py:147` (`verify_passport`) exposes unauthenticated endpoint (no `current_user`) without tenant scoping if `passport_id` is guessed, or doesn't expose a `/verify-payload` / tamper demonstration endpoint.
  - `PassportsPage.tsx:83` description calls passports "Immutable" (Phase 3 Rule: "Do not call a normal editable database record mathematically immutable").
- **Security Issues**: Signing key fallback to `SECRET_KEY` when `ATLAS_PASSPORT_SECRET_KEY` / `PASSPORT_SIGNING_KEY` is unset (acceptable in dev only if explicitly warned). Never exposed to frontend.
- **Tests Currently Available**: 5 tests in `scripts/run_tests.py` (`TestModule11PassportGenerator`), `frontend/tests/e2e/passports.spec.ts`.
- **Tests That Must Be Added**: PDF download endpoint test, tamper demonstration verification failure test (verifying modified payload fails real backend check), passport payload completeness test (cost + security + recovery evidence included).
- **Recommended Implementation**: Fix `seed_demo_data.py` to use `PassportGenerator`, include linked `ChaosExperiment` recovery proofs and `ApprovalRecord`s in `generate_passport`, implement `/passports/{id}/pdf` + `/passports/{id}/verify-tamper` (or payload verification), update UI wording and add PDF download + Tamper Demo panel to `PassportsPage.tsx`.

---

### Module 12 — Deployment Governance
- **Status Classification**: `BROKEN` (Backend crashes on import AND `async with db.begin()` conflicts with `get_db()` session transaction AND `GovernanceEngine` blocks `APPROVED` passports; Frontend has ZERO Governance UI)
- **Existing Implementation**: `GovernanceEngine` checks passport status, risk threshold approval count, unresolved critical/high security findings, and destructive change warnings. `governance.py` implements eligibility check and dual-approval endpoint. `api.ts` defines `governanceApi` (unused).
- **Exact Source Files**:
  - `backend/app/services/governance/governance_engine.py`
  - `backend/app/api/routes/governance.py`
  - `frontend/src/services/api.ts` (`governanceApi`, dead code)
- **APIs Involved**: `GET /api/v1/governance/eligibility/{change_id}`, `POST /api/v1/governance/approvals`, `GET /api/v1/governance/approvals`
- **Database Tables Involved**: `approval_records`, `consequence_passports`, `change_requests`
- **Missing Functionality**:
  - **Entire Frontend Governance Page / UI**: No `/governance` route, no sidebar link, no eligibility checklist display, no Approve/Reject/Conditional UI, no approval audit table in React SPA! (`SettingsPage.tsx` just shows static "ENFORCED" badges).
  - Risk-threshold alignment between `GovernanceEngine` (1 vs 2 approvals) and `governance.py` (hardcoded `distinct_approvals >= 2`).
  - Role enforcement clarity (`admin`, `reviewer` vs `engineer` vs `viewer` — `engineer` can self-approve their own change if allowed; decide/enforce clear separation or reviewer role rules!).
- **Bugs and Incorrect Logic**:
  - **Fatal import crash**: `governance.py:91` uses `Depends(require_role(...))` with broken `async def require_role`.
  - **Transaction crash**: `governance.py:98` opens `async with db.begin():` inside a request where `get_current_user` already executed `SELECT` on `db` (which auto-begins a SQLAlchemy transaction), throwing `InvalidRequestError: A transaction is already begun on this Session`.
  - **State machine bug**: Once 2 approvals mark `passport.status = PassportStatus.APPROVED`, `GovernanceEngine.check_eligibility` line 59 checks `passport_status_str.lower() != "issued"`, causing an `APPROVED` passport to become `BLOCKED`!
  - **Missing tenant isolation**: `check_deployment_eligibility`, `record_approval_decision`, and `list_approvals` do not scope by `current_user.tenant_id`.
- **Security Issues**: Cross-tenant approval/eligibility exposure; no prevention of self-approval by the change creator (`change.created_by_id == current_user.id`) or configurable policy.
- **Tests Currently Available**: 1 test in `scripts/run_tests.py` (`TestModule12DeploymentGovernance`). No API integration tests or frontend E2E tests.
- **Tests That Must Be Added**: RBAC permissions tests (`viewer` 403, `engineer` vs `reviewer`/`admin`), single vs two-person approval threshold tests, `ISSUED` -> `APPROVED` eligibility pass test, `REJECTED` terminal block test, cross-tenant 404 test, Governance UI E2E test.
- **Recommended Implementation**: Fix `require_role`, remove nested `async with db.begin()`, fix `PassportStatus` check (`issued` or `approved` permitted), unify `approvals_required` threshold (`risk_score >= 60` or `high`/`critical` -> 2 distinct reviewers, lower risk -> 1 reviewer), enforce tenant isolation + `AuditEvent` logging, and build full Governance UI (`GovernancePage.tsx` + inline Governance panel on `ChangeDetailPage.tsx`).

---

## 3. Infrastructure, Frontend UX, & End-to-End Flow Gaps

1. **Beginner Experience Missing**: No Welcome screen, no 9-step Guided Beginner Workflow, no plain-English tooltips/glossary (`SPOF`, `Blast Radius`, `MTTR`, `Terraform Plan`, `RTO`/`RPO`), and no self-contained Scenarios A–E.
2. **Broken E2E Wiring**: Clicking through the React app hits TypeScript errors (`SecurityPage`), dead buttons/ignored filters (`SecurityPage`, `SettingsPage`), missing Governance workflow, hardcoded snapshot SPOF text (`InfrastructurePage`), and missing Change-to-Cost/Sim/Chaos/Passport/Governance continuity.
3. **Environment & Windows Usability**:
   - `backend/.env` and `.env` exist but `backend/app/core/config.py` defaults to `PORT = 8080` while `frontend/vite.config.ts` defaults proxy target to `http://localhost:8000` (mismatch unless `VITE_API_URL=http://127.0.0.1:8080` is set!).
   - Missing `.venv` dev/test packages (`pytest`, `ruff`, `mypy`, `reportlab` or pure-Python PDF fallback).
   - No one-click `.ps1`/`.bat` setup & launcher scripts for Windows beginners.

