# ATLAS — Autonomous Cloud Consequence Intelligence & Resilience Engineering System

> *"Know the consequences before you change the cloud."*

[![CI](https://github.com/Rushikesh822004/ATLAS/actions/workflows/ci.yml/badge.svg)](https://github.com/Rushikesh822004/ATLAS/actions/workflows/ci.yml)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%7C%20Python%203.11+-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/Frontend-React%2018%20%7C%20TypeScript%20%7C%20Vite-61DAFB.svg)](https://react.dev/)
[![Docker Compose](https://img.shields.io/badge/DevOps-Docker%20Compose-2496ED.svg)](https://docs.docker.com/compose/)

---

## 1. Executive Summary

Modern cloud changes—especially via Infrastructure as Code (Terraform)—frequently cause unforeseen cascading failures, silent security exposures, cost surges, and downtime. Traditional linting and `terraform plan` outputs only reveal *syntax* or *low-level attribute diffs*, but fail to answer:

- **What upstream or downstream services will break?**
- **What is the real blast radius of this change?**
- **Does this configuration introduce unbudgeted resilience debt or security risks?**
- **How will the system recover if this change induces stress?**

**ATLAS** is an autonomous cloud consequence intelligence and resilience engineering platform. It evaluates proposed infrastructure changes before they are deployed by reconstructing infrastructure dependency topologies, computing graph-driven blast radiuses, running counterfactual simulations, executing controlled chaos experiments, and generating verifiable **Cloud Consequence Passports (CCP)**.

---

## 2. Core Modules

| Module | Name | Technology | Description |
|---|---|---|---|
| **01** | **Infrastructure Discovery** | Python / Pydantic | Ingests and normalizes Terraform plan JSON into resource entities. |
| **02** | **Infrastructure Dependency Graph** | NetworkX | Reconstructs directed topology, identifies SPOFs, calculates upstream/downstream blast radius. |
| **03** | **Cloud Consequence Engine** | Python / Rules Engine | Evidence-based consequence analysis classifying risk by severity, confidence, and category. |
| **04** | **Counterfactual Simulation** | Python / Scikit-learn | Compares baseline vs. alternative scenarios (instance sizing, multi-AZ, redundancy). |
| **05** | **Chaos Laboratory** | Docker / Celery | Controlled fault injection (CPU pressure, container kill, network latency) with emergency kill switches. |
| **06** | **Recovery Proof Engine** | Python | Validates MTTD, MTTR, and availability against declared SLOs. |
| **07** | **Resilience Debt Ledger** | PostgreSQL | Catalogs architectural vulnerabilities, missing backups, and single points of failure. |
| **08** | **Cloud Cost Intelligence** | Python | Pre-deployment monthly cost estimation, anomaly detection, and right-sizing insights. |
| **09** | **Security Intelligence** | Python | Evaluates least-privilege policies, open CIDRs, missing encryption, and posture drift. |
| **10** | **Infrastructure Memory** | PostgreSQL / Vector | Historical audit trail correlating past changes, incidents, and remediation patterns. |
| **11** | **Cloud Consequence Passport** | Cryptography / SHA-256 | Immutable, cryptographically signed evidence report required for deployment authorization. |
| **12** | **Deployment Governance** | FastAPI RBAC | Policy-gated deployment eligibility workflow requiring multi-engineer sign-off. |

---

## 3. Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Flow, Recharts, Lucide Icons, Zustand, React Query.
- **Backend**: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (asyncpg), Alembic, Celery, Redis.
- **Graph & Analytics**: NetworkX, Scikit-learn, NumPy.
- **Infrastructure & Monitoring**: Docker, Docker Compose, PostgreSQL 15, Redis 7, Prometheus, Grafana.
- **Testing**: Pytest, Vitest, React Testing Library, Playwright.

---

## 4. Quick Start Guide

### Prerequisites
- Docker & Docker Compose
- Python 3.11+
- Node.js 20+ & pnpm (optional if using Docker)

### Run with Docker Compose

```powershell
# 1. Clone repository and navigate to directory
cd d:\ATLAS

# 2. Copy environment file
cp .env.example .env

# 3. Start all services (Backend, Frontend, PostgreSQL, Redis, Prometheus, Grafana)
docker compose up -d --build

# 4. Initialize database with demonstration dataset
docker compose exec backend python scripts/seed_demo_data.py
```

### Access Platform Endpoints
- **Web Interface**: [http://localhost:3000](http://localhost:3000)
- **FastAPI OpenAPI Documentation**: [http://localhost:8000/api/docs](http://localhost:8000/api/docs)
- **Prometheus Metrics**: [http://localhost:9090](http://localhost:9090)
- **Grafana Dashboards**: [http://localhost:3001](http://localhost:3001)

### Default Demonstration Credentials
- **Lead Architect**: `admin@atlas.local` / `Admin12345!`
- **Senior Engineer**: `engineer@atlas.local` / `Engineer12345!`

---

## 5. End-to-End Workflow Demonstration

1. **Ingest Terraform Plan**: Export a real plan with `terraform plan -out=tfplan && terraform show -json tfplan > plan.json`.
2. **Submit via UI/API**: Upload through the **Change Intelligence** portal or `POST /api/v1/changes/`.
3. **Graph Topology & Blast Radius**: NetworkX parses resource dependencies and computes blast radius.
4. **Risk Findings**: Consequence Analyzer outputs deterministic, evidence-grounded risk items.
5. **Issue Passport**: Generate a versioned Cloud Consequence Passport with SHA-256 integrity verification.
6. **Governance & Approval**: Authorized reviewer reviews passport and issues deployment clearance.

---

## 6. Architecture & Documentation

- [System Architecture Specification](docs/ARCHITECTURE.md)
- [Local Development & Setup Guide](docs/DEVELOPMENT.md)
- [API Endpoints Reference](docs/API_DOCUMENTATION.md)
- [Security Model & Threat Matrix](docs/SECURITY.md)
- [Production Deployment Guide](docs/DEPLOYMENT.md)
- [Automated Testing Strategy](docs/TESTING.md)
