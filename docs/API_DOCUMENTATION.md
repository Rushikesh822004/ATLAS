# ATLAS API Documentation

**Local Dev Base URL**: `http://127.0.0.1:8080/api/v1` (Interactive OpenAPI Swagger UI: `http://127.0.0.1:8080/api/docs`)

**Production Base URL**: `https://atlas-api-dqfn.onrender.com/api/v1` *(Swagger `/api/docs`, `/api/redoc`, and `/api/openapi.json` are disabled when `ENVIRONMENT=production`)*

All endpoints except `/health*`, `/auth/login`, `/auth/refresh`, and `/passports/{id}/verify` (or explicitly public probes) require `Authorization: Bearer <jwt_access_token>` and enforce tenant isolation against `current_user.tenant_id`.

---

## Health & Telemetry
- `GET /api/v1/health` — Database connectivity check (`SELECT 1`), version, environment, and latency
- `GET /api/v1/health/live` — Liveness probe (`{"status": "alive"}`)
- `GET /api/v1/health/ready` — Readiness probe (`200` ready / `503` DB unavailable)
- `GET /metrics` — Live Prometheus plain-text counters (`atlas_app_up`, `atlas_http_requests_total`, `atlas_http_errors_total`, `atlas_http_request_duration_ms_sum`). Public in dev; **requires `admin` JWT or `ATLAS_METRICS_TOKEN` (`Bearer` / `X-Metrics-Token`) in production**.

## Authentication, Users & Platform Settings
- `POST /api/v1/auth/login` — Authenticate email/password (`bcrypt` cost 12) and return access + refresh JWTs
- `POST /api/v1/auth/refresh` — Rotate refresh token with replay detection
- `POST /api/v1/auth/logout` — Revoke access token JTI and refresh family (`all_sessions=true` invalidates all user token families)
- `POST /api/v1/auth/change-password` — Update authenticated password (enforces complexity) and revoke active families
- `GET /api/v1/auth/me` — Active user identity, RBAC role, and `tenant_id`
- `GET /api/v1/users/`, `POST /api/v1/users/`, `GET /api/v1/users/{user_id}`, `PATCH /api/v1/users/{user_id}` — Tenant user listing, creation, role assignment (`admin`/`engineer`/`reviewer`/`viewer`), and activation toggle (**Admin-only RBAC**)
- `GET /api/v1/settings/platform` — Read tenant defaults & authoritative governance policy
- `PUT /api/v1/settings/platform` — Update tenant defaults (`default_region`, `require_change_description`, `allow_engineer_simulations`; **Admin-only**)

## Dashboard & Infrastructure Memory (Module 10)
- `GET /api/v1/dashboard/stats` — Live SQL aggregations across tenant changes, resources, chaos runs, debt, and findings (`include_demo` toggle)
- `GET /api/v1/infrastructure/snapshots` — Tenant-scoped snapshots
- `POST /api/v1/infrastructure/snapshots/trigger` — Trigger synthetic baseline or read-only snapshot capture
- `GET /api/v1/infrastructure/snapshots/{snapshot_id}/resources` — Tenant-validated snapshot inventory
- `GET /api/v1/infrastructure/snapshots/{snapshot_id}/topology` — Snapshot dependency graph, connected components & SPOFs
- `GET /api/v1/memory/history` — Searchable change & assessment history
- `GET /api/v1/memory/compare?base_id=...&target_id=...` — Side-by-side comparison of two assessed changes
- `GET /api/v1/memory/audit-events` — Persistent tenant `AuditEvent` trail

## Change Intelligence & Dependency Graph (Modules 01, 02, 03)
- `GET /api/v1/changes/scenarios` — Built-in Terraform Scenarios A–E
- `GET /api/v1/changes/` — List tenant active revisions
- `POST /api/v1/changes/` — Submit Terraform Plan JSON (`title`, `terraform_plan`), executing parse -> graph -> consequence -> cost -> debt
- `POST /api/v1/changes/upload` — Multipart `.json` upload (`MAX_UPLOAD_SIZE_MB=10`)
- `GET /api/v1/changes/{change_id}` — Full detail including assessment, findings, debt, and passport
- `GET /api/v1/graph/topology?change_id=...` — Persisted parsed resource graph & SPOF articulation points
- `GET /api/v1/assessments/{assessment_id}` — Full consequence score, risk findings, and blast radius

## Cost, Security Intelligence & Resilience Debt (Modules 08, 09, 07)
- `GET /api/v1/cost/summary?region=us-east-1&change_id=...` — Aggregated monthly/hourly estimates (`pricing_mode`, `price_status`, `retrieved_at`) & anomalies
- `GET /api/v1/cost/changes/{change_id}?region=us-east-1` — Resource-level BEFORE/AFTER delta & pricing disclosures
- `GET /api/v1/cost/actual-billing?connection_id=...&days=30` — Read-only AWS Cost Explorer 30-day billing query
- `GET /api/v1/security/findings?resolved_only=false&change_request_id=...&detection_source=...` — `SEC-001`..`SEC-005` (`terraform_plan`) and `AWS-SEC-001`..`AWS-SEC-005` (`aws_live_config`) findings
- `PUT /api/v1/security/findings/{finding_id}/resolve` — Resolve security finding (`admin`, `engineer`, `reviewer`) with audit record
- `GET /api/v1/resilience/debt?change_request_id=...&status_filter=...` — Resilience debt items
- `PUT /api/v1/resilience/debt/{debt_id}/status` — Transition `open` / `in_progress` / `resolved` / `accepted_risk`

## Simulation, Chaos & Recovery Proof (Modules 04, 05, 06)
- `GET /api/v1/simulations/scenarios` — Pre-configured comparison presets
- `POST /api/v1/simulations/compare` — Counterfactual Baseline vs Alternative cost, resilience, and `risk_changes`
- `GET /api/v1/simulations/history` — Tenant counterfactual simulation history
- `GET /api/v1/chaos/sandbox-status` — Inspect local Docker daemon availability for Mode B
- `GET /api/v1/chaos/cloudwatch-recovery` — Evaluate Recovery Proof against live AWS CloudWatch metrics when connected
- `GET /api/v1/chaos/objectives`, `POST /api/v1/chaos/objectives` — Manage SLO / RTO / RPO thresholds
- `GET /api/v1/chaos/experiments`, `POST /api/v1/chaos/experiments` — List, stage, or execute Mode A / Mode B experiments
- `POST /api/v1/chaos/experiments/{experiment_id}/execute` — Execute staged experiment (Mode B checks Docker & `confirm_execution`)
- `POST /api/v1/chaos/experiments/{experiment_id}/abort` — Stop & cleanup experiment
- `GET /api/v1/chaos/experiments/{experiment_id}/recovery` — Detailed MTTD, MTTR, RTO/RPO evaluation & explanations

## Read-Only AWS Integration & CloudWatch Telemetry
- `GET /api/v1/aws/connections` — List tenant IAM STS AssumeRole AWS connections (`aws_connections`)
- `POST /api/v1/aws/connections` — Register read-only STS Role ARN connection (`extra="forbid"` rejects permanent secret keys with `422`; **Admin only**)
- `POST /api/v1/aws/connections/{conn_id}/validate` — Validate STS `AssumeRole` credentials (**Admin only**)
- `POST /api/v1/aws/connections/{conn_id}/discover` — Read-only paginated resource discovery + `AWS-SEC-001`..`AWS-SEC-005` posture scan + `InfrastructureSnapshot` persistence (**Admin only**)
- `GET /api/v1/aws/connections/{conn_id}/metrics` — Read-only CloudWatch metrics (`LIVE METRICS` or `UNAVAILABLE METRICS`, never fabricated)
- `DELETE /api/v1/aws/connections/{conn_id}` — Remove tenant AWS connection (**Admin only**)

## CI/CD Gate, Passports & Governance (Modules 11, 12)
- `POST /api/v1/ci/evaluate` — Idempotent Terraform Plan JSON CI/CD evaluation returning `gate_status` (`PASS`/`BLOCK`), `exit_code` (`0`/`1`), `blocking_reasons`, and optional `passport_content` (Passport generation requires `admin`)
- `GET /api/v1/passports/` — List tenant Passports
- `GET /api/v1/passports/{passport_id}` — Detailed signed Passport JSON payload
- `GET /api/v1/passports/{passport_id}/pdf` — Download readable PDF-1.4 report (`ISSUED != DEPLOYED`)
- `POST /api/v1/passports/generate/{change_id}` — Issue & seal canonical SHA-256 + HMAC-SHA256 Passport
- `GET|POST /api/v1/passports/{passport_id}/verify` — Re-verify canonical hash & HMAC signature (auth + tenant-scoped)
- `POST /api/v1/passports/{passport_id}/verify-tamper` — Demonstrate tamper failure against altered payload copy
- `GET /api/v1/governance/policy` — Inspect active authoritative risk thresholds & dual-approval policy
- `GET /api/v1/governance/eligibility/{change_id}` — Check Passport presence, rejections, and 1 vs 2 reviewer quota
- `POST /api/v1/governance/approvals` — Submit human decision (`approved`/`rejected`/`conditional`); `viewer` receives `403`
- `GET /api/v1/governance/approvals` — List tenant governance approval history
