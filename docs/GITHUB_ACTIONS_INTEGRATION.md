# ATLAS CI/CD & GitHub Actions Architecture Guide

ATLAS uses **two separate GitHub Actions workflows** plus **platform-managed deployments** on Cloudflare Pages (frontend) and Render (backend).

> **Key Accuracy Fact**: GitHub Actions runs **CI verification checks** (`ci.yml`) and **PR Terraform governance gating** (`atlas-gate.yml`). GitHub Actions does **not** deploy application containers to Render or static assets to Cloudflare Pages.

---

## 1. End-to-End CI/CD Flow

```mermaid
flowchart LR
    Commit["Git Push / Pull Request"] -->|"push (main, master, develop, feature/**) or PR (main, master)"| CI["ci.yml (Verification Pipeline)"]
    Commit -->|"PR touching infra/**/*.tf, terraform/**/*.tf, **/*.tfplan.json or manual trigger"| Gate["atlas-gate.yml (Terraform Governance Gate)"]

    subgraph BackendCI["backend-lint-and-test (Parallel Job - Postgres 15 & Redis 7 services defined; unit tests use SQLite)"]
        B1["pip install -r backend/requirements.txt"] --> B2["ruff check app"] --> B3["pytest -v app/tests/unit (--cov-fail-under=60)"]
    end

    subgraph FrontendCI["frontend-check (Parallel Independent Job - Node 20 + pnpm 9)"]
        F1["pnpm install --frozen-lockfile"] --> F2["pnpm run typecheck (tsc --noEmit)"] --> F3["pnpm exec vitest run src/tests/atlas.test.tsx"] --> F4["pnpm run build (Vite dist/)"]
    end

    CI --> BackendCI
    CI --> FrontendCI
    Gate -->|"atlas_ci_gate.py (Bearer ATLAS_API_TOKEN) -> POST /api/v1/ci/evaluate"| API["Render Backend API"]
    API -->|"exit 0 (PASS / warn-only), exit 1 (BLOCK or runtime/auth/network exception), exit 2 (input file or HTTP error)"| Artifact["Workflow Artifact: atlas-passport.json"]

    Commit -.->|"Platform Integration / Manual Deploy (Independent of GitHub Actions)"| Render["Render: alembic upgrade head + uvicorn (--workers 1)"]
    Commit -.->|"Platform Integration / Manual Deploy (Independent of GitHub Actions)"| CFPages["Cloudflare Pages: pnpm run build -> dist/"]
```

---

## 2. Workflow 1 — Continuous Integration ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml))

- **Workflow Name**: `ATLAS Continuous Integration & Verification`
- **Triggers**:
  - `push` to branches `main`, `master`, `develop`, and `feature/**`
  - `pull_request` targeting `main` and `master`

### Backend CI Job (`backend-lint-and-test`, `ubuntu-latest`, Python `3.11`)
1. Defines `postgres:15-alpine` and `redis:7-alpine` service containers with health checks and passes their URLs via environment variables.
2. Installs pinned Python packages (`pip install -r requirements.txt` inside `backend/`).
3. Runs **`ruff check app`** (fails on any Python lint violation).
4. Runs **`pytest -v app/tests/unit`** with `ENVIRONMENT=test` (`backend/pyproject.toml` enforces minimum `60%` coverage via `--cov=app --cov-fail-under=60`). **Note**: Current unit tests spin up isolated temporary SQLite databases internally—this step does not execute live PostgreSQL integration tests.

### Frontend CI Job (`frontend-check`, `ubuntu-latest`, Node `20`, `pnpm` `9`)
1. Installs locked dependencies cleanly with **`pnpm install --frozen-lockfile`**.
2. Runs TypeScript compiler check: **`pnpm run typecheck`** (`tsc --noEmit`).
3. Runs Vitest unit tests: **`pnpm exec vitest run src/tests/atlas.test.tsx`**.
4. Verifies production bundle output: **`pnpm run build`** (`tsc && vite build`).

### What Happens When Any Check Fails?
- Both `backend-lint-and-test` and `frontend-check` define no `needs:` dependency, so they execute independently in parallel. If one fails, the workflow run is marked failed, **but the sibling job continues running independently and is not automatically canceled**.
- Neither job uses `continue-on-error`; a failed check prevents PR merging **only when branch protection rules or repository rulesets require that status check**.

### Current CI Scope Note
The following checks are **not** executed automatically inside `ci.yml` today (run locally instead):
- `authLifecycle.test.ts` and `settingsCreateUser.test.tsx` (pass locally with `pnpm exec vitest run`)
- ESLint (`pnpm run lint` lacks an ESLint v9 flat config file)
- `scripts/run_tests.py` (Python unittest integration suite) and `frontend/tests/e2e/` (Playwright suite)
- Live PostgreSQL Alembic migration smoke checks (`alembic upgrade head`)

---

## 3. Workflow 2 — Pre-Deployment Governance Gate ([`.github/workflows/atlas-gate.yml`](../.github/workflows/atlas-gate.yml))

This workflow shows how teams use ATLAS as an automated pre-apply Terraform gate inside CI/CD without running `terraform apply`:

- **Triggers**:
  - `pull_request` modifying `infra/**/*.tf`, `terraform/**/*.tf`, or `**/*.tfplan.json`
  - `workflow_dispatch` with input `plan_path` (defaults to `scripts/sample_terraform_plan.json`)
- **Runner**: Installs `httpx` on Python `3.11` and executes [`scripts/atlas_ci_gate.py`](../scripts/atlas_ci_gate.py) targeting `POST /api/v1/ci/evaluate`.
- **Required GitHub Repository Secrets & Authorization**:
  - `ATLAS_API_URL`: Base HTTPS URL of the running ATLAS backend (e.g., `https://atlas-api-dqfn.onrender.com`)
  - `ATLAS_API_TOKEN`: Pre-issued static Bearer JWT submitted directly as `Authorization: Bearer <token>` (no refresh-token rotation in CI). `POST /api/v1/ci/evaluate` enforces `require_role("admin", "engineer", "reviewer")` and checks `current_user.role == admin` whenever `auto_generate_passport=true` (the `atlas_ci_gate.py` default).
- **PASS / BLOCK Exit Behavior (`scripts/atlas_ci_gate.py`)**:
  - Prints risk score, findings count, monthly cost delta, approval quota, and blocking reasons.
  - Uploads `atlas-passport.json` as an Actions artifact (`if: always()`).
  - Exits **`0`** when `gate_status == "PASS"` (or `--allow-warn-only` is passed).
  - Exits **`1`** when Governance returns `BLOCK` (or on unhandled runtime/auth/network exception).
  - Exits **`2`** when the local `--plan` file is missing or `/api/v1/ci/evaluate` returns an HTTP status outside `200`/`201`.
  - **PR Merge Blocking**: A failing `atlas-gate.yml` check prevents merging into protected branches **only** when GitHub branch protection rules or repository rulesets require `Evaluate Infrastructure Consequences (No Apply)`. Never invokes `terraform apply`.

### Local CLI Dry-Run Example

```powershell
$env:ATLAS_API_URL = "http://127.0.0.1:8080"
$env:ATLAS_CI_EMAIL = "admin@atlas.local"
$env:ATLAS_CI_PASSWORD = "<local-dev-password>"

.\.venv\Scripts\python.exe scripts\atlas_ci_gate.py `
  --plan scripts\sample_terraform_plan.json `
  --title "Local Dry Run Gate" `
  --passport-out atlas-passport.json
```

---

## 4. Automated vs. Manual Steps Summary

| Activity | Automated or Manual? | Responsible Mechanism |
|---|---|---|
| Lint, Pytest unit suite, `tsc`, `atlas.test.tsx`, Vite build | **Automated** (on Git push/PR) | `.github/workflows/ci.yml` |
| Terraform Plan JSON risk & passport gate | **Automated** (on TF PR / dispatch) | `.github/workflows/atlas-gate.yml` + `scripts/atlas_ci_gate.py` |
| Render Docker build, `alembic upgrade head`, Uvicorn start | **Platform-managed** (on Render deploy) | Render Web Service (`backend/Dockerfile`) |
| Cloudflare Pages static Vite build & CDN publish | **Platform-managed** (on Pages deploy) | Cloudflare Pages (`pnpm run build` -> `dist/`) |
| Initial production Admin creation (`bootstrap_admin`) | **Manual** (one-time operator step) | `python -m app.cli.bootstrap_admin --hash-only` + Render env vars |
| Remaining Vitest files & Playwright E2E suite | **Manual / Local** | `pnpm exec vitest run`, `scripts/run_playwright_e2e.py` |
