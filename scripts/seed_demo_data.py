"""
ATLAS — Seed Demonstration Data Script
Initializes the database with:
- Admin user: admin@atlas.local / Admin12345!
- Engineer user: engineer@atlas.local / Engineer12345!
- Base infrastructure snapshot
- A real analyzed change request with dependency graph, blast radius, and findings
- An issued Cloud Consequence Passport
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from app.core.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.models import (
    Base,
    User,
    UserRole,
    InfrastructureSnapshot,
    InfrastructureResource,
    HealthStatus,
    ChangeRequest,
    ChangeStatus,
    ConsequencePassport,
    PassportStatus,
)
from app.services.consequence.analyzer import ConsequenceAnalyzer
from app.services.discovery.terraform_parser import TerraformPlanParser
from app.services.passport.passport_generator import PassportGenerator
from app.services.cost.cost_engine import CostIntelligenceEngine


async def seed():
    print("Connecting to database and verifying schema...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        # 1. Create Default Users
        from sqlalchemy import select
        res = await session.execute(select(User).where(User.email == "admin@atlas.local"))
        admin = res.scalar_one_or_none()
        if not admin:
            admin = User(
                email="admin@atlas.local",
                full_name="Lead Cloud Architect",
                hashed_password=hash_password("Admin12345!"),
                role=UserRole.ADMIN,
                is_active=True,
            )
            session.add(admin)
            print("✓ Created default admin user (admin@atlas.local / Admin12345!)")

        res_eng = await session.execute(select(User).where(User.email == "engineer@atlas.local"))
        engineer = res_eng.scalar_one_or_none()
        if not engineer:
            engineer = User(
                email="engineer@atlas.local",
                full_name="Senior DevOps Engineer",
                hashed_password=hash_password("Engineer12345!"),
                role=UserRole.ENGINEER,
                is_active=True,
            )
            session.add(engineer)
            print("✓ Created default engineer user (engineer@atlas.local / Engineer12345!)")

        await session.commit()
        await session.refresh(admin)

        # 2. Create Infrastructure Snapshot
        res_snap = await session.execute(select(InfrastructureSnapshot).limit(1))
        snapshot = res_snap.scalar_one_or_none()
        if not snapshot:
            snapshot = InfrastructureSnapshot(
                tenant_id=admin.tenant_id,
                created_by_id=admin.id,
                name="AWS US-East-1 Production Topology",
                version="2026.10",
                description="Production cloud baseline snapshot before Q4 changes",
                checksum=hashlib.sha256(b"prod-baseline-v1").hexdigest(),
                resource_data={"environment": "production", "region": "us-east-1"},
            )
            session.add(snapshot)
            await session.flush()

            # Add resources
            resources_data = [
                ("aws_vpc", "vpc-0a1b2c3d4e5f6g7h8", "production-vpc", "network", HealthStatus.HEALTHY),
                ("aws_subnet", "subnet-0123456789abcdef0", "production-public-subnet-a", "network", HealthStatus.HEALTHY),
                ("aws_rds_instance", "rds-prod-postgres-main", "prod-customer-db", "database", HealthStatus.HEALTHY),
                ("aws_security_group", "sg-0987654321fedcba0", "frontend-sg", "security", HealthStatus.HEALTHY),
                ("aws_instance", "i-01122334455667788", "api-gateway-node-1", "compute", HealthStatus.HEALTHY),
            ]
            for r_type, r_id, r_name, r_prov, r_health in resources_data:
                res_obj = InfrastructureResource(
                    snapshot_id=snapshot.id,
                    resource_type=r_type,
                    resource_id=r_id,
                    resource_name=r_name,
                    provider="aws",
                    region="us-east-1",
                    health_status=r_health,
                    configuration={"environment": "production"},
                    tags={"Environment": "production", "ManagedBy": "ATLAS"},
                )
                session.add(res_obj)

            print("✓ Created production baseline infrastructure snapshot with 5 resources")

        # 3. Create Sample Change Request from sample_terraform_plan.json
        plan_file = Path(__file__).parent / "sample_terraform_plan.json"
        if plan_file.exists():
            with open(plan_file, "r") as f:
                plan_json = json.load(f)

            parser = TerraformPlanParser()
            parsed = parser.parse(plan_json)

            res_cr = await session.execute(select(ChangeRequest).where(ChangeRequest.title == "Q4 Database & Ingress Migration"))
            cr = res_cr.scalar_one_or_none()
            if not cr:
                cr = ChangeRequest(
                    tenant_id=admin.tenant_id,
                    created_by_id=admin.id,
                    snapshot_id=snapshot.id,
                    title="Q4 Database & Ingress Migration",
                    description="Decommissions legacy RDS instance and opens public HTTP/HTTPS ingress on frontend security group.",
                    terraform_plan=plan_json,
                    parsed_changes=parsed,
                    raw_content_hmac=parser.compute_raw_hmac(plan_json),
                    redacted_checksum=parsed["redacted_checksum"],
                    status=ChangeStatus.ANALYZING,
                )
                session.add(cr)
                await session.flush()

                # Run Consequence Analyzer
                analyzer = ConsequenceAnalyzer(session)
                assessment = await analyzer.analyze(cr)
                cr.status = ChangeStatus.ANALYZED
                await session.commit()
                await session.refresh(cr)
                print(f"✓ Created and analyzed change request: '{cr.title}' (Risk Score: {assessment.risk_score})")

                # 4. Generate Cloud Consequence Passport using canonical HMAC generator
                cost_report = CostIntelligenceEngine().analyze_plan_cost(parsed.get("resources", []))
                generator = PassportGenerator()
                passport = generator.issue_passport(
                    change=cr,
                    assessment=assessment,
                    generated_by=admin,
                    cost_impact={
                        "estimated_monthly_delta_usd": cost_report.monthly_net_delta,
                        "total_monthly_after_usd": cost_report.total_monthly_after,
                        "total_monthly_before_usd": cost_report.total_monthly_before,
                        "anomalies": cost_report.anomalies,
                        "pricing_source": cost_report.pricing_source,
                        "is_estimate": True,
                    },
                )
                passport.passport_number = "CCP-2026-0001"
                session.add(passport)
                await session.commit()
                print(f"✓ Issued Cloud Consequence Passport: {passport.passport_number}")

    print("\nDemonstration environment seeded successfully!")


if __name__ == "__main__":
    asyncio.run(seed())
