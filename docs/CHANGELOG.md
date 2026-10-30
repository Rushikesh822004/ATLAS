# ATLAS Changelog

All notable changes to the ATLAS platform are documented here.

## [1.0.0] - 2026-10-30 - Initial Foundation & Release Candidate

### Added
- **Core Architecture**:
  - Full system architecture documentation with Mermaid dataflow and ER diagrams.
  - Multi-service `docker-compose.yml` defining Backend, Frontend, Postgres, Redis, Prometheus, and Grafana.
- **Backend (FastAPI & SQLAlchemy)**:
  - 14 normalized database models with UUID primary keys and audit tracking.
  - JWT authentication flow with refresh tokens and RBAC role hierarchy (`admin`, `engineer`, `reviewer`, `viewer`).
  - Module 1: Terraform Plan Parser converting raw JSON to standardized AST entities.
  - Module 2: NetworkX-powered Infrastructure Dependency Graph with SPOF and blast-radius detection.
  - Module 3: Consequence Analysis Engine generating evidence-grounded risk items.
  - Module 11: Cloud Consequence Passport cryptographic issuer and hash verification.
  - Structured logging via `structlog` and OpenTelemetry/Prometheus health metrics.
- **Frontend (React 18 & TypeScript)**:
  - Enterprise Dark Navy design system styled with Tailwind CSS.
  - 10+ operational views: Overview Dashboard, Infrastructure Universe, Change Intelligence, Consequence Details, Chaos Laboratory, Passports, Security, Resilience Debt, and Settings.
  - Interactive charts (Recharts) and topological dependency visualizers.
- **DevOps & Verification**:
  - GitHub Actions CI workflow for backend linting/testing and frontend compilation.
  - Automated seeding script with demonstration dataset (`seed_demo_data.py`).
