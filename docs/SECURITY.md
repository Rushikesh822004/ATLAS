# ATLAS Security Model, Guardrails & Hardening Status

## Implemented Security Controls

1. **Production Configuration Fail-Closed Validation (`backend/app/core/config.py`)**:
   - When `ENVIRONMENT=production`, startup validation rejects `DEBUG=True`, wildcard `CORS_ORIGINS=*`, secrets shorter than 32 characters or containing development defaults, and any key reuse across `SECRET_KEY`, `ATLAS_IDEMPOTENCY_SECRET`, `ATLAS_PASSPORT_SECRET_KEY`, and `ATLAS_DATA_ENCRYPTION_KEY`.
   - Swagger UI (`/api/docs`), ReDoc (`/api/redoc`), and `/api/openapi.json` are disabled when `ENVIRONMENT=production`.
   - `/metrics` requires either `ATLAS_METRICS_TOKEN` (`Bearer` or `X-Metrics-Token`) or an authenticated `admin` JWT in production (`backend/app/main.py`).
2. **Authentication, Rate Limiting & Session Lifecycle (`auth.py`, `rate_limit.py`)**:
   - Passwords hashed via `bcrypt` cost factor `12`; `UserCreate` and `PasswordChangeRequest` enforce >= 8 chars with uppercase, lowercase, and digit.
   - Distributed `RateLimiter` (Redis-backed with bounded TTL and bounded in-memory fallback when Redis is unavailable) protects login, refresh, change-password, plan upload, and AWS discovery endpoints (`HTTP 429` + `Retry-After`).
   - Short-lived JWT access tokens + rotating refresh tokens tracked via `RevokedToken` and `RevokedTokenFamily` detect token replay on `/auth/refresh` and persist user-level revocation cutoffs (`all-sessions-*` markers checked by `get_current_user` and `/auth/refresh`) on password change and `all_sessions` logout. *(Note: `/auth/logout` intentionally bypasses `get_current_user` for idempotency—see known backlog below.)*
   - Frontend Axios interceptor (`frontend/src/services/api.ts`) performs single-flight refresh rotation without retrying `/auth/refresh` or `/auth/logout`, clearing `atlas_access_token`, `atlas_refresh_token`, and `atlas-auth` on logout.
3. **One-Time Production Admin Bootstrap (`backend/app/cli/bootstrap_admin.py`)**:
   - Interactive CLI (`--hash-only`) generates cost-12 bcrypt hashes (`$2b$12$...`) locally without printing plaintext passwords.
   - Production startup bootstrap only triggers when both `ATLAS_BOOTSTRAP_ADMIN_EMAIL` and `ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH` exist, acquires PostgreSQL transaction advisory lock `728391045`, verifies zero existing users, and logs/audits safely.
4. **Role-Based Access Control (RBAC)**:
   - Roles: `admin`, `engineer`, `reviewer`, `viewer`.
   - User CRUD (`/api/v1/users/`), platform defaults (`/api/v1/settings/platform`), and AWS STS connection management (`/api/v1/aws/connections`) strictly enforce `require_role("admin")` on the backend.
   - Governance approvals (`admin`, `reviewer`), CI Passport auto-generation (`admin`), Chaos execution/abort (`admin`, `engineer`), Security finding resolution, and Resilience Debt updates enforce role checks (`403 Forbidden` for `viewer`).
5. **Multi-Tenant Isolation & Field Encryption (Migrations `003` & `006`)**:
   - Explicit indexed `tenant_id` enforcement across tenant resources (`security_findings`, `chaos_experiments`, `simulation_scenarios`, `recovery_objectives`, `resilience_debt`, `audit_events`, `infrastructure_snapshots`, `change_requests`, `consequence_passports`, `approval_records`, `aws_connections`) on primary query and creation paths. Cross-tenant lookups return `404` or `403` *(two query-path exceptions are noted in the known backlog below)*.
   - AWS `external_id` values are encrypted at rest with authenticated Fernet (`AES-128-CBC + HMAC-SHA256`) using `ATLAS_DATA_ENCRYPTION_KEY` (`backend/app/core/encryption.py`) and never returned in API responses.
6. **Sensitive Terraform Value Masking & Cryptographic Passports**:
   - `TerraformPlanParser` masks `before_sensitive`/`after_sensitive` trees and credential attributes with `"(sensitive)"` and computes dual digests (`raw_content_hmac` keyed by `ATLAS_IDEMPOTENCY_SECRET`, plus `redacted_checksum`).
   - `PassportGenerator` signs canonical JSON payloads using `ATLAS_PASSPORT_SECRET_KEY` (`HMAC-SHA256`) with optional verification keyring (`ATLAS_PASSPORT_KEY_RING`).
   - *Honest Boundary*: Passports in SQLite/PostgreSQL are **tamper-evident** via HMAC-SHA256 (demonstrated by `/verify-tamper`), not immutable against an adversary holding both database write access AND `ATLAS_PASSPORT_SECRET_KEY`.
7. **HTTP Security Headers & Strict CORS (`backend/app/main.py`)**:
   - Sets `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, and `Strict-Transport-Security` (when served over HTTPS in production), with explicit HTTP method and header allowlists.
8. **Chaos & AWS Non-Destructive Guardrails**:
   - Targets must match `ATLAS_CHAOS_ALLOWED_TARGETS`; client `authorized_sandbox_override` flags are ignored on the backend; Mode B uses ephemeral `--network none` `alpine:latest` containers (`64m` RAM, `0.25` CPU) removed via `docker rm -f`.
   - `AWSConnectionCreate` uses Pydantic `extra="forbid"` to reject permanent AWS keys (`422`); Boto3 calls are strictly read-only `sts:AssumeRole` and `Describe`/`List`/`Get` operations.

---

## Pre-Production Security Checklist

- Rotate and keep separate: `SECRET_KEY`, `ATLAS_IDEMPOTENCY_SECRET`, `ATLAS_PASSPORT_SECRET_KEY`, and `ATLAS_DATA_ENCRYPTION_KEY` (>= 32 chars each, valid Fernet key for encryption).
- Never commit `.env`, `backend/.env`, database dumps, or local credential directories (`ATLAS DEPLOYMENT DB PASS/`).
- Set `ENVIRONMENT=production`, `DEBUG=false`, `ATLAS_ALLOW_AMBIENT_IAM=false`, and explicit `CORS_ORIGINS` origins.
- After initial production Admin creation via `bootstrap_admin`, remove `ATLAS_BOOTSTRAP_ADMIN_EMAIL` and `ATLAS_BOOTSTRAP_ADMIN_PASSWORD_HASH` immediately.

---

## Known Limitations & Tracked Security Backlog

*(Identified during read-only security review; scheduled separately from this documentation phase)*:
- `POST /api/v1/auth/logout` with `all_sessions=True` currently checks token signature/expiry + `User.is_active` without checking prior `RevokedToken` / `RevokedTokenFamily` / cutoff records on the submitted access token, allowing an already-revoked non-expired token to insert a new `all-sessions-*` cutoff.
- `chaos.py` (`execute_experiment` / `execute_staged_experiment`) joins `User` on `RecoveryObjective.owner_id` rather than filtering directly by `RecoveryObjective.tenant_id`, and `passports.py` (`generate_passport`) filters `ChaosExperiment` only by `change_request_id` without adding `ChaosExperiment.tenant_id` defense-in-depth.
- `ChangeRequest.terraform_plan` stores raw submitted plan JSON alongside masked `parsed_changes`; `discovery_service.py` sub-resource error fields and `AWSCostExplorerProvider` error formatting include unsanitized exception strings.
- Rule-based checks (`SEC-001`..`SEC-005`, `AWS-SEC-001`..`AWS-SEC-005`) are pre-deployment guardrails and do not replace `tfsec`, `Checkov`, or AWS Config; SSO/OIDC and MFA are not implemented.
