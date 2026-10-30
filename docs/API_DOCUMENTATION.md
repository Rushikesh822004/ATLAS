# ATLAS — REST API Reference Specification

Base URL: `/api/v1`

Interactive Swagger Documentation is accessible at `http://localhost:8000/api/docs`.

---

## 1. Authentication (`/auth`)

### `POST /auth/login`
Authenticates a user with email and password. Returns JWT access and refresh tokens.
```json
{
  "email": "admin@atlas.local",
  "password": "Admin12345!"
}
```

### `POST /auth/refresh`
Refreshes an expired access token using a valid refresh token.

### `GET /auth/me`
Retrieves the authenticated user's profile and RBAC role.

---

## 2. Infrastructure (`/infrastructure`)

### `GET /infrastructure/snapshots`
Lists captured infrastructure baselines.

### `GET /infrastructure/snapshots/{snapshot_id}/resources`
Returns all resources associated with a specific snapshot.

---

## 3. Change Requests (`/changes`)

### `POST /changes/`
Submits a Terraform plan JSON for immediate consequence analysis.
```json
{
  "title": "Migrate Database to Multi-AZ",
  "description": "Production resilience enhancement",
  "terraform_plan": { "format_version": "1.0", "resource_changes": [] }
}
```

### `POST /changes/upload`
Multipart file upload endpoint accepting exported `plan.json` files.

### `GET /changes/{id}`
Returns change details, diff summary, dependency graph, and assessment findings.

---

## 4. Consequence Passports (`/passports`)

### `GET /passports/`
Lists all issued Cloud Consequence Passports.

### `GET /passports/{id}`
Fetches passport details including SHA-256 verification hashes and reviewer signatures.

---

## 5. System Health (`/health`)

### `GET /health`
Comprehensive system health check inspecting PostgreSQL, Redis, and worker latency.
