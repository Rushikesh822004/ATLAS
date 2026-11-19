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

## 3. Change Requests & Consequence Intelligence (`/changes`)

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

## 4. Counterfactual Scenarios & Simulation (`/simulations`)

### `POST /simulations/compare`
Simulates and compares baseline vs. alternative configuration permutations.
```json
{
  "baseline_instance_type": "t3.medium",
  "baseline_count": 2,
  "alternative_instance_type": "c6i.xlarge",
  "alternative_count": 4,
  "multi_az": true
}
```
Returns: Monthly cost delta, percentage change, availability improvement score, and recommendation.

---

## 5. Chaos Engineering Laboratory (`/chaos`)

### `GET /chaos/experiments`
Lists recent chaos experiments, recovery metrics, and status.

### `POST /chaos/experiments`
Launches a controlled resilience experiment in an isolated sandbox.
```json
{
  "name": "API Worker Termination Test",
  "experiment_type": "container_termination",
  "target_resource": "staging-api-worker",
  "duration_seconds": 60,
  "parameters": {}
}
```
Returns: MTTD, MTTR, availability percentage, and objective compliance proof.

---

## 6. Cloud Cost Intelligence (`/cost`)

### `GET /cost/summary`
Platform-wide estimated monthly cloud expenditure across latest changes.

### `GET /cost/changes/{change_id}`
Line-item monthly cost variance, rightsizing recommendations, and cost spike anomalies.

---

## 7. Cloud Consequence Passports (`/passports`)

### `GET /passports/`
Lists all issued Cloud Consequence Passports.

### `GET /passports/{id}`
Fetches passport details including SHA-256 verification hashes and reviewer signatures.

### `POST /passports/generate/{change_id}`
Generates and cryptographically seals a passport for an evaluated change.

### `POST /passports/{id}/verify`
Validates cryptographic integrity using canonical SHA-256 and HMAC signature to detect retroactive tampering.

---

## 8. Deployment Governance (`/governance`)

### `GET /governance/eligibility/{change_id}`
Evaluates policy enforcement rules (dual approval for critical changes, required passport, zero unresolved critical vulnerabilities).

### `POST /governance/approvals`
Records an authorized human reviewer decision (`approved`, `rejected`, `conditional`).

### `GET /governance/approvals`
Lists historical audit records of all human deployment decisions.

---

## 9. System Health (`/health`)

### `GET /health`
Comprehensive system health check inspecting PostgreSQL, Redis, and worker latency.
