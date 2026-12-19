# ATLAS Security Model, Guardrails & Known Limitations

## Implemented Security Controls

1. **Authentication, Rate Limiting & Session Rotation**:
   - Passwords hashed with `bcrypt`.
   - Login endpoint (`POST /api/v1/auth/login`) enforces brute-force rate limiting (`>= 60` requests/minute -> HTTP `429`).
   - Short-lived JWT access tokens + rotating refresh tokens tracked via `RevokedTokenFamily` and `RevokedToken` tables (`backend/app/api/routes/auth.py`).
2. **Role-Based Access Control (RBAC)**:
   - Roles: `admin`, `engineer`, `reviewer`, `viewer`.
   - State-changing governance approvals, chaos execution/aborts, security resolution, and resilience debt transitions enforce `require_role(...)` on the backend (`403 Forbidden` for `viewer`).
3. **Multi-Tenant Data Isolation**:
   - Strict `tenant_id` scoping enforced on Change Requests, Dependency Graphs, Assessments, Cost Summary/Reports, Counterfactual Simulations, Infrastructure Snapshots (migration `003`), Chaos Experiments, Security Findings, Resilience Debt, Passports, Memory, and Governance Approvals.
   - Cross-tenant resource lookups return HTTP `404 Not Found` to prevent resource enumeration.
4. **Sensitive Terraform Value Redaction**:
   - `TerraformPlanParser` (`backend/app/services/discovery/terraform_parser.py`) honors Terraform's `before_sensitive` and `after_sensitive` boolean trees, replacing sensitive values with `"(sensitive)"` prior to storage, graphing, or UI rendering.
   - Dual digests distinguish `raw_content_hmac` (exact plan identity) from `redacted_checksum` (safe public digest).
5. **Cryptographic Passport Integrity (Tamper-Evident)**:
   - `PassportGenerator` (`backend/app/services/passport/passport_generator.py`) canonicalizes JSON payloads with sorted keys, computes SHA-256, and signs via server-side `PASSPORT_SIGNING_KEY` (`HMAC-SHA256`) with optional verification keyring rotation.
   - Signing keys never leave the backend API.
   - *Honest Boundary*: Passports stored in SQLite/PostgreSQL are **tamper-evident** via HMAC-SHA256 verification (proven by `/verify-tamper`), not immutable hardware ledger records against an attacker possessing direct database write access AND the server secret.
6. **Chaos Allowlist & Non-Destructive Execution**:
   - Targets must match `ATLAS_CHAOS_ALLOWED_TARGETS` (`mock-*`, `sandbox-*`, `local-*`, `test-*`, `chaos-target-*`, `atlas-sandbox-*`).
   - Client-supplied `authorized_sandbox_override` flags are stripped on the backend.
   - Mode B executes exclusively inside freshly created disposable `alpine:latest` containers labeled `atlas.sandbox=true`, limited to `64m` memory, `0.25` CPU, `--network none`, and unconditionally removed via `docker rm -f`.
7. **Read-Only AWS STS Role Assumption**:
   - `POST /api/v1/aws/connections` uses Pydantic `extra="forbid"` to reject permanent AWS access/secret keys in API requests (`422 Unprocessable Entity`), accepting only IAM Role ARNs + optional `ExternalId`.
   - Boto3 integration (`AWSClientFactory`, `AWSDiscoveryService`, `CloudWatchMetricsProvider`, `AWSCostExplorerProvider`) performs read-only `sts:AssumeRole` and `Describe`/`List`/`Get` calls only — zero mutation permissions requested or executed.

---

## Security Checklist Before Production Use

- Replace all development/default secrets in `.env` and `backend/.env` (`SECRET_KEY`, `JWT_SECRET_KEY`, `PASSPORT_SIGNING_KEY`, `TERRAFORM_RAW_HMAC_KEY`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `GRAFANA_PASSWORD`) before any deployment outside local demo mode. Both `.env` files are excluded from Git via `.gitignore`, while `.env.example` holds placeholders only.
- Rotate default credentials (`admin@atlas.local` / `Admin12345!`) immediately outside local demo environments.
- Serve exclusively behind HTTPS/TLS termination when deployed on a network.
- Configure PostgreSQL (instead of local SQLite) and set explicit `CORS_ORIGINS`.

## Known Scope Limitations

- Rule-based security checks (`SEC-001`..`SEC-005` for Terraform plans; `AWS-SEC-001`..`AWS-SEC-005` for live AWS config) provide fast, explainable pre-deployment guardrails; they do not replace dedicated IaC or CSPM scanners (`tfsec`, `Checkov`, or AWS Config).
- Single-sign-on (SSO/OIDC) and Multi-Factor Authentication (MFA) are not implemented.
- Read-only AWS STS discovery, AWS Pricing API, Cost Explorer, and CloudWatch telemetry require `boto3` and customer IAM permissions (not installed/configured in the offline sandbox; implemented and unit-verified via mocks). All guided demo scenarios run offline without credentials.
