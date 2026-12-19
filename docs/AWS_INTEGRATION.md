# ATLAS Read-Only AWS Integration Guide

ATLAS supports read-only integration with AWS accounts across discovery, cost billing, security posture auditing, and CloudWatch telemetry—without requesting permanent AWS access keys in the browser.

---

## 1. Secure Authentication Architecture (STS AssumeRole)

**Preferred Method**: IAM Role Assumption (`aws:sts:AssumeRole`) with an optional External ID.
- Navigate to **Infrastructure -> AWS Connection** (`/infrastructure`).
- Register a connection with:
  - **IAM Read-Only Role ARN** (e.g., `arn:aws:iam::123456789012:role/ATLASReadOnlyAuditRole`)
  - **External ID** (optional confused-deputy protection)
  - **AWS Region** (`us-east-1`, `us-west-2`, `eu-west-1`, `eu-central-1`, `ap-south-1`, etc.)
- ATLAS never accepts `aws_secret_access_key` through its API or stores long-lived credentials in the database (`AWSConnectionCreate` rejects unexpected key fields with HTTP `422`).
- For local backend-host execution (`ambient_iam`), ATLAS uses the backend server's standard Boto3 credential chain (`EC2/ECS instance role` or local `~/.aws`/env), isolated strictly server-side.

### Recommended Least-Privilege Read-Only IAM Policy Permissions
- `sts:GetCallerIdentity`
- `ec2:DescribeVpcs`, `ec2:DescribeSubnets`, `ec2:DescribeSecurityGroups`, `ec2:DescribeInstances`, `ec2:DescribeAvailabilityZones`
- `s3:ListAllMyBuckets`, `s3:GetBucketEncryption`, `s3:GetBucketPublicAccessBlock`
- `rds:DescribeDBInstances`
- `elasticloadbalancing:DescribeLoadBalancers`
- `iam:ListRoles`, `iam:ListAttachedRolePolicies`
- Optional for Live Cost & Metrics: `pricing:GetProducts` (`us-east-1`), `ce:GetCostAndUsage`, `cloudwatch:GetMetricStatistics`

---

## 2. Explicit Connection & Verification States

| UI / API Label | Meaning |
|---|---|
| `NOT CONNECTED` | No AWS connection configured or `boto3`/host credentials unavailable. |
| `CONNECTED` | STS validation (`GetCallerIdentity`) succeeded for the registered role & region. |
| `ERROR` | Role ARN validation failed or STS rejected `AssumeRole`. |
| `PARTIAL` (Discovery) | Some services succeeded while others returned `AccessDenied`; details shown per service in Discovery Permission Report. |

---

## 3. Capabilities Enabled When Connected

1. **Paginated Live Resource Discovery (`POST /api/v1/aws/connections/{id}/discover`)**: Collects VPCs, Subnets, Security Groups, EC2, S3, RDS, ELBv2/ALB, IAM Roles, and Availability Zones into a tenant-scoped `InfrastructureSnapshot` with explicit resource relationships.
2. **Live AWS Security Posture Audit (`AWSSecurityAuditor`)**: Evaluates `AWS-SEC-001`..`AWS-SEC-005` on discovered resources, tagged explicitly as `LIVE AWS CONFIG` (`detection_source = aws_live_config`) and deduplicated cleanly.
3. **Live CloudWatch Telemetry (`GET /api/v1/aws/connections/{id}/metrics`)**: Queries read-only EC2 `CPUUtilization`, RDS `DatabaseConnections`/`ReadLatency`, and ALB `RequestCount`, displaying `LIVE METRICS` or `UNAVAILABLE METRICS` (never fabricated).
4. **Live AWS Pricing API & Cost Explorer (`GET /api/v1/cost/actual-billing`)**: Supports `AWS PRICING API ESTIMATE` (cached lookup) and 30-day `ACTUAL AWS BILLING DATA`.

> **Environment Disclosure**: Live AWS APIs require runtime AWS credentials and `boto3` installed; in offline local environments without AWS access, unit/API tests validate this integration using mocked Boto3 clients, while the live UI displays `NOT CONNECTED`.

