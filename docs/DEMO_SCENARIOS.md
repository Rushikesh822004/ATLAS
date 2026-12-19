# ATLAS Built-in Demonstration Scenarios (A–E)

ATLAS includes five self-contained Terraform plan JSON demonstration scenarios so beginners and evaluators can explore every module without an AWS account, cloud credentials, or the Terraform CLI installed.

> **Simulation & Estimation Disclosure**: These scenarios use synthetic Terraform plan JSON files, a static US-East-1 AWS reference pricing table (`2024-11-15`), rule-based risk heuristics, and deterministic failure simulations (Mode A). They do not touch real AWS infrastructure or execute `terraform apply`.

---

## Shared Topology Baseline

Every scenario starts from a realistic multi-tier AWS VPC layout:
- `aws_vpc.main` & `aws_internet_gateway.igw`
- `aws_subnet.public_a` & `aws_subnet.private_a`
- `aws_route_table.public_rt` & `aws_security_group.alb_sg`
- `aws_lb.web_alb` (Application Load Balancer)
- `aws_instance.api_node` (Compute instance)
- `aws_rds_instance.primary_db` (Managed PostgreSQL database)
- `aws_iam_role.app_role` & `aws_s3_bucket.app_artifacts`

---

## Scenario A — Safe Tagging & Monitoring Update (`scenario-a`)
- **What Changed**: Enables CloudWatch detailed monitoring on `aws_instance.api_node` (`monitoring: true`) and adds a 20 GB encrypted `gp3` EBS volume (`aws_ebs_volume.app_logs`).
- **Expected Risk**: `LOW / INFO`
- **Graph & Blast Radius**: Non-destructive additive/update changes; core network and database remain intact.
- **Cost Impact**: Small positive delta from the 20 GB `gp3` EBS volume (based on `$0.08/GB-month`).
- **Governance**: Requires **1 reviewer approval** once an assessment Passport is generated.

## Scenario B — Dangerous Primary Database Replacement (`scenario-b`)
- **What Changed**: Destroys and recreates `aws_rds_instance.primary_db` (`actions: ["delete", "create"]`, replacing `db.m5.large` -> `db.r5.large`) with `skip_final_snapshot: true`.
- **Expected Risk**: `CRITICAL`
- **Why It Matters**: Replacing a Stateful database destroys existing stored data unless snapshotted and disrupts downstream services (`aws_instance.api_node`) connected via explicit `depends_on`.
- **Key Findings**: `HIGH` / `CRITICAL` Data Durability & Dependency Impact findings, plus Open Resilience Debt item.
- **Governance**: Requires **2 distinct reviewer approvals** (risk score >= 30) plus an issued Passport.

## Scenario C — Public Security Group & Storage Exposure (`scenario-c`)
- **What Changed**: Opens SSH (TCP port `22`) and PostgreSQL (TCP port `5432`) to `0.0.0.0/0` (`aws_security_group.exposed_ssh_sg`), adds a wildcard IAM policy (`Action: "*"`, `Resource: "*"`), and creates a `public-read` S3 bucket (`aws_s3_bucket.public_exports`).
- **Expected Risk**: `CRITICAL`
- **Security Findings Triggered**: `SEC-001` (Public SSH/DB CIDR exposure), `SEC-002` (Wildcard IAM permissions), `SEC-003` (S3 encryption missing / public-read ACL).
- **Governance**: Requires **2 distinct reviewer approvals** and recommends remediating exposed security findings before rollout.

## Scenario D — Availability Risk: Single Point of Failure Removal (`scenario-d`)
- **What Changed**: Deletes `aws_lb.web_alb` and downgrades `aws_rds_instance.primary_db` from `multi_az: true` to `multi_az: false`.
- **Expected Risk**: `CRITICAL`
- **Graph & Blast Radius**: Highlights Single Point of Failure removal affecting ingress routing and removing Multi-AZ failover protection.
- **Counterfactual Comparison**: Opening **Simulator** lets you compare Single-AZ vs Multi-AZ cost (`2.0x` RDS database multiplier) and availability score (`75/100`).

## Scenario E — Compute Capacity Cost Increase (`scenario-e`)
- **What Changed**: Resizes `aws_instance.api_node` from `t3.medium` to `m5.2xlarge` and provisions a 500 GB `gp3` volume alongside an extra worker node (`c6i.xlarge`).
- **Expected Risk**: `MEDIUM` / `HIGH` (Financial Impact anomaly alert)
- **Cost Analysis**: Calculates BEFORE vs AFTER monthly and hourly costs across selected AWS region multipliers and raises a Cost Anomaly warning if cost jumps steeply.

---

## How to Try Any Scenario
1. Log in to ATLAS at `http://localhost:3000/welcome`.
2. Click **Start Guided Demo** and choose any scenario in **Step 2**, **or**
3. Navigate to **Change Intelligence -> Upload Plan** and click any Scenario A–E preset button to load its valid Terraform Plan JSON immediately.

