# ATLAS Executed Test & Verification Report

**Test Date**: December 19, 2026  
**Database Integrity**: `data/atlas_persistent.db` SHA-256 (`A2916D95AD372259616E2ACE6ECBA0A6AC9BB38E88FE717B70599C7801C9199B`) matches pre-upgrade backup `data/backups/atlas_persistent_pre_upgrade_20261218.db`. All automated suites ran strictly against isolated temporary SQLite databases.

---

## 1. Executed Test Suites (Final Verified Results)

| Suite | Command | Result | Scope Covered |
|---|---|---|---|
| **Backend Unit & API Integration** | `d:\ATLAS\.venv\Scripts\python.exe d:\ATLAS\scripts\run_tests.py` | **40 passed, 0 failed, 0 skipped** (`15.962s`) | Terraform plan parser, `(sensitive)` redaction, Scenarios A–E, NetworkX multi-VPC graph & SPOFs, Authoritative `core/policy.py` thresholds & deduplication, `SEC-001`..`SEC-005` & mocked `AWS-SEC-001`..`005`, Provider cost intelligence (`STATIC CATALOG ESTIMATE` / `UNKNOWN` / mocked Cost Explorer), Counterfactual simulation, Chaos allowlist & Mode A, Recovery proof & CloudWatch telemetry mock, Passport JSON+PDF parity & HMAC tamper check, Governance policy & `viewer` `403`, Mocked AWS STS `AssumeRole` + 9-resource discovery, CI/CD `POST /api/v1/ci/evaluate` gate, `/metrics` live Prometheus counters, Login rate limiting (`429`), Cross-tenant `404` checks over FastAPI `httpx.ASGITransport`. |
| **Alembic Migration `004` Reversible Test** | `alembic upgrade head` -> `downgrade 003_snapshot_tenant_id` (against temp DB copy) | **PASS** (`exit 0`) | Verified reversible creation & teardown of `aws_connections` table on copy of `atlas_persistent.db`. |
| **Frontend TypeScript Check** | `cd d:\ATLAS\frontend; pnpm run typecheck` (`tsc --noEmit`) | **PASS** (0 errors) | Strict TypeScript validation across all 14 React SPA pages, components (`ModuleGuide`, `TermTooltip`, `DependencyGraphView`), API client, and Vitest specs. |
| **Frontend Production Build** | `cd d:\ATLAS\frontend; pnpm run build` (`tsc && vite build`) | **PASS** (`2452` modules in `27.21s`) | Full Vite bundle output into `frontend/dist/`. |
| **Frontend Component & Utility Unit Tests** | `cd d:\ATLAS\frontend; pnpm exec vitest run src/tests/atlas.test.tsx` | **5 passed, 0 failed, 0 skipped** (`129ms`) | SSR rendering of `TermTooltip`, `ATLAS_GLOSSARY`, `ModuleGuide`, severity badge/color mapping, date formatting helpers, status config mappings. |
| **Playwright End-to-End Browser Suite** | `d:\ATLAS\.venv\Scripts\python.exe d:\ATLAS\scripts\run_playwright_e2e.py` (Ports `3005`/`8085`, `e2e_test_temp.db`) | **29 passed, 0 failed, 0 skipped** (`1.1m`) | `aws_and_cicd_features.spec.ts` (2 — AWS STS Connection, CloudWatch unavailable disclosure, Cost Billing panel, Security source filter, Policy bar, mobile `390px` drawer & zero-overflow check, Security API error state, `DEMO MODE` badge), `chaos_execution.spec.ts` (2), `cost.spec.ts` (4), `dashboard.spec.ts` (4), `full_workflow.spec.ts` (1), `guided_demo.spec.ts` (1 — Steps 1–9 + all sidebar links & `ModuleGuide` on `/settings`), `infrastructure_drilldown.spec.ts` (1), `interactive_controls.spec.ts` (1), `passports.spec.ts` (4), `resilience_debt.spec.ts` (5), `security_resolve.spec.ts` (1), `simulator.spec.ts` (3). |
| **Docker Compose Configuration Validation** | `docker-compose -f d:\ATLAS\docker-compose.yml config -q` | **PASS** (`exit 0`) | Validated compose service graph (`postgres`, `redis`, `backend`, `worker`, `frontend`, `prometheus`, `grafana`). *(Note: standalone `docker-compose.exe` succeeded; `docker compose` v2 CLI subcommand is not installed in the sandbox.)* |
| **Secret Exposure & Gitignore Audit** | `git check-ignore .env` + frontend `SECRET_KEY`/`SIGNING_KEY`/`AKIA`/`PRIVATE KEY` scan | **PASS** (`0` matches in `frontend/src`, `.env` ignored) | Verified `.env` excluded from Git and zero signing keys or secrets present in frontend bundle source. |
| **PowerShell Setup/Launcher Syntax** | `[System.Management.Automation.Language.Parser]::ParseFile(...)` | **3/3 OK** | Verified syntax of `scripts/setup_windows.ps1`, `start_atlas.ps1`, `stop_atlas.ps1`. |

---

## 2. Key Bugs Caught and Fixed During Verification

1. **FastAPI `require_role` Crash** (`backend/app/api/routes/auth.py`): Baseline `async def require_role` crashed FastAPI route registration (`TypeError`). Fixed to synchronous `def require_role`.
2. **Frontend Build Blocker** (`frontend/src/utils/index.ts`): Added missing `formatLocalDateTime` export required by `SecurityPage.tsx`.
3. **Change Detail Missing `passport` Field** (`backend/app/schemas/__init__.py`): `ChangeRequestDetail` omitted `passport` and `AssessmentResponse` omitted `dependency_graph`, causing `passports.spec.ts` (`81`, `115`) to fail until fixed.
4. **Playwright Cost Error Intercept Timeout** (`frontend/src/pages/CostPage.tsx`, `services/api.ts`): Removed redundant default `?region=us-east-1` query parameter and set `retry: false` so `500` API failures surface immediately.
5. **Snapshot Graph Cycle Closing Articulation Point** (`backend/app/services/graph/dependency_graph.py`): Removed synthetic `"aws_security_group": ["aws_vpc"]` heuristic fallback rule (keeping explicit `vpc_id` references intact), restoring expected 5-edge snapshot chokepoint detection in `infrastructure_drilldown.spec.ts`.
6. **Strict-Mode Text Collision & DB-Order Isolation** (`CostPage.tsx`, `SimulatorPage.tsx`, `resilience_debt.spec.ts`): Cleaned `ModuleGuide` titles so Playwright strict locators match unambiguously and kept `resilience_debt` E2E ordering independent after earlier tests create Scenario B debt.

---

## 3. Checks Not Executed Live (Environment Constraints)

- **Chaos Mode B Live Container Stress**: Local Docker daemon was unavailable in the sandbox environment; Mode B availability check and `503` fail-closed handling were verified instead.
- **Python `ruff` / `mypy` / `pytest` CLI**: Not installed in `d:\ATLAS\.venv`; backend checks ran via Python `unittest` (`scripts/run_tests.py`) and `httpx` ASGITransport.
- **Live AWS Discovery / Pricing API / Cost Explorer / CloudWatch**: `boto3` is not installed and no AWS IAM credentials exist in the local environment; AWS client factory, STS `AssumeRole`, paginated resource discovery, CloudWatch metrics, Cost Explorer billing, and `AWS-SEC-001`..`005` security posture rules were executed and verified using strict mock injections (`IMPLEMENTED BUT NOT LIVE-VERIFIED`).
