# ATLAS — Deployment & Production Architecture Guide

ATLAS is currently deployed using a free-tier hosting architecture (**Cloudflare Pages + Render Free + Neon PostgreSQL**) and also ships container configurations (`docker-compose.yml` / `docker-compose.prod.yml`) for self-hosted Docker environments.

> **Important Repository Note**: While empty placeholder folders exist under `infra/terraform/`, there are no `.tf` IaC templates stored in the repository. Production deployments use Render + Cloudflare Pages + Neon or Docker Compose directly.

---

## 1. Current Production Architecture (Verified Live)

```mermaid
flowchart LR
    Browser["User Browser"] -->|HTTPS| CF["Cloudflare Pages (frontend/dist via pnpm run build) -> atlas-87r.pages.dev"]
    CF -->|"REST /api/v1/* (VITE_API_URL)"| Render["Render Free Web Service (backend/Dockerfile, Uvicorn --workers 1) -> atlas-api-dqfn.onrender.com"]
    Render -->|"asyncpg + TLS / psycopg2 (Alembic)"| Neon[("Neon Serverless PostgreSQL")]
    Render -.->|"Optional Read-Only STS AssumeRole"| AWS["Customer AWS Account"]
```

- **Live Frontend**: [`https://atlas-87r.pages.dev`](https://atlas-87r.pages.dev) (Cloudflare Pages)
- **Live API Health Probe**: [`https://atlas-api-dqfn.onrender.com/api/v1/health`](https://atlas-api-dqfn.onrender.com/api/v1/health)
- **Platform Deployment Model**: **Not** deployed by GitHub Actions workflows. Cloudflare Pages and Render deploy from their configured Git integration / manual platform deploys, while `.github/workflows/ci.yml` handles CI verification checks.

---

## 2. Production Component Configuration

### Frontend (Cloudflare Pages)
- **Root directory**: `frontend`
- **Build command**: `pnpm run build`
- **Build output directory**: `dist`
- **Required build-time environment variable**:
  - `VITE_API_URL=https://atlas-api-dqfn.onrender.com` (frontend client appends `/api/v1` automatically in `frontend/src/services/api.ts`).

### Backend Container (Render Free Web Service)
`backend/Dockerfile` builds as non-root user `atlas` (`python:3.11-slim`), exposes `${PORT:-8000}`, and launches:
```sh
alembic -c alembic.ini upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1
```
- **Cold-Start Behavior**: Render Free spins down inactive containers; the first request after idle typically takes ~30–40 seconds to boot and respond.
- **Single Worker**: `--workers 1` keeps RAM usage well within Render Free's 512 MB tier.
- **Rate Limiter without Redis**: When Redis is omitted or unreachable on the free tier, `backend/app/core/rate_limit.py` automatically falls back to a bounded in-memory sliding counter (`max_memory_keys=10_000`) with bounded TTL.
- **Security Restrictions Enabled Automatically (`ENVIRONMENT=production`)**:
  - Swagger UI (`/api/docs`), ReDoc (`/api/redoc`), and OpenAPI schema (`/api/openapi.json`) are disabled (`None`).
  - `/metrics` requires either `ATLAS_METRICS_TOKEN` (`Bearer` or `X-Metrics-Token`) or an authenticated `admin` JWT.
  - `backend/app/core/config.py` fails startup immediately if `DEBUG=True`, any secret uses development defaults, any key `< 32` chars, or any two keys (`SECRET_KEY`, `ATLAS_IDEMPOTENCY_SECRET`, `ATLAS_PASSPORT_SECRET_KEY`, `ATLAS_DATA_ENCRYPTION_KEY`) are identical, or if `CORS_ORIGINS` contains `*`.

### Database (Neon PostgreSQL)
- **URL Handling**: `backend/app/core/config.py` automatically converts `postgres://` / `postgresql://` / `postgresql+psycopg2://` in `DATABASE_URL` into `postgresql+asyncpg://`, strips query params unsupported by `asyncpg` (`sslmode`, `channel_binding`, `ssl`), enables TLS (`asyncpg` `ssl`) automatically for `sslmode=require` or `*.neon.tech` hosts, and derives `postgresql+psycopg2://` for Alembic (`sync_database_url`).
- **Connection Pool**: `pool_size=10`, `max_overflow=20`, `pool_pre_ping=True` (`backend/app/core/database.py`).

---

## 3. Mandatory Production Environment Variables

Configure these safely in your hosting platform secret store (never commit `.env` or secret files):

- `ENVIRONMENT=production`
- `DEBUG=false`
- `DATABASE_URL` — Neon connection string (`?sslmode=require`)
- `SECRET_KEY` — >= 32-character random secret (JWT signing)
- `ATLAS_IDEMPOTENCY_SECRET` — Distinct >= 32-character secret
- `ATLAS_PASSPORT_SECRET_KEY` — Distinct >= 32-character secret
- `ATLAS_DATA_ENCRYPTION_KEY` — Distinct 32-byte URL-safe base64 Fernet key (required both at runtime and by Alembic migration `006`)
- `CORS_ORIGINS` — Comma-separated exact frontend origins (e.g., `https://atlas-87r.pages.dev`)
- `ATLAS_ALLOW_AMBIENT_IAM=false`
- `ATLAS_METRICS_TOKEN` — Optional shared token for Prometheus scraping

---

## 4. Secure One-Time Production Admin Bootstrap

Production PostgreSQL databases start with **zero users** (`seed_demo_data.py` is strictly local/development only). Because Render Free does not include interactive Shell / One-Off Jobs:

1. **Generate a bcrypt cost-12 hash locally** (never passes plaintext passwords to platform env vars):
   ```powershell
   cd d:\ATLAS\backend
   ..\.venv\Scripts\python.exe -m app.cli.bootstrap_admin --hash-only
   ```
   *(You can also run `python -m app.cli.bootstrap_admin` directly if running in an environment with network DB access to the target PostgreSQL database.)*
2. **Set temporary startup environment variables on Render**:
   - `ATLAS_BOOTSTRAP_ADMIN_EMAIL=<admin-email>`
   - `ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH=<bcrypt-cost12-hash>`
3. **Deploy once**: Startup lifespan (`backend/app/main.py`) executes `_create_initial_admin_atomic()` serialized by PostgreSQL advisory lock `728391045`. It refuses execution if **any** user already exists.
4. **Verify login & remove temporary variables immediately**: Remove `ATLAS_BOOTSTRAP_ADMIN_EMAIL` and `ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH` from Render environment settings once initial login succeeds.

---

## 5. Containerized Self-Hosting (`docker-compose.prod.yml`)

For self-hosted Docker environments, use [`docker-compose.prod.yml`](../docker-compose.prod.yml):
- Isolates `postgres` and `redis` on `atlas_internal` (`internal: true`) with zero exposed host DB/Redis ports.
- Requires all secrets via shell `.env` (`${VAR:?required}` fail-closed guards).
- Serves `frontend` via Nginx (`port 80` mapped to host `3000`), proxying `/api/` to `backend:8000`. *(Note: `frontend/Dockerfile` builds `dist/` cleanly for Nginx same-origin proxying; standalone cross-origin builds such as Cloudflare Pages supply `VITE_API_URL` in the platform build environment.)*

---

## 6. Deployment Verification & Rollback Checklist

1. **Verify Backend Health**: `GET https://<api-host>/api/v1/health` returns `{"status": "healthy", ..., "services": {"database": {"status": "healthy"}}}`.
2. **Verify Migrations**: Confirm Render startup logs completed `alembic -c alembic.ini upgrade head` at revision `006_aws_enc_tenant_iso`.
3. **Rollback**:
   - **Frontend**: Roll back to the previous deployment snapshot inside the Cloudflare Pages dashboard.
   - **Backend Code**: Roll back to the prior commit/deploy in Render.
   - **Database**: Take a Neon branch/snapshot backup before any migration change; Alembic downgrade across `006` requires `ATLAS_DATA_ENCRYPTION_KEY` present to avoid data loss (`migrations/versions/006_aws_encryption_and_tenant_isolation.py`).
