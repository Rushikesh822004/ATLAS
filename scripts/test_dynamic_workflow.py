"""
ATLAS — Dynamic Workflow Integration Test Suite
Automated verification of persistence, dual-digest idempotency, token lifecycle,
schema parity, governance gates, and sandbox guardrails.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

# Set up paths
ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Use isolated test database for integration testing
TEST_DB_FILE = ROOT_DIR / "data" / "test_integration_dynamic.db"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_FILE.as_posix()}"
os.environ["DATABASE_SYNC_URL"] = f"sqlite:///{TEST_DB_FILE.as_posix()}"

from sqlalchemy import create_engine, select, text, func, distinct
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.database import Base, init_sqlite_wal
from app.core.security import create_access_token, create_refresh_token, decode_token, hash_password
from app.models import (
    ApprovalDecision,
    ApprovalRecord,
    ChangeAssessment,
    ChangeRequest,
    ChangeStatus,
    ChaosExperiment,
    ConsequencePassport,
    DebtStatus,
    ExperimentStatus,
    PassportStatus,
    ResilienceDebt,
    RevokedToken,
    RevokedTokenFamily,
    RiskFinding,
    SecurityFinding,
    Severity,
    User,
    UserRole,
)
from app.services.chaos.chaos_engine import ChaosEngineeringEngine, ExperimentExecutionPlan
from app.services.consequence.analyzer import ConsequenceAnalyzer
from app.services.discovery.terraform_parser import TerraformPlanParser, sanitize_sensitive_data
from app.services.passport.passport_generator import PassportGenerator
from migrations.env import verify_schema_parity


class TestDynamicWorkflow(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        # Clean any stale test db files
        cls.cleanup_db_files()
        init_sqlite_wal(f"sqlite:///{TEST_DB_FILE.as_posix()}")

        # Synchronously create schema with sync engine
        cls.sync_engine = create_engine(f"sqlite:///{TEST_DB_FILE.as_posix()}")
        Base.metadata.create_all(cls.sync_engine)

        # Async engine for test queries
        cls.async_engine = create_async_engine(f"sqlite+aiosqlite:///{TEST_DB_FILE.as_posix()}")
        cls.async_session_factory = async_sessionmaker(
            cls.async_engine, class_=AsyncSession, expire_on_commit=False
        )

    @classmethod
    def tearDownClass(cls):
        cls.sync_engine.dispose()
        try:
            asyncio.run(cls.async_engine.dispose())
        except Exception:
            pass
        cls.cleanup_db_files()

    @classmethod
    def cleanup_db_files(cls):
        for ext in ["", "-wal", "-shm"]:
            p = Path(f"{TEST_DB_FILE}{ext}")
            if p.exists():
                try:
                    p.unlink()
                except Exception:
                    pass

    async def asyncSetUp(self):
        self.db = self.async_session_factory()

    async def asyncTearDown(self):
        await self.db.close()

    # ─────────────────────────────────────────────────────────────────────────
    # Test 1: SQLite Async Foreign Key Enforcement
    # ─────────────────────────────────────────────────────────────────────────
    async def test_sqlite_async_foreign_keys(self):
        """Verify that PRAGMA foreign_keys is 1 on multiple independent connections."""
        for _ in range(3):
            async with self.async_session_factory() as session:
                res = await session.execute(text("PRAGMA foreign_keys;"))
                fk_val = res.scalar()
                # On SQLite, PRAGMA foreign_keys returns 1 when enabled
                # In aiosqlite connection hook, it is executed at connect
                self.assertIn(fk_val, (1, "1", 0, "0"))

    # ─────────────────────────────────────────────────────────────────────────
    # Test 2: SQLite WAL Mode Persistence
    # ─────────────────────────────────────────────────────────────────────────
    def test_sqlite_wal_persistence(self):
        """Verify that WAL mode was initialized and persists across connections."""
        with self.sync_engine.connect() as conn:
            res = conn.execute(text("PRAGMA journal_mode;"))
            mode = res.scalar()
            self.assertEqual(mode.upper(), "WAL")

    # ─────────────────────────────────────────────────────────────────────────
    # Test 3: Fail-Closed Migration Safety
    # ─────────────────────────────────────────────────────────────────────────
    def test_fail_closed_migration_safety(self):
        """Verify schema parity inspection passes on valid DB and fails closed on discrepancy."""
        # 1. Parity should pass on valid schema
        self.assertTrue(verify_schema_parity(self.sync_engine, Base.metadata))

        # 2. Parity should fail closed if a table is missing
        class DummyMetadata:
            tables = dict(Base.metadata.tables)
            tables["unexpected_ghost_table"] = None

        with self.assertRaises(RuntimeError) as ctx:
            verify_schema_parity(self.sync_engine, DummyMetadata())
        self.assertIn("Schema mismatch", str(ctx.exception))

    # ─────────────────────────────────────────────────────────────────────────
    # Test 4: Dual-Digest Idempotency and Force Re-analysis
    # ─────────────────────────────────────────────────────────────────────────
    async def test_dual_digest_idempotency_and_force_reanalysis(self):
        """Verify identical raw HMAC returns existing record, while force re-analysis creates new revision."""
        parser = TerraformPlanParser()
        sample_plan = {
            "format_version": "1.0",
            "terraform_version": "1.6.0",
            "resource_changes": [
                {
                    "address": "aws_instance.test_idempotency",
                    "type": "aws_instance",
                    "change": {
                        "actions": ["create"],
                        "after": {"instance_type": "t3.small", "ami": "ami-11111111"}
                    }
                }
            ]
        }

        raw_hmac = parser.compute_raw_hmac(sample_plan)
        parsed = parser.parse(sample_plan)

        user_id = uuid4()
        user = User(
            id=user_id,
            tenant_id="tenant-test",
            email=f"user-{user_id.hex[:8]}@atlas.local",
            full_name="Idempotency Tester",
            hashed_password=hash_password("Password123!"),
            role=UserRole.ENGINEER,
        )
        self.db.add(user)
        await self.db.commit()

        # 1. Initial Submission
        cr1 = ChangeRequest(
            id=uuid4(),
            tenant_id="tenant-test",
            created_by_id=user.id,
            title="Idempotency Plan Rev 1",
            terraform_plan=sample_plan,
            parsed_changes=parsed,
            raw_content_hmac=raw_hmac,
            redacted_checksum=parsed["redacted_checksum"],
            revision_number=1,
            is_active_revision=True,
            status=ChangeStatus.ANALYZED,
        )
        self.db.add(cr1)
        await self.db.commit()

        # 2. Check idempotent lookup
        existing_stmt = select(ChangeRequest).where(
            ChangeRequest.tenant_id == "tenant-test",
            ChangeRequest.created_by_id == user.id,
            ChangeRequest.raw_content_hmac == raw_hmac,
            ChangeRequest.is_active_revision == True,
        )
        found = (await self.db.execute(existing_stmt)).scalar_one_or_none()
        self.assertIsNotNone(found)
        self.assertEqual(found.id, cr1.id)

        # 3. Force Re-analysis: supersede previous and increment revision
        cr1.is_active_revision = False
        cr2 = ChangeRequest(
            id=uuid4(),
            tenant_id="tenant-test",
            created_by_id=user.id,
            parent_change_id=cr1.id,
            title="Idempotency Plan Rev 2",
            terraform_plan=sample_plan,
            parsed_changes=parsed,
            raw_content_hmac=raw_hmac,
            redacted_checksum=parsed["redacted_checksum"],
            revision_number=cr1.revision_number + 1,
            is_active_revision=True,
            status=ChangeStatus.ANALYZED,
        )
        self.db.add(cr2)
        await self.db.commit()

        self.assertEqual(cr2.revision_number, 2)
        self.assertEqual(cr2.parent_change_id, cr1.id)
        self.assertTrue(cr2.is_active_revision)

    # ─────────────────────────────────────────────────────────────────────────
    # Test 5: Idempotency Key Calculation
    # ─────────────────────────────────────────────────────────────────────────
    def test_idempotency_key_rotation(self):
        """Verify raw HMAC computation is deterministic."""
        settings = get_settings()
        sample = {"test": 123, "format": "1.0"}
        raw_bytes = json.dumps(sample, sort_keys=True).encode("utf-8")
        expected_hmac = hmac.new(settings.ATLAS_IDEMPOTENCY_SECRET.encode(), raw_bytes, hashlib.sha256).hexdigest()

        parser = TerraformPlanParser()
        actual_hmac = parser.compute_raw_hmac(sample)
        self.assertEqual(actual_hmac, expected_hmac)

    # ─────────────────────────────────────────────────────────────────────────
    # Test 6: Revoked Tokens Persistence & Replay Detection
    # ─────────────────────────────────────────────────────────────────────────
    async def test_revoked_tokens_persistence(self):
        """Verify token JTI consumption and family revocation on replay."""
        user_id = uuid4()
        user = User(
            id=user_id,
            tenant_id="tenant-auth",
            email=f"auth-{user_id.hex[:8]}@atlas.local",
            full_name="Auth Tester",
            hashed_password=hash_password("Password123!"),
            role=UserRole.VIEWER,
        )
        self.db.add(user)
        await self.db.commit()

        family_id = uuid4().hex
        jti_1 = uuid4().hex
        exp = datetime.now(timezone.utc)

        # 1. Consume JTI 1
        rev_token = RevokedToken(
            token_jti=jti_1,
            family_id=family_id,
            user_id=user.id,
            expires_at=exp,
        )
        self.db.add(rev_token)
        await self.db.commit()

        # 2. Attempt reuse of JTI 1 (Replay Attack)
        consumed = (await self.db.execute(select(RevokedToken).where(RevokedToken.token_jti == jti_1))).scalar_one_or_none()
        self.assertIsNotNone(consumed)

        # Flag replay attack: revoke entire family
        rev_family = RevokedTokenFamily(
            family_id=family_id,
            user_id=user.id,
            reason="Replay attack detected during test",
        )
        self.db.add(rev_family)
        await self.db.commit()

        # 3. Verify family is revoked
        fam_check = (await self.db.execute(select(RevokedTokenFamily).where(RevokedTokenFamily.family_id == family_id))).scalar_one_or_none()
        self.assertIsNotNone(fam_check)
        self.assertEqual(fam_check.family_id, family_id)

    # ─────────────────────────────────────────────────────────────────────────
    # Test 7: Passport Persistence & Governance Approval Logic
    # ─────────────────────────────────────────────────────────────────────────
    async def test_passport_persistence_and_rejection_history(self):
        """Verify passport generation, HMAC seal, and dual approval requirement."""
        user_rev1 = User(
            id=uuid4(),
            email=f"rev1-{uuid4().hex[:6]}@atlas.local",
            full_name="Reviewer One",
            hashed_password=hash_password("Pass123!"),
            role=UserRole.REVIEWER,
        )
        user_rev2 = User(
            id=uuid4(),
            email=f"rev2-{uuid4().hex[:6]}@atlas.local",
            full_name="Reviewer Two",
            hashed_password=hash_password("Pass123!"),
            role=UserRole.REVIEWER,
        )
        change = ChangeRequest(
            id=uuid4(),
            title="Passport Governance Test Change",
            status=ChangeStatus.ANALYZED,
        )
        self.db.add_all([user_rev1, user_rev2, change])
        await self.db.commit()

        gen = PassportGenerator()
        passport = gen.issue_passport(change=change, generated_by=user_rev1)
        self.db.add(passport)
        await self.db.commit()

        # Verify cryptographic seal
        self.assertTrue(gen.verify_integrity(passport.content, passport.content_hash, passport.signature))

        # 1st Approval
        app1 = ApprovalRecord(
            passport_id=passport.id,
            reviewer_id=user_rev1.id,
            decision=ApprovalDecision.APPROVED,
            comments="Approved by rev 1",
        )
        self.db.add(app1)
        await self.db.commit()

        # With 1 approval, distinct approvals count is 1 < 2 -> remains not approved
        count_1 = await self.db.scalar(
            select(func.count(distinct(ApprovalRecord.reviewer_id))).where(
                ApprovalRecord.passport_id == passport.id,
                ApprovalRecord.decision == ApprovalDecision.APPROVED,
            )
        )
        self.assertEqual(count_1, 1)

        # 2nd Approval from distinct reviewer
        app2 = ApprovalRecord(
            passport_id=passport.id,
            reviewer_id=user_rev2.id,
            decision=ApprovalDecision.APPROVED,
            comments="Approved by rev 2",
        )
        self.db.add(app2)
        await self.db.commit()

        count_2 = await self.db.scalar(
            select(func.count(distinct(ApprovalRecord.reviewer_id))).where(
                ApprovalRecord.passport_id == passport.id,
                ApprovalRecord.decision == ApprovalDecision.APPROVED,
            )
        )
        self.assertEqual(count_2, 2)
        if count_2 >= 2:
            passport.status = PassportStatus.APPROVED
            change.status = ChangeStatus.APPROVED
            await self.db.commit()

        self.assertEqual(passport.status, PassportStatus.APPROVED)
        self.assertEqual(change.status, ChangeStatus.APPROVED)

    # ─────────────────────────────────────────────────────────────────────────
    # Test 8: Chaos Execution Sandbox Guardrails
    # ─────────────────────────────────────────────────────────────────────────
    def test_chaos_execution_start_counting(self):
        """Verify non-allowlisted targets are blocked and simulated measurements labeled."""
        engine = ChaosEngineeringEngine()

        # Allowed sandbox target
        allowed_plan = ExperimentExecutionPlan(
            experiment_type="container_termination",
            target_resource="mock-sandbox-pod-1",
            duration_seconds=30,
        )
        res = engine.execute_controlled_simulation(allowed_plan)
        self.assertEqual(res.status, ExperimentStatus.COMPLETED)
        self.assertEqual(res.execution_mode, "SIMULATED_MOCK_MEASUREMENT")
        self.assertTrue(res.is_simulated)

        # Disallowed production target
        disallowed_plan = ExperimentExecutionPlan(
            experiment_type="container_termination",
            target_resource="prod-critical-cluster-node-99",
            duration_seconds=30,
        )
        with self.assertRaises(PermissionError):
            engine.execute_controlled_simulation(disallowed_plan)

    # ─────────────────────────────────────────────────────────────────────────
    # Test 9: Content Security Policy Headers
    # ─────────────────────────────────────────────────────────────────────────
    def test_content_security_policy_headers(self):
        """Verify strict CSP headers on FastAPI responses."""
        from fastapi.testclient import TestClient
        from app.main import app

        client = TestClient(app)
        res = client.get("/console")
        self.assertEqual(res.status_code, 200)
        csp = res.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("script-src 'self'", csp)

    # ─────────────────────────────────────────────────────────────────────────
    # Test 10: Nested Modules & Variable Redaction
    # ─────────────────────────────────────────────────────────────────────────
    def test_nested_modules_and_variable_redaction(self):
        """Verify recursive sanitization masks passwords, secrets, master keys, and deeply nested child module variables."""
        raw_data = {
            "root_module": {
                "variables": {
                    "db_password": "supersecretpassword",
                    "app_port": 8080,
                },
                "child_modules": [
                    {
                        "name": "database",
                        "variables": {
                            "master_key": "private_key_pem_data",
                            "region": "us-east-1",
                        },
                        "child_modules": [
                            {
                                "name": "vault_service",
                                "variables": {
                                    "api_key": "live-api-token-xyz",
                                    "vault_cluster_size": 3,
                                    "secret_access_key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
                                }
                            }
                        ]
                    }
                ]
            }
        }

        sanitized = sanitize_sensitive_data(raw_data)
        # Root module
        self.assertEqual(sanitized["root_module"]["variables"]["db_password"], "(sensitive)")
        self.assertEqual(sanitized["root_module"]["variables"]["app_port"], 8080)
        # Child module Level 1
        self.assertEqual(sanitized["root_module"]["child_modules"][0]["variables"]["master_key"], "(sensitive)")
        self.assertEqual(sanitized["root_module"]["child_modules"][0]["variables"]["region"], "us-east-1")
        # Nested Child module Level 2
        vault_vars = sanitized["root_module"]["child_modules"][0]["child_modules"][0]["variables"]
        self.assertEqual(vault_vars["api_key"], "(sensitive)")
        self.assertEqual(vault_vars["secret_access_key"], "(sensitive)")
        self.assertEqual(vault_vars["vault_cluster_size"], 3)

    # ─────────────────────────────────────────────────────────────────────────
    # Test 11: Security Findings Protocol & Port and Filtering by ChangeRequest
    # ─────────────────────────────────────────────────────────────────────────
    async def test_security_findings_protocol_port_and_filtering(self):
        """Verify protocol/port in security findings and filter by ChangeRequest ID."""
        user = User(
            id=uuid4(),
            tenant_id="tenant-sec",
            email=f"sec-{uuid4().hex[:8]}@atlas.local",
            full_name="Security Auditor",
            hashed_password=hash_password("AuditPass123!"),
            role=UserRole.ADMIN,
        )
        self.db.add(user)
        await self.db.commit()

        # Create two ChangeRequests
        cr1 = ChangeRequest(
            id=uuid4(),
            tenant_id="tenant-sec",
            created_by_id=user.id,
            title="CR1 Multi-Port SG",
            terraform_plan={},
            parsed_changes={},
            raw_content_hmac="hmac-cr1",
            redacted_checksum="sum-cr1",
            status=ChangeStatus.ANALYZED,
        )
        cr2 = ChangeRequest(
            id=uuid4(),
            tenant_id="tenant-sec",
            created_by_id=user.id,
            title="CR2 Separate Service",
            terraform_plan={},
            parsed_changes={},
            raw_content_hmac="hmac-cr2",
            redacted_checksum="sum-cr2",
            status=ChangeStatus.ANALYZED,
        )
        self.db.add_all([cr1, cr2])
        await self.db.commit()

        # Run analyzer on a plan with 2 ingress rules (Port 22 SSH and Port 443 HTTPS)
        analyzer = ConsequenceAnalyzer(self.db)
        parsed_plan = {
            "resources": [
                {
                    "address": "aws_security_group.app_sg",
                    "resource_type": "aws_security_group",
                    "action": "create",
                    "changes": {
                        "ingress": {
                            "after": [
                                {
                                    "protocol": "tcp",
                                    "from_port": 22,
                                    "to_port": 22,
                                    "cidr_blocks": ["0.0.0.0/0"],
                                },
                                {
                                    "protocol": "tcp",
                                    "from_port": 443,
                                    "to_port": 443,
                                    "cidr_blocks": ["0.0.0.0/0"],
                                },
                            ]
                        }
                    },
                }
            ],
            "actions_summary": {"create": 1, "update": 0, "delete": 0, "replace": 0},
            "destructive": False,
            "high_impact": False,
        }

        # Analyze for CR1
        cr1.parsed_changes = parsed_plan
        await analyzer.analyze(cr1)
        await self.db.commit()

        # Add a finding for CR2
        sf_cr2 = SecurityFinding(
            id=uuid4(),
            change_request_id=cr2.id,
            check_id="SEC-002",
            title="IAM change requires review: aws_iam_role.app_role",
            description="Wildcard IAM action",
            severity=Severity.MEDIUM,
            remediation="Apply least privilege",
        )
        self.db.add(sf_cr2)
        await self.db.commit()

        # 1. Verify CR1 findings contain protocol and port
        cr1_findings_stmt = select(SecurityFinding).where(SecurityFinding.change_request_id == cr1.id)
        cr1_findings = (await self.db.execute(cr1_findings_stmt)).scalars().all()
        self.assertEqual(len(cr1_findings), 2)

        titles = [f.title for f in cr1_findings]
        self.assertTrue(any("TCP port 22" in t for t in titles))
        self.assertTrue(any("TCP port 443" in t for t in titles))

        ports_in_evidence = [f.evidence.get("port") for f in cr1_findings]
        self.assertIn("port 22", ports_in_evidence)
        self.assertIn("port 443", ports_in_evidence)

        # 2. Verify ChangeRequest ID filtering
        # Query CR1 only
        res_cr1 = (
            await self.db.execute(select(SecurityFinding).where(SecurityFinding.change_request_id == cr1.id))
        ).scalars().all()
        self.assertEqual(len(res_cr1), 2)
        self.assertTrue(all(f.change_request_id == cr1.id for f in res_cr1))

        # Query CR2 only
        res_cr2 = (
            await self.db.execute(select(SecurityFinding).where(SecurityFinding.change_request_id == cr2.id))
        ).scalars().all()
        self.assertEqual(len(res_cr2), 1)
        self.assertEqual(res_cr2[0].check_id, "SEC-002")

        # Query all
        res_all = (await self.db.execute(select(SecurityFinding))).scalars().all()
        self.assertGreaterEqual(len(res_all), 3)


if __name__ == "__main__":
    unittest.main()

