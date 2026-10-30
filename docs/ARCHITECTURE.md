# ATLAS — Architectural Specification

## 1. Architectural Philosophy
ATLAS adheres to a **Modular Monolith** architecture for its core engine, designed to run predictably on developer workstations while supporting production deployments on AWS (ECS/EKS and RDS).

Key architectural tenets:
1. **Evidence-Grounded Intelligence**: Predictions are strictly distinguished from simulations, experiments, and post-deployment observations.
2. **Deterministic Rules Over Generative AI**: Consequence and risk engines rely on deterministic topological algorithms (NetworkX) and rule matrices. LLMs (if enabled) serve strictly as natural-language translators of verified facts.
3. **Safety by Default**: Zero automatic execution of untrusted Terraform plans; all chaos experiments require containerized isolation and automatic timeout cleanup.

---

## 2. Core Service Topology

```mermaid
graph TD
    Client[React SPA Frontend] -->|REST / JSON| APIGateway[FastAPI Application]
    APIGateway --> Postgres[(PostgreSQL 15)]
    APIGateway --> RedisCache[(Redis 7)]
    APIGateway --> Celery[Celery Async Task Workers]
    
    subgraph Analysis Pipeline
        Parser[Terraform Ingestion Engine] --> GraphEngine[NetworkX Topology Engine]
        GraphEngine --> ConsequenceEngine[Consequence & Blast Radius Engine]
        ConsequenceEngine --> RiskEvaluator[Risk & Policy Evaluator]
        RiskEvaluator --> PassportGen[Passport Cryptographic Issuer]
    end
    
    APIGateway --> AnalysisPipeline
    Celery --> AnalysisPipeline
    Prometheus[Prometheus Metrics] -->|Scrape /metrics| APIGateway
```

---

## 3. Data Storage & Schema Design

- **Users & RBAC**: `users`, `roles`, `permissions`
- **Infrastructure Snapshots**: `infrastructure_snapshots`, `infrastructure_resources`, `resource_relationships`
- **Change Management**: `change_requests`, `change_assessments`, `risk_findings`
- **Chaos & Resilience**: `chaos_experiments`, `recovery_objectives`, `recovery_evidence`, `resilience_debt`
- **Governance & Verification**: `consequence_passports`, `approval_records`, `audit_events`
