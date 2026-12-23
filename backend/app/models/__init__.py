"""
ATLAS Backend — SQLAlchemy Models
All 19 database entities with proper relationships, audit fields, and dialect-neutral types.
"""
from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.core.database import Base

# ─────────────────────────────────────────────
# Dialect-Neutral Types
# ─────────────────────────────────────────────

UUID_TYPE = Uuid(as_uuid=True).with_variant(postgresql.UUID(as_uuid=True), "postgresql")
JSON_TYPE = JSON().with_variant(postgresql.JSONB, "postgresql")
ORPHANED_TENANT_ID = "__orphaned__"


# ─────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────

class UserRole(enum.StrEnum):
    ADMIN = "admin"
    ENGINEER = "engineer"
    REVIEWER = "reviewer"
    VIEWER = "viewer"


class HealthStatus(enum.StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


class ChangeStatus(enum.StrEnum):
    PENDING = "pending"
    ANALYZING = "analyzing"
    ANALYZED = "analyzed"
    APPROVED = "approved"
    REJECTED = "rejected"
    DEPLOYED = "deployed"
    FAILED = "failed"


class RiskLevel(enum.StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Severity(enum.StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class ExperimentStatus(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ABORTED = "aborted"


class ExperimentResult(enum.StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"


class PassportStatus(enum.StrEnum):
    DRAFT = "draft"
    ISSUED = "issued"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class ApprovalDecision(enum.StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    CONDITIONAL = "conditional"


class DebtStatus(enum.StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    ACCEPTED = "accepted"


# ─────────────────────────────────────────────
# Mixins
# ─────────────────────────────────────────────

class TimestampMixin:
    """Adds created_at and updated_at to any model."""
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class UUIDPrimaryKeyMixin:
    """UUID primary key using dialect-neutral UUID type."""
    id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, primary_key=True, default=uuid.uuid4
    )


# ─────────────────────────────────────────────
# 1. Identity & Token Security Models
# ─────────────────────────────────────────────

class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, default="default", index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), nullable=False, default=UserRole.VIEWER)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Relationships
    change_requests: Mapped[list[ChangeRequest]] = relationship(
        back_populates="created_by_user", foreign_keys="ChangeRequest.created_by_id"
    )
    approval_records: Mapped[list[ApprovalRecord]] = relationship(back_populates="reviewer")
    audit_events: Mapped[list[AuditEvent]] = relationship(back_populates="user")
    revoked_families: Mapped[list[RevokedTokenFamily]] = relationship(back_populates="user")
    revoked_tokens: Mapped[list[RevokedToken]] = relationship(back_populates="user")


class RevokedTokenFamily(Base):
    __tablename__ = "revoked_token_families"

    family_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    revoked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    reason: Mapped[str | None] = mapped_column(String(255))

    user: Mapped[User] = relationship(back_populates="revoked_families")
    tokens: Mapped[list[RevokedToken]] = relationship(back_populates="family")


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    token_jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    family_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("revoked_token_families.family_id", ondelete="CASCADE"), nullable=True, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    revoked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    user: Mapped[User] = relationship(back_populates="revoked_tokens")
    family: Mapped[RevokedTokenFamily | None] = relationship(back_populates="tokens")


# ─────────────────────────────────────────────
# 2. Infrastructure Memory Models
# ─────────────────────────────────────────────

class InfrastructureSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "infrastructure_snapshots"

    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, default="default", index=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    resource_data: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    resources: Mapped[list[InfrastructureResource]] = relationship(back_populates="snapshot")
    change_requests: Mapped[list[ChangeRequest]] = relationship(back_populates="snapshot")


class InfrastructureResource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "infrastructure_resources"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey("infrastructure_snapshots.id", ondelete="CASCADE"), nullable=False
    )
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(255), nullable=False)
    resource_name: Mapped[str] = mapped_column(String(255), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False, default="aws")
    region: Mapped[str | None] = mapped_column(String(50))
    availability_zone: Mapped[str | None] = mapped_column(String(50))
    configuration: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    tags: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    health_status: Mapped[HealthStatus] = mapped_column(
        Enum(HealthStatus), nullable=False, default=HealthStatus.UNKNOWN
    )

    snapshot: Mapped[InfrastructureSnapshot] = relationship(back_populates="resources")
    outgoing_relationships: Mapped[list[ResourceRelationship]] = relationship(
        back_populates="source_resource",
        foreign_keys="ResourceRelationship.source_resource_id",
    )
    incoming_relationships: Mapped[list[ResourceRelationship]] = relationship(
        back_populates="target_resource",
        foreign_keys="ResourceRelationship.target_resource_id",
    )
    cost_observations: Mapped[list[CostObservation]] = relationship(back_populates="resource")

    __table_args__ = (
        Index("idx_resource_type_snapshot", "snapshot_id", "resource_type"),
        UniqueConstraint("snapshot_id", "resource_id", name="uq_snapshot_resource"),
    )


class ResourceRelationship(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "resource_relationships"

    source_resource_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey("infrastructure_resources.id", ondelete="CASCADE"), nullable=False
    )
    target_resource_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey("infrastructure_resources.id", ondelete="CASCADE"), nullable=False
    )
    relationship_type: Mapped[str] = mapped_column(String(100), nullable=False)
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    metadata_: Mapped[dict] = mapped_column("metadata", JSON_TYPE, nullable=False, default=dict)

    source_resource: Mapped[InfrastructureResource] = relationship(
        back_populates="outgoing_relationships",
        foreign_keys=[source_resource_id],
    )
    target_resource: Mapped[InfrastructureResource] = relationship(
        back_populates="incoming_relationships",
        foreign_keys=[target_resource_id],
    )


# ─────────────────────────────────────────────
# 3. Change Ingestion & Analysis Models
# ─────────────────────────────────────────────

class ChangeRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "change_requests"

    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, default="default", index=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("infrastructure_snapshots.id", ondelete="SET NULL"), nullable=True
    )
    parent_change_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("change_requests.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    terraform_plan: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    parsed_changes: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    status: Mapped[ChangeStatus] = mapped_column(
        Enum(ChangeStatus), nullable=False, default=ChangeStatus.PENDING
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    is_active_revision: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    raw_content_hmac: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    redacted_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    created_by_user: Mapped[User | None] = relationship(
        back_populates="change_requests", foreign_keys=[created_by_id]
    )
    snapshot: Mapped[InfrastructureSnapshot | None] = relationship(back_populates="change_requests")
    assessment: Mapped[ChangeAssessment | None] = relationship(back_populates="change_request", uselist=False)
    simulation_scenarios: Mapped[list[SimulationScenario]] = relationship(back_populates="change_request")
    chaos_experiments: Mapped[list[ChaosExperiment]] = relationship(back_populates="change_request")
    security_findings: Mapped[list[SecurityFinding]] = relationship(back_populates="change_request")
    resilience_debt: Mapped[list[ResilienceDebt]] = relationship(back_populates="change_request")
    passport: Mapped[ConsequencePassport | None] = relationship(back_populates="change_request", uselist=False)

    __table_args__ = (
        Index("idx_change_request_status", "status"),
        Index("idx_change_request_created_by", "created_by_id"),
        Index(
            "uq_tenant_user_raw_hmac_active",
            "tenant_id",
            "created_by_id",
            "raw_content_hmac",
            unique=True,
            sqlite_where=text("is_active_revision = 1"),
            postgresql_where=text("is_active_revision = true"),
        ),
    )


class ChangeAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "change_assessments"

    change_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey("change_requests.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    dependency_graph: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    blast_radius: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel), nullable=False, default=RiskLevel.INFO)
    summary: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    change_request: Mapped[ChangeRequest] = relationship(back_populates="assessment")
    risk_findings: Mapped[list[RiskFinding]] = relationship(back_populates="assessment")


class RiskFinding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "risk_findings"

    assessment_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey("change_assessments.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    severity: Mapped[Severity] = mapped_column(Enum(Severity), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    affected_resources: Mapped[list] = mapped_column(JSON_TYPE, nullable=False, default=list)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)

    assessment: Mapped[ChangeAssessment] = relationship(back_populates="risk_findings")


class SimulationScenario(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "simulation_scenarios"

    tenant_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default=ORPHANED_TENANT_ID, index=True
    )
    change_request_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("change_requests.id", ondelete="SET NULL"), nullable=True
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    baseline_config: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    alternative_config: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    comparison_result: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")

    change_request: Mapped[ChangeRequest | None] = relationship(back_populates="simulation_scenarios")


# ─────────────────────────────────────────────
# 4. Resilience, Chaos & Recovery Models
# ─────────────────────────────────────────────

class ChaosExperiment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chaos_experiments"

    tenant_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default=ORPHANED_TENANT_ID, index=True
    )
    change_request_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("change_requests.id", ondelete="SET NULL"), nullable=True
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    experiment_type: Mapped[str] = mapped_column(String(100), nullable=False)
    target: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    configuration: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    status: Mapped[ExperimentStatus] = mapped_column(
        Enum(ExperimentStatus), nullable=False, default=ExperimentStatus.QUEUED
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_behavior: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    failed_requests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detection_time_seconds: Mapped[float | None] = mapped_column(Float)
    recovery_time_seconds: Mapped[float | None] = mapped_column(Float)
    result: Mapped[ExperimentResult | None] = mapped_column(Enum(ExperimentResult))
    abort_reason: Mapped[str | None] = mapped_column(Text)

    change_request: Mapped[ChangeRequest | None] = relationship(back_populates="chaos_experiments")
    recovery_evidence: Mapped[list[RecoveryEvidence]] = relationship(back_populates="experiment")


class RecoveryObjective(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recovery_objectives"

    tenant_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default=ORPHANED_TENANT_ID, index=True
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    service_name: Mapped[str] = mapped_column(String(255), nullable=False)
    max_mttd_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    max_mttr_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    min_availability_percent: Mapped[float] = mapped_column(Float, nullable=False, default=99.9)

    evidence: Mapped[list[RecoveryEvidence]] = relationship(back_populates="objective")


class RecoveryEvidence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recovery_evidence"

    experiment_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey("chaos_experiments.id", ondelete="CASCADE"), nullable=False
    )
    objective_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("recovery_objectives.id", ondelete="SET NULL"), nullable=True
    )
    mttd_seconds: Mapped[float | None] = mapped_column(Float)
    mttr_seconds: Mapped[float | None] = mapped_column(Float)
    availability_percent: Mapped[float | None] = mapped_column(Float)
    success_rate: Mapped[float | None] = mapped_column(Float)
    objective_met: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    raw_metrics: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    experiment: Mapped[ChaosExperiment] = relationship(back_populates="recovery_evidence")
    objective: Mapped[RecoveryObjective | None] = relationship(back_populates="evidence")


class ResilienceDebt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resilience_debt"

    tenant_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default=ORPHANED_TENANT_ID, index=True
    )
    change_request_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("change_requests.id", ondelete="SET NULL"), nullable=True
    )
    reported_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[Severity] = mapped_column(Enum(Severity), nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    affected_resources: Mapped[list] = mapped_column(JSON_TYPE, nullable=False, default=list)
    suggested_remediation: Mapped[str] = mapped_column(Text, nullable=False)
    owner: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[DebtStatus] = mapped_column(Enum(DebtStatus), nullable=False, default=DebtStatus.OPEN)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    change_request: Mapped[ChangeRequest | None] = relationship(back_populates="resilience_debt")


# ─────────────────────────────────────────────
# 5. Security & Cost Intelligence Models
# ─────────────────────────────────────────────

class CostObservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "cost_observations"

    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("infrastructure_resources.id", ondelete="SET NULL"), nullable=True
    )
    period: Mapped[str] = mapped_column(String(20), nullable=False)
    estimated_monthly: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=0)
    actual_monthly: Mapped[float | None] = mapped_column(Numeric(12, 4))
    breakdown: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    source: Mapped[str] = mapped_column(String(100), nullable=False, default="estimate")
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    resource: Mapped[InfrastructureResource | None] = relationship(back_populates="cost_observations")


class SecurityFinding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "security_findings"

    tenant_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default=ORPHANED_TENANT_ID, index=True
    )
    change_request_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("change_requests.id", ondelete="SET NULL"), nullable=True
    )
    check_id: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[Severity] = mapped_column(Enum(Severity), nullable=False)
    affected_resources: Mapped[list] = mapped_column(JSON_TYPE, nullable=False, default=list)
    evidence: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    remediation: Mapped[str] = mapped_column(Text, nullable=False)
    is_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    found_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    change_request: Mapped[ChangeRequest | None] = relationship(back_populates="security_findings")


# ─────────────────────────────────────────────
# 6. Governance & Cryptography Models
# ─────────────────────────────────────────────

class ConsequencePassport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "consequence_passports"

    change_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey("change_requests.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    generated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0")
    passport_number: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    content: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    signature: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[PassportStatus] = mapped_column(
        Enum(PassportStatus), nullable=False, default=PassportStatus.DRAFT
    )
    storage_path: Mapped[str | None] = mapped_column(String(512))
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    change_request: Mapped[ChangeRequest] = relationship(back_populates="passport")
    approval_records: Mapped[list[ApprovalRecord]] = relationship(back_populates="passport")


class ApprovalRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "approval_records"

    passport_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey("consequence_passports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    decision: Mapped[ApprovalDecision] = mapped_column(Enum(ApprovalDecision), nullable=False)
    comments: Mapped[str | None] = mapped_column(Text)
    conditions: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    passport: Mapped[ConsequencePassport] = relationship(back_populates="approval_records")
    reviewer: Mapped[User | None] = relationship(back_populates="approval_records")

    __table_args__ = (
        UniqueConstraint("passport_id", "reviewer_id", name="uq_passport_reviewer"),
    )


class AuditEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "audit_events"

    tenant_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default=ORPHANED_TENANT_ID, index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(255))
    before_state: Mapped[dict | None] = mapped_column(JSON_TYPE)
    after_state: Mapped[dict | None] = mapped_column(JSON_TYPE)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(500))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC), index=True
    )

    user: Mapped[User | None] = relationship(back_populates="audit_events")

    __table_args__ = (
        Index("idx_audit_action", "action"),
        Index("idx_audit_resource_type", "resource_type"),
        Index("idx_audit_user_id", "user_id"),
    )


class AWSConnection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Read-only AWS account connection via IAM STS AssumeRole (or explicit server ambient IAM).
    Never stores AWS secret access keys.
    """
    __tablename__ = "aws_connections"

    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, default="default", index=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    account_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    role_arn: Mapped[str | None] = mapped_column(String(512), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_id_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    region: Mapped[str] = mapped_column(String(50), nullable=False, default="us-east-1")
    connection_mode: Mapped[str] = mapped_column(String(50), nullable=False, default="sts_assume_role")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="not_connected")
    last_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    service_permissions: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)

    __table_args__ = (
        Index("idx_aws_conn_tenant", "tenant_id"),
    )


class TenantPlatformSetting(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-tenant Admin-managed platform configuration (non-secret operational settings)."""
    __tablename__ = "tenant_platform_settings"

    tenant_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    default_region: Mapped[str] = mapped_column(String(50), nullable=False, default="us-east-1")
    require_change_description: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allow_engineer_simulations: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
