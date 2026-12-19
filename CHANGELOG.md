# Changelog

All notable upgrades made during the ATLAS Codebase Audit, Functional Upgrade, Real Implementation & Beginner-Friendly Product Transformation.

## [2.1.0] - 2026-12-19

### Added
- **Read-Only AWS STS & Discovery Integration**: Added `AWSConnection` model + reversible Alembic migration `004_aws_connections`, `backend/app/services/aws/` (`client_factory.py`, `discovery_service.py`, `security_auditor.py`), `/api/v1/aws/connections*` routes (rejecting permanent keys via `extra="forbid"`), and **AWS Connection** tab on `InfrastructurePage.tsx`. *(Implemented and mock-verified; live AWS account execution requires `boto3` + IAM role.)*
- **CI/CD Terraform Governance Gate**: Added `POST /api/v1/ci/evaluate` (`backend/app/api/routes/ci.py`), `scripts/atlas_ci_gate.py`, and `.github/workflows/atlas-gate.yml` returning PASS/BLOCK exit codes and uploading Passports without invoking `terraform apply`.
- **Provider-Based Cost Intelligence & Actual Billing Hook**: Added `pricing_providers.py` (`STATIC CATALOG ESTIMATE`, `AWS PRICING API ESTIMATE`, `ACTUAL AWS BILLING DATA`), `GET /api/v1/cost/actual-billing`, explicit `ESTIMATED`/`ZERO_FIXED_COST`/`UNKNOWN` badges, and `CostPage.tsx` billing panel.
- **CloudWatch Provider & Prometheus Live Metrics**: Added `CloudWatchMetricsProvider` (`LIVE METRICS` vs `UNAVAILABLE METRICS`) and live request/error/duration instrumentation on `/metrics`.
- **Authoritative Risk & Governance Policy + Synchronized Passports**: Added `backend/app/core/policy.py`, `GET /api/v1/governance/policy`, `policy` banner in `GovernancePage.tsx`, and aligned JSON/PDF Passport outputs (`ISSUED != DEPLOYED`, findings, resources, governance gate).
- **Integration Docs & Expanded E2E Coverage**: Added `docs/AWS_INTEGRATION.md`, `docs/TERRAFORM_WORKFLOW.md`, `docs/GITHUB_ACTIONS_INTEGRATION.md`, and `frontend/tests/e2e/aws_and_cicd_features.spec.ts` (`40` backend tests, `5` Vitest, `28` Playwright E2E passing).

### Changed & Hardened
- Added brute-force login rate limiting (`>= 60/min` -> `429`) in `backend/app/main.py` and finding deduplication + `detection_source` filtering in `analyzer.py` / `security.py`.

## [2.0.0] - 2026-12-18

### Fixed (Critical Baseline Regressions & Security Gaps)
- **FastAPI RBAC Dependency**: Changed `async def require_role` to synchronous factory `def require_role` in `backend/app/api/routes/auth.py` (fixed startup `TypeError` crash on 40+ endpoints).
- **Frontend Compile Blocker**: Added missing `formatLocalDateTime` helper export in `frontend/src/utils/index.ts`.
- **Vite API Proxy Target**: Fixed fallback backend proxy target from port `:8000` to `:8080` in `frontend/vite.config.ts`.
- **Graph All-to-All Edge Explosion & Connected Components**: Fixed heuristic edge fan-out and switched NetworkX `connected_components` -> `weakly_connected_components` for directed graphs in `backend/app/services/graph/dependency_graph.py`.
- **Cost Parse Gap & Unpriced Labeling**: Fixed `CostIntelligenceEngine` attribute lookup (`before_config` / `after_config`) for real `create`/`delete` Terraform plans, added regional multipliers & hourly calculations, and prevented unknown rates from displaying as confirmed `$0`.
- **Tenant Isolation**: Enforced strict `tenant_id` filtering across assessments, graph queries, chaos experiments/objectives/recovery, security findings, resilience debt, governance approvals, memory history/comparisons, and dashboard stats (returning `404` on cross-tenant access).
- **Governance Dual-Approval State Machine**: Allowed `"issued"` and `"approved"` Passports cleanly, removed nested transaction failure in `governance.py`, and unified threshold logic (`risk_score >= 30` or `high`/`critical` -> `2` distinct reviewers; `< 30` -> `1` reviewer).
- **Chaos Bypass Closure**: Removed client-supplied `authorized_sandbox_override` bypass in `chaos.py` and prevented Playwright from hitting persistent database files in `frontend/playwright.config.ts`.

### Added
- **Beginner Experience (`/welcome`)**: Added interactive Welcome Screen + 9-Step Guided Demo + `TermTooltip` plain-English glossary across core UI pages.
- **Built-in Demo Scenarios A–E**: Added five reproducible AWS VPC Terraform plans (`backend/app/services/demo_scenarios.py`, `GET /api/v1/changes/scenarios`, Scenarios A–E buttons in `ChangesPage.tsx`).
- **Deployment Governance UI (`/governance`)**: Full Deployment Eligibility Gate, approval/rejection form, dual-reviewer feedback, and persistent audit table.
- **Infrastructure Memory & Audit Trail APIs**: Added `/api/v1/memory/history`, `/api/v1/memory/compare`, `/api/v1/memory/audit-events`, plus Searchable Memory & Audit tabs in `InfrastructurePage.tsx`.
- **Passport PDF Export & Tamper Verification Demo**: Added pure-Python PDF-1.4 renderer (`render_passport_pdf`), `GET /api/v1/passports/{id}/pdf`, `POST /api/v1/passports/{id}/verify-tamper`, and corresponding UI controls in `PassportsPage.tsx`.
- **Chaos Mode A vs Mode B Separation**: Added `GET /api/v1/chaos/sandbox-status`, `GET/POST /api/v1/chaos/objectives`, `POST /api/v1/chaos/experiments/{id}/abort`, disposable Alpine Docker sandbox runner, and Mode A confirmation UX.
- **Windows Onboarding Scripts**: Added `scripts/setup_windows.ps1`, `start_atlas.ps1`, `start_atlas.bat`, and `stop_atlas.ps1`.
- **Expanded Automated Tests & Documentation**: Added HTTP `ASGITransport` integration pipeline in `scripts/run_tests.py`, Vitest tests (`frontend/src/tests/atlas.test.tsx`), Playwright E2E `full_workflow.spec.ts`, and 10 comprehensive documentation files under `README.md` & `docs/`.

