# ATLAS — Automated Testing & Verification Strategy

## 1. Testing Pyramid

1. **Backend Lint & Static Analysis (`Ruff`)**:
   - `ruff check app` (rules `E`, `F`, `I`, `N`, `W`, `UP`, `target-version = "py311"` configured in [`backend/pyproject.toml`](../backend/pyproject.toml)).
2. **Backend Unit & Security Regression Tests (`Pytest`)**:
   - Located in [`backend/app/tests/unit/`](../backend/app/tests/unit/) (`13` test files, `72` tests) covering Terraform parser/redaction, NetworkX & snapshot graphs, Phase 2–5 security hardening (cross-tenant isolation, token revocation, Fernet encryption, rate limits, prod config validators), RBAC, admin bootstrap, and Phases 3–4 functional/AWS mock integrations.
   - Enforces `--cov-fail-under=60` in `pyproject.toml`. All DB tests run in isolated temp SQLite files without mutating `data/atlas_persistent.db`.
3. **Backend API Integration Suite (`unittest` + `httpx.ASGITransport`)**:
   - [`scripts/run_tests.py`](../scripts/run_tests.py) executes end-to-end API scenarios A–E against fast ASGI test fixtures.
4. **Frontend TypeScript, Vitest & Build Verification**:
   - `pnpm run typecheck` (`tsc --noEmit`) across all 14 pages, shared components (`ErrorBoundary`, `ModuleGuide`, `TermTooltip`), Zustand auth store, and Axios client.
   - `pnpm exec vitest run` runs `3` Vitest suites (`25` tests total):
     - `src/tests/atlas.test.tsx` (`10` tests — glossary components, graph layout, error formatting, nav filtering)
     - `src/tests/authLifecycle.test.ts` (`6` tests — logout clearing tokens, 401 refresh rotation, single-flight coalescing)
     - `src/tests/settingsCreateUser.test.tsx` (`9` tests — HTTP `422` validation mapping, inline field placement, form state preservation, Engineer creation, `ErrorBoundary` fallback)
   - `pnpm run build` validates Vite bundling into `frontend/dist/`.
5. **Isolated Playwright E2E Browser Suite (`frontend/tests/e2e/`)**:
   - `14` Playwright `.spec.ts` specs orchestrated by [`scripts/run_playwright_e2e.py`](../scripts/run_playwright_e2e.py) on dedicated ports `3005`/`8085` against a throwaway SQLite DB (`setup_e2e_db.py` / `teardown_e2e_db.py`).

---

## 2. Commands Executed Locally vs. GitHub Actions CI

| Check | Local Command | Executed by `.github/workflows/ci.yml`? |
|---|---|---|
| Ruff linting | `ruff check app` | Yes |
| Pytest unit & security tests | `pytest -v app/tests/unit` | Yes (defines `postgres:15-alpine` & `redis:7-alpine` service containers; current tests use isolated temp SQLite DBs, not Postgres integration tests) |
| TypeScript compile check | `pnpm run typecheck` | Yes |
| Vitest `atlas.test.tsx` | `pnpm exec vitest run src/tests/atlas.test.tsx` | Yes |
| Vitest full suite (`25` tests) | `pnpm exec vitest run` | Partial (`ci.yml` targets `atlas.test.tsx` only) |
| Vite production build | `pnpm run build` | Yes |
| Unittest ASGI integration (`run_tests.py`) | `python scripts/run_tests.py` | Manual / local |
| Playwright E2E specs | `python scripts/run_playwright_e2e.py` | Manual / local |
