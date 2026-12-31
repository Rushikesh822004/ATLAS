# Changelog

All notable upgrades and security/deployment milestones for the **ATLAS** platform are documented here.

## [2.2.0] - 2026-12-25

### Security Hardening & Database Isolation (Phase 5)
- **Production Fail-Closed Config (`backend/app/core/config.py`, `main.py`, `docker-compose.prod.yml`)**: Enforced >= 32-char distinct secrets (`SECRET_KEY`, `ATLAS_IDEMPOTENCY_SECRET`, `ATLAS_PASSPORT_SECRET_KEY`, `ATLAS_DATA_ENCRYPTION_KEY`), rejected `DEBUG=True` and wildcard CORS in production, disabled `/api/docs`/`/api/redoc`/`/api/openapi.json` in production, added HSTS/CSP/`Referrer-Policy`/`Permissions-Policy`, gated `/metrics` behind Admin JWT or `ATLAS_METRICS_TOKEN`, and isolated internal Postgres/Redis networks in `docker-compose.prod.yml`.
- **Distributed Rate Limiting (`backend/app/core/rate_limit.py`)**: Redis-backed rate limiting with bounded-TTL in-memory fallback protecting login, refresh, change-password, plan upload, and AWS discovery routes.
- **Session Revocation & Single-Flight Refresh (`auth.py`, `frontend/src/services/api.ts`, `store.ts`)**: Hardened `POST /api/v1/auth/logout` (`all_sessions` user cutoffs + token family revocation) and implemented single-flight 401 token refresh rotation and clean logout storage cleanup in frontend.
- **Fernet Encryption & Explicit Tenant Isolation (Migration `006_aws_enc_tenant_iso`)**: Encrypted AWS STS External IDs with `ATLAS_DATA_ENCRYPTION_KEY` (`backend/app/core/encryption.py`) and added indexed `tenant_id` columns + backfills across `security_findings`, `chaos_experiments`, `simulation_scenarios`, `recovery_objectives`, `resilience_debt`, and `audit_events`.

### Production Deployment, Admin Bootstrap & Frontend Reliability
- **Render + Neon PostgreSQL + Cloudflare Pages Support**: Normalized `postgres://` / `postgresql://` URLs with TLS (`ssl="require"`) for `asyncpg` and `psycopg2` Alembic runs (`config.py`, `database.py`, `migrations/env.py`), with non-root single-worker container startup (`backend/Dockerfile`).
- **One-Time Production Admin Bootstrap (`backend/app/cli/bootstrap_admin.py`)**: Added interactive CLI (`--hash-only`) and PostgreSQL advisory-locked (`728391045`) env-gated bootstrap accepting cost-12 bcrypt hashes and refusing execution once any user exists.
- **Frontend Black-Screen Fix & Inline Validation (`SettingsPage.tsx`, `ErrorBoundary.tsx`, `App.tsx`, `utils/index.ts`)**: Wrapped routes in a reusable `ErrorBoundary`, fixed Pydantic HTTP `422` validation crash (`getApiErrorMessage` + `parseCreateUserApiError`), added inline field errors and password complexity requirements inside **Create Tenant User**, and added `settingsCreateUser.test.tsx` (`9` Vitest tests, `25` frontend tests total).
- **Documentation & GitHub Professionalization**: Updated `README.md` (with CI workflow & deployment architecture diagrams, verified live links, and 29 structured sections) and synchronized `docs/*` with current source code and test suites (`72` Pytest tests, `79.90%` coverage, Ruff clean).

## [2.1.0] - 2026-12-19

### Added
- **Read-Only AWS STS & Discovery Integration**: Added `AWSConnection` model + reversible Alembic migration `004_aws_connections`, `backend/app/services/aws/`, `/api/v1/aws/connections*` routes (rejecting permanent keys via `extra="forbid"`), and **AWS Connection** tab on `InfrastructurePage.tsx`.
- **CI/CD Terraform Governance Gate**: Added `POST /api/v1/ci/evaluate` (`backend/app/api/routes/ci.py`), `scripts/atlas_ci_gate.py`, and `.github/workflows/atlas-gate.yml` returning PASS/BLOCK exit codes without invoking `terraform apply`.
- **Provider-Based Cost Intelligence & Actual Billing Hook**: Added `pricing_providers.py`, `GET /api/v1/cost/actual-billing`, and `CostPage.tsx` billing panel.
- **CloudWatch Provider & Prometheus Live Metrics**: Added `CloudWatchMetricsProvider` (`LIVE METRICS` vs `UNAVAILABLE METRICS`) and live counters on `/metrics`.
- **Authoritative Risk & Governance Policy + Synchronized Passports**: Added `backend/app/core/policy.py`, `GET /api/v1/governance/policy`, and aligned JSON/PDF Passport outputs.

## [2.0.0] - 2026-12-18

### Fixed & Added
- Fixed `require_role` dependency registration in `auth.py`, `formatLocalDateTime` build blocker, Vite proxy target (`:8080`), NetworkX directed component & SPOF analysis, `terraform_parser` `before_config`/`after_config` preservation, tenant isolation across core tables, dual-approval governance state machine, and chaos bypass prevention.
- Added `/welcome` 9-step Guided Demo, Scenarios A–E, `/governance` UI, `/memory` history/compare/audit APIs, Passport PDF-1.4 export & `/verify-tamper`, Mode A/Mode B Chaos controls, Windows onboarding scripts, and Playwright E2E suite.

## [1.1.0] & [1.0.0] - 2026-10-30

- Initial platform foundation: 14–19 SQLAlchemy models, JWT/RBAC foundation, React 18 SPA, Terraform Plan parser, NetworkX dependency graph, consequence/simulation/cost/chaos/recovery/passport/governance service engines.
