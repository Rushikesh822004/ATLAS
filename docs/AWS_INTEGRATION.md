# ATLAS Read-Only AWS Integration Guide

ATLAS supports read-only integration with AWS accounts across resource discovery, cost billing, security posture auditing, and CloudWatch telemetry—without requesting permanent AWS access keys in the browser.

---

## 1. Secure Authentication Architecture (STS AssumeRole)

**Preferred Method**: IAM Role Assumption (`sts:AssumeRole`) with an optional External ID.
- Navigate to **Infrastructure -> AWS Connection** (`/infrastructure`, Admin role required).
- Register a connection with:
  - **IAM Read-Only Role ARN** (e.g., `arn:aws:iam::123456789012:role/SampleReadOnlyRole`)
  - **External ID** (optional confused-deputy protection, stored encrypted at rest via `ATLAS_DATA_ENCRYPTION_KEY` Fernet encryption in `aws_connections.external_id_encrypted`)
  - **AWS Region** (`us-east-1`, `us-west-2`, `eu-west-1`, `eu-central-1`, `ap-south-1`, etc.)
- ATLAS never accepts `aws_secret_access_key` through its API or returns decrypted `external_id` values (`AWSConnectionCreate` uses Pydantic `extra="forbid"` to return HTTP `422` on key fields).
- Production disables ambient host credential fallback (`ATLAS_ALLOW_AMBIENT_IAM=false`).

### Recommended Least-Privilege Read-Only IAM Policy Permissions
- `sts:GetCallerIdentity`
- `ec2:DescribeVpcs`, `ec2:DescribeSubnets`, `ec2:DescribeSecurityGroups`, `ec2:DescribeInstances`, `ec2:DescribeRouteTables`, `ec2:DescribeInternetGateways`, `ec2:DescribeNatGateways`, `ec2:DescribeNetworkInterfaces`, `ec2:DescribeNetworkAcls`, `ec2:DescribeAvailabilityZones`
- `s3:ListAllMyBuckets`, `s3:GetBucketEncryption`, `s3:GetBucketPublicAccessBlock`
- `rds:DescribeDBInstances`
- `elasticloadbalancing:DescribeLoadBalancers`, `elasticloadbalancing:DescribeTargetGroups`, `elasticloadbalancing:DescribeListeners`
- `iam:ListRoles`, `iam:ListAttachedRolePolicies`
- Optional for Live Cost & Metrics: `pricing:GetProducts` (`us-east-1`), `ce:GetCostAndUsage`, `cloudwatch:GetMetricStatistics`

---

## 2. Explicit Connection & Verification States

| UI / API Label | Meaning |
|---|---|
| `NOT CONNECTED` | No AWS connection configured or STS credentials unavailable. |
| `CONNECTED` | STS validation (`GetCallerIdentity`) succeeded for the registered role & region. |
| `ERROR` | Role ARN validation failed or STS rejected `AssumeRole`. |
| `LIVE AWS · COMPLETE` | Discovery completed cleanly across supported services. |
| `LIVE AWS · PARTIAL` | Some services succeeded while others returned `AccessDenied`; details shown per service in Discovery Permission Report. |

---

## 3. Capabilities Enabled When Connected

1. **Paginated Live Resource Discovery (`POST /api/v1/aws/connections/{id}/discover`)**: Collects up to **15 resource types** (`aws_vpc`, `aws_subnet`, `aws_security_group`, `aws_instance`, `aws_route_table`, `aws_internet_gateway`, `aws_nat_gateway`, `aws_network_interface`, `aws_network_acl`, `aws_s3_bucket`, `aws_rds_instance`, `aws_lb`, `aws_lb_target_group`, `aws_lb_listener`, `aws_iam_role`) into a tenant-scoped `InfrastructureSnapshot` with explicit AWS topology relationships.
2. **Live AWS Security Posture Audit (`AWSSecurityAuditor`)**: Evaluates `AWS-SEC-001`..`AWS-SEC-005` on discovered resources, tagged explicitly as `LIVE AWS CONFIG` (`detection_source = aws_live_config`) and deduplicated cleanly.
3. **Live CloudWatch Telemetry (`GET /api/v1/aws/connections/{id}/metrics`)**: Queries read-only EC2 `CPUUtilization`, RDS `DatabaseConnections`/`ReadLatency`, and ALB `RequestCount`, displaying `LIVE METRICS` or `UNAVAILABLE METRICS` (never fabricated).
4. **Live AWS Pricing API & Cost Explorer (`GET /api/v1/cost/actual-billing`)**: Supports `AWS PRICING API ESTIMATE` and 30-day `ACTUAL AWS BILLING DATA`.

> **Environment Disclosure**: `boto3==1.35.80` is included in `backend/requirements.txt`, while live AWS execution requires valid IAM role permissions. Offline automated tests validate this integration using mocked Boto3 clients, and unconfigured deployments display `NOT CONNECTED`.
