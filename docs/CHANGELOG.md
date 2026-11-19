# ATLAS Changelog

All notable changes to the ATLAS platform are documented here.

## [1.1.0] - 2026-10-30 - Engine Suite & Governance Milestone

### Added
- **Module 11 (Cloud Consequence Passport Generator & Verifier)**:
  - Canonical JSON serializer and SHA-256 digest computation.
  - HMAC-SHA256 signature generation and constant-time integrity verification (`/passports/{id}/verify`).
  - Evidence report payload containing provenance, change metadata, blast radius, risk findings, security findings, resilience debt, cost delta, and recovery proof.
- **Module 6 (Recovery Proof Engine)**:
  - Evidence-driven evaluation of MTTD, MTTR, and observed availability during fault injection.
  - Recovery Objective (SLO/RTO) breach detection and compliance reporting.
  - Automated `RecoveryEvidence` database record generation.
- **Module 8 (Cloud Cost Intelligence Engine)**:
  - Pre-deployment monthly cost estimation across EC2 compute, RDS databases, ALBs, and NAT Gateways.
  - Cost anomaly detector flagging abnormal cost spikes or complete infrastructure drops.
  - Rightsizing recommendation engine integrated with `/cost/summary` and `/cost/changes/{id}`.
- **Module 5 (Chaos Engineering Engine)**:
  - 6 controlled experiment types with strict safety guardrails.
  - Target protection blocking production execution without explicit authorization override.
  - Integrated with `POST /chaos/experiments` for test execution and evidence generation.
- **Module 12 (Deployment Governance & Approval Gates)**:
  - Policy enforcement evaluating eligibility before change deployment.
  - Mandatory dual-approval enforcement for changes with risk score >= 60 or critical risk rating.
  - Reviewer approval recording endpoint `POST /governance/approvals`.
- **Module 4 (Counterfactual Simulator)**:
  - Scenario permutation comparisons with cost deltas and availability improvement scoring.
- **Frontend & Visualization**:
  - Interactive React Flow topological graph view in Change Detail view (`DependencyGraphView.tsx`).
- **Automated Verification**:
  - 12 comprehensive unit tests across all 8 core services passing with 100% success (`scripts/run_tests.py`).

## [1.0.0] - 2026-10-30 - Initial Foundation & Release Candidate

### Added
- Core architecture, directory layout, multi-service Docker Compose.
- 14 normalized database models with UUID primary keys and audit tracking.
- JWT authentication flow with refresh tokens and RBAC role hierarchy.
- Module 1: Terraform Plan Parser converting raw JSON to standardized AST entities.
- Module 2: NetworkX-powered Infrastructure Dependency Graph with SPOF detection.
- Module 3: Consequence Analysis Engine generating evidence-grounded risk items.
- Full React 18 frontend with Dark Navy enterprise design system.
