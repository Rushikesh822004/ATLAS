# ATLAS Changelog

For the complete, actively maintained changelog from `[1.0.0]` through `[2.2.0]`, see the root [`CHANGELOG.md`](../CHANGELOG.md).

## Latest Release Summary (`[2.2.0] - 2026-12-25`)
- Completed Phase 5 security hardening (strict production key validation, disabled Swagger `/api/docs` & token/Admin-gated `/metrics` in production, Redis/in-memory rate limiting, `all_sessions` logout revocation, single-flight token refresh, Migration `006` Fernet AWS External ID encryption & explicit indexed `tenant_id` across 6 remaining domain tables).
- Added Render + Neon PostgreSQL TLS normalization and advisory-locked one-time production Admin bootstrap (`backend/app/cli/bootstrap_admin.py`).
- Fixed `SettingsPage` HTTP `422` validation crash with inline field validation + top-level `ErrorBoundary`, and aligned all repository documentation (`README.md` & `docs/*`) with the verified codebase and CI/CD pipelines.
