# ATLAS — Production Deployment Guide

## 1. AWS Target Architecture

In production, ATLAS deploys into a dedicated VPC using AWS managed services:

```mermaid
graph TD
    ALB[Application Load Balancer] --> ECS[Amazon ECS / Fargate]
    ECS --> RDS[(Amazon Aurora PostgreSQL)]
    ECS --> ElastiCache[(Amazon ElastiCache Redis)]
    ECS --> S3[(Amazon S3 Passports Bucket)]
    ECS --> CloudWatch[Amazon CloudWatch Logs & Metrics]
```

---

## 2. Infrastructure as Code (Terraform)

Terraform modules for AWS provisioning are organized in `infra/terraform/`:
- `modules/networking`: VPC, subnets, route tables, and NAT gateways.
- `modules/ecs`: ECS Cluster, Task Definitions, and Service configurations.
- `modules/rds`: PostgreSQL database instance with automated backup retention.
- `modules/s3`: Encrypted S3 bucket with versioning and lifecycle rules for Passport archiving.

To deploy via Terraform:
```powershell
cd d:\ATLAS\infra\terraform\environments\staging
terraform init
terraform plan -out=tfplan
terraform apply tfplan
```
