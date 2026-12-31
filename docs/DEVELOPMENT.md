# ATLAS — Developer Setup & Workflow Guide

## 1. Local Environment Prerequisites

- **Python**: `3.11+`
- **Node.js**: `20.x` (matched by GitHub Actions) with **`pnpm` (`9.x`)**
- **Docker Desktop** *(optional — only needed for Docker Compose stack or Chaos Mode B container tests)*

---

## 2. Backend Local Development (Port `8080` — Matches Frontend Vite Proxy)

```powershell
# Recommended one-command Windows bootstrap from repo root:
.\scripts\setup_windows.ps1

# Or manual virtual environment & server startup:
cd d:\ATLAS
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

cd d:\ATLAS\backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

*(Note: Running via `docker-compose.yml` exposes the backend on port `8000` with `VITE_API_URL=http://localhost:8000`, while direct local runs use `127.0.0.1:8080` to match `frontend/vite.config.ts`.)*

---

## 3. Frontend Local Development (Port `3000`)

```powershell
cd d:\ATLAS\frontend

# Install locked dependencies
pnpm install --frozen-lockfile

# Start Vite development server (proxies /api -> http://127.0.0.1:8080)
pnpm run dev
```

Open **`http://localhost:3000/login`** (or use `.\start_atlas.ps1` / `.\stop_atlas.ps1` from repo root).

---

## 4. Running Linters, Typechecks & Automated Tests

All backend unit/security tests create isolated temporary SQLite databases and preserve `data/atlas_persistent.db`:

```powershell
# Backend lint + full Pytest suite (requires 60%+ coverage)
cd d:\ATLAS\backend
..\.venv\Scripts\ruff.exe check app
..\.venv\Scripts\pytest.exe -v app/tests/unit

# Integration suite over ASGI
cd d:\ATLAS
.\.venv\Scripts\python.exe scripts\run_tests.py

# Frontend TypeScript check, Vitest suite & Vite build
cd d:\ATLAS\frontend
pnpm run typecheck
pnpm exec vitest run
pnpm run build
```
