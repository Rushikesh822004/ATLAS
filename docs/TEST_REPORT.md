# ATLAS Executed Test & Verification Report

This report records the **latest verified checks executed on December 25, 2026** alongside the preserved **December 19, 2026** full E2E baseline archive. All test runs used isolated temporary databases; `data/atlas_persistent.db` remained unchanged (`SHA-256: 5989F67C4359BAA69ADBFBB9FB3C9624810ADE9B3D77146AED9CE594C223C7B0`).

---

## 1. Latest Executed Verification Snapshot (December 25, 2026 — Branch HEAD `5753d73`)

| Check | Exact Command | Result | Scope & Evidence |
|---|---|---|---|
| **Backend Ruff Lint** | `cd backend; ..\.venv\Scripts\ruff.exe check app` | **PASS** (`0` errors) | Full lint check across `backend/app/` (`All checks passed!`). |
| **Backend Pytest Suite** | `cd backend; ..\.venv\Scripts\pytest.exe -q` | **72 passed, 0 failed** (`42.34s`) | **79.90%** statement coverage across `13` unit & security modules (`test_admin_bootstrap.py`, `test_all_modules_coverage.py`, `test_aws_snapshot_graph.py`, `test_dependency_graph.py`, `test_phase2_security.py`, `test_phase3_fixes.py`, `test_phase4_integrations.py`, `test_phase5a_prod_config.py`, `test_phase5b_auth_revocation.py`, `test_phase5d_encryption_and_isolation.py`, `test_phase5e_api_hardening.py`, `test_rbac.py`, `test_terraform_parser.py`). |
| **Frontend TypeScript** | `cd frontend; pnpm run typecheck` (`tsc --noEmit`) | **PASS** (`0` errors) | Verified across `App.tsx`, `ErrorBoundary.tsx`, `SettingsPage.tsx`, all 14 pages, API client, and Vitest files. |
| **Frontend Vitest Suite** | `cd frontend; pnpm exec vitest run` | **25 passed, 0 failed** (`5.79s`) | `src/tests/authLifecycle.test.ts` (`6`), `src/tests/settingsCreateUser.test.tsx` (`9`), `src/tests/atlas.test.tsx` (`10`). *(Runs without `jsdom` via `renderToStaticMarkup` and direct action/store tests.)* |
| **Frontend Production Build** | `cd frontend; pnpm run build` | **PASS** (`11.11s`) | Bundled `2453` modules cleanly into `frontend/dist/`. |
| **Live Production Reachability (Read-Only GET)** | `GET https://atlas-87r.pages.dev` & `curl https://atlas-api-dqfn.onrender.com/api/v1/health` | **PASS (`HTTP 200`)** | Cloudflare Pages served frontend `200`; Render backend returned `{"status":"healthy","environment":"production","services":{"database":{"status":"healthy","latency_ms":7.79}}}` after cold-start wake (`34s`). |
| **Repo Git Secret & DB Integrity Check** | `git ls-files` + `SHA-256` on `data/atlas_persistent.db` | **PASS** | Zero `.env` or `.db` files tracked in Git history; persistent DB checksum unchanged before/after Pytest. |

---

## 2. Suites Not Re-Executed on December 25, 2026 *(Verified in December 19 Archive)*

The following longer/browser-based suites were executed previously on December 19, 2026 (`A2916D...` DB baseline), **not** re-run during the December 25 documentation audit:
- **Python `unittest` Integration Suite (`scripts/run_tests.py`)**: `40 passed, 0 failed` (`15.962s` on Dec 19).
- **Playwright End-to-End Browser Suite (`scripts/run_playwright_e2e.py`, ports `3005`/`8085`)**: `29 passed, 0 failed` across 12 specs on Dec 19 (`frontend/tests/e2e/` now holds `14` spec files, with `auth_lifecycle.spec.ts` & `rbac.spec.ts` added later).
- **Alembic Reversible Migration Checks & Docker Compose Validation**: Verified manually during Phase 2–5 rollouts (`docker-compose.yml` & `docker-compose.prod.yml` config checks; local `atlas_persistent.db` migrated cleanly to `006_aws_enc_tenant_iso`).

---

## 3. Environment & Coverage Constraints Disclosed Honestly

- **Mode B Chaos Container**: Requires a local Docker daemon (`docker` CLI / Linux containers); when unavailable, backend fail-closes with `503`.
- **Live AWS APIs**: Boto3 STS/Discovery/CloudWatch/Cost Explorer paths are verified via unit mocks in automated suites; live AWS runs depend on valid IAM Role ARNs and permissions.
- **Zero Postgres Integration Runs in `app/tests/unit`**: All 72 Pytest tests execute against temp SQLite DBs; `backend/app/tests/integration/` currently contains `0` files.
- **Frontend Test Environment**: Vitest executes in Node without `jsdom`, testing static markup rendering and controller/store logic rather than browser DOM event simulation (browser DOM testing lives in `frontend/tests/e2e/`).
