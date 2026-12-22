"""
ATLAS — E2E Test Database Setup & Seeding
Initializes a clean, isolated temporary SQLite database for Playwright E2E testing.
Enforces a hard fail-closed guardrail preventing any connection to data/atlas_persistent.db.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Default E2E DB path if not provided in environment
E2E_DB_FILE = ROOT_DIR / "data" / "e2e_test_temp.db"

db_url = os.environ.get("DATABASE_URL", f"sqlite+aiosqlite:///{E2E_DB_FILE.as_posix()}")
clean_db = db_url.split(":///")[-1].split("?")[0].replace("\\", "/").lower()

# ─────────────────────────────────────────────────────────────────────────────
# FAIL-CLOSED E2E DATABASE GUARDRAIL (Requirement 2)
# ─────────────────────────────────────────────────────────────────────────────
if not db_url or "atlas_persistent.db" in clean_db:
    sys.stderr.write(
        "\n" + "!" * 80 + "\n"
        "FATAL E2E ISOLATION VIOLATION:\n"
        "E2E setup attempted to execute against data/atlas_persistent.db!\n"
        f"Configured DATABASE_URL was: '{db_url}'\n"
        "Playwright is strictly forbidden from mutating the persistent demo database.\n"
        + "!" * 80 + "\n\n"
    )
    sys.stderr.flush()
    sys.exit(1)

os.environ["DATABASE_URL"] = db_url
os.environ["DATABASE_SYNC_URL"] = f"sqlite:///{E2E_DB_FILE.as_posix()}"
os.environ["ATLAS_TESTING"] = "1"
os.environ["ATLAS_E2E_MODE"] = "1"

# Clean any existing files for the temporary E2E database
for ext in ["", "-wal", "-shm"]:
    p = Path(f"{E2E_DB_FILE}{ext}")
    if p.exists():
        try:
            p.unlink()
        except Exception:
            pass

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base, init_sqlite_wal
from app.core.security import hash_password
from app.models import (
    ChangeAssessment,
    ChangeRequest,
    ChangeStatus,
    ConsequencePassport,
    DebtStatus,
    HealthStatus,
    InfrastructureResource,
    InfrastructureSnapshot,
    PassportStatus,
    ResilienceDebt,
    RiskLevel,
    Severity,
    User,
    UserRole,
)
from app.services.consequence.analyzer import ConsequenceAnalyzer
from app.services.discovery.terraform_parser import TerraformPlanParser
from app.services.passport.passport_generator import PassportGenerator


def setup_and_seed():
    init_sqlite_wal(f"sqlite:///{E2E_DB_FILE.as_posix()}")

    # 1. Cleanly recreate schema
    sync_engine = create_engine(f"sqlite:///{E2E_DB_FILE.as_posix()}")
    with sync_engine.begin() as conn:
        Base.metadata.drop_all(conn)
        Base.metadata.create_all(conn)

    # 2. Synchronous Seeding
    with Session(sync_engine) as session:
        # Users
        admin = User(
            email="admin@atlas.local",
            full_name="Lead Cloud Architect",
            hashed_password=hash_password("Admin12345!"),
            role=UserRole.ADMIN,
            is_active=True,
        )
        engineer = User(
            email="engineer@atlas.local",
            full_name="Senior DevOps Engineer",
            hashed_password=hash_password("Engineer12345!"),
            role=UserRole.ENGINEER,
            is_active=True,
        )
        session.add_all([admin, engineer])
        session.commit()
        session.refresh(admin)

        # Snapshot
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
        session.flush()

        # 5 Resources
        resources = [
            InfrastructureResource(
                snapshot_id=snapshot.id,
                resource_type="aws_vpc",
                resource_id="vpc-0a1b2c3d4e5f6g7h8",
                resource_name="production-vpc",
                provider="aws",
                region="us-east-1",
                health_status=HealthStatus.HEALTHY,
                configuration={"environment": "production"},
                tags={"Environment": "production", "ManagedBy": "ATLAS"},
            ),
            InfrastructureResource(
                snapshot_id=snapshot.id,
                resource_type="aws_subnet",
                resource_id="subnet-0123456789abcdef0",
                resource_name="production-public-subnet-a",
                provider="aws",
                region="us-east-1",
                health_status=HealthStatus.HEALTHY,
                configuration={"environment": "production", "vpc_id": "vpc-0a1b2c3d4e5f6g7h8"},
                tags={"Environment": "production", "ManagedBy": "ATLAS"},
            ),
            InfrastructureResource(
                snapshot_id=snapshot.id,
                resource_type="aws_rds_instance",
                resource_id="rds-prod-postgres-main",
                resource_name="prod-customer-db",
                provider="aws",
                region="us-east-1",
                health_status=HealthStatus.HEALTHY,
                configuration={"environment": "production"},
                tags={"Environment": "production", "ManagedBy": "ATLAS"},
            ),
            InfrastructureResource(
                snapshot_id=snapshot.id,
                resource_type="aws_security_group",
                resource_id="sg-0987654321fedcba0",
                resource_name="frontend-sg",
                provider="aws",
                region="us-east-1",
                health_status=HealthStatus.HEALTHY,
                configuration={"environment": "production"},
                tags={"Environment": "production", "ManagedBy": "ATLAS"},
            ),
            InfrastructureResource(
                snapshot_id=snapshot.id,
                resource_type="aws_instance",
                resource_id="i-01122334455667788",
                resource_name="api-gateway-node-1",
                provider="aws",
                region="us-east-1",
                health_status=HealthStatus.HEALTHY,
                configuration={"environment": "production", "subnet_id": "subnet-0123456789abcdef0"},
                tags={"Environment": "production", "ManagedBy": "ATLAS"},
            ),
        ]
        session.add_all(resources)

        # 2 Clean Resilience Debt Items in OPEN status (explicitly scoped to default tenant admin)
        debt1 = ResilienceDebt(
            reported_by_id=admin.id,
            title="Unverified database backup before deletion: aws_rds_instance.primary_db",
            description="RDS instance is scheduled for deletion without pre-flight backup snapshot confirmation.",
            severity=Severity.CRITICAL,
            status=DebtStatus.OPEN,
            evidence={},
            affected_resources=["aws_rds_instance.primary_db"],
            suggested_remediation="Verify automated backup retention or create final snapshot.",
            owner="Database Team",
            resolved_at=None,
            accepted_at=None,
        )
        debt2 = ResilienceDebt(
            reported_by_id=admin.id,
            title="Verify instance monitoring for aws_instance.api_gateway_node",
            description="Instance monitoring frequency should be set to detailed for production api gateway.",
            severity=Severity.LOW,
            status=DebtStatus.OPEN,
            evidence={},
            affected_resources=["aws_instance.api_gateway_node"],
            suggested_remediation="Enable detailed monitoring in CloudWatch.",
            owner="DevOps Team",
            resolved_at=None,
            accepted_at=None,
        )
        session.add_all([debt1, debt2])

        # Sample Change Requests & Passport
        plan_file = ROOT_DIR / "scripts" / "sample_terraform_plan.json"
        if plan_file.exists():
            with open(plan_file, "r") as f:
                plan_json = json.load(f)
            parser = TerraformPlanParser()
            parsed = parser.parse(plan_json)

            # 1. Change Request 1 (With Assessment and Issued Passport)
            cr = ChangeRequest(
                created_by_id=admin.id,
                snapshot_id=snapshot.id,
                title="Q4 Database & Ingress Migration",
                description="Decommissions legacy RDS instance and opens public HTTP/HTTPS ingress on frontend security group.",
                terraform_plan=plan_json,
                parsed_changes=parsed,
                raw_content_hmac=parser.compute_raw_hmac(plan_json),
                redacted_checksum=parsed["redacted_checksum"],
                status=ChangeStatus.ANALYZED,
            )
            session.add(cr)
            session.flush()

            assessment1 = ChangeAssessment(
                change_request_id=cr.id,
                risk_score=75.0,
                risk_level=RiskLevel.HIGH,
                blast_radius={"total_affected": 2},
                summary={"analysis_note": "Automated blast radius assessment complete."},
            )
            session.add(assessment1)
            session.flush()

            generator = PassportGenerator()
            passport = generator.issue_passport(
                change=cr,
                assessment=assessment1,
                generated_by=admin,
            )
            passport.passport_number = "CCP-2026-0001"
            session.add(passport)

            # 2. Change Request 2 (With Assessment, NO Passport — Ready for Generate Action)
            cr2 = ChangeRequest(
                created_by_id=admin.id,
                snapshot_id=snapshot.id,
                title="EKS Ingress & Gateway Controller Upgrade",
                description="Upgrades Kubernetes ingress controller and applies ALB health check tuning.",
                terraform_plan=plan_json,
                parsed_changes=parsed,
                raw_content_hmac=hashlib.sha256(b"cr2-unique-plan").hexdigest(),
                redacted_checksum=hashlib.sha256(b"cr2-unique-redacted").hexdigest(),
                status=ChangeStatus.ANALYZED,
            )
            session.add(cr2)
            session.flush()

            assessment2 = ChangeAssessment(
                change_request_id=cr2.id,
                risk_score=35.0,
                risk_level=RiskLevel.MEDIUM,
                blast_radius={"total_affected": 1},
                summary={"analysis_note": "Assessment complete. Ready for cryptographic passport issuance."},
            )
            session.add(assessment2)

        session.commit()

    sync_engine.dispose()
    print(f"✓ Isolated temporary E2E database successfully created and seeded at: {E2E_DB_FILE}")


if __name__ == "__main__":
    setup_and_seed()
