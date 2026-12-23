"""
ATLAS Backend — Pydantic Schemas
Request/Response validation models for all 19 entities and 12 ATLAS modules.
"""
from __future__ import annotations

import enum
import re
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email_address(v: str) -> str:
    v = v.strip().lower()
    if not EMAIL_REGEX.match(v):
        raise ValueError("Invalid email address format")
    return v


def validate_password_complexity(v: str) -> str:
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if not any(c.isupper() for c in v):
        raise ValueError("Password must include at least one uppercase letter")
    if not any(c.islower() for c in v):
        raise ValueError("Password must include at least one lowercase letter")
    if not any(c.isdigit() for c in v):
        raise ValueError("Password must include at least one digit")
    return v


# ─────────────────────────────────────────────
# Common Schemas
# ─────────────────────────────────────────────

class PaginationParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PaginatedResponse(BaseModel):
    items: list[Any]
    total: int
    page: int
    page_size: int
    pages: int


class MessageResponse(BaseModel):
    message: str
    detail: str | None = None


# ─────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────

class DebtStatus(enum.StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    ACCEPTED = "accepted"


# ─────────────────────────────────────────────
# Auth Schemas
# ─────────────────────────────────────────────

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=255)
    password: str = Field(min_length=8)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return validate_email_address(v)


class RefreshRequest(BaseModel):
    refresh_token: str


class RevocationRequest(BaseModel):
    refresh_token: str | None = None
    all_sessions: bool | None = False


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=100)

    @field_validator("new_password")
    @classmethod
    def check_new_password_complexity(cls, v: str) -> str:
        return validate_password_complexity(v)


# ─────────────────────────────────────────────
# User Schemas
# ─────────────────────────────────────────────

class UserBase(BaseModel):
    email: str = Field(..., max_length=255)
    full_name: str = Field(min_length=2, max_length=255)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return validate_email_address(v)


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=100)
    role: str = "viewer"

    @field_validator("password")
    @classmethod
    def check_password_complexity(cls, v: str) -> str:
        return validate_password_complexity(v)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    role: str | None = None
    is_active: bool | None = None


class UserResponse(UserBase):
    id: UUID
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None = None

    model_config = {"from_attributes": True}


class PlatformSettingsUpdate(BaseModel):
    default_region: str = Field(default="us-east-1", max_length=50)
    require_change_description: bool = False
    allow_engineer_simulations: bool = True


class PlatformSettingsResponse(BaseModel):
    tenant_id: str
    default_region: str
    require_change_description: bool
    allow_engineer_simulations: bool
    updated_at: datetime | None = None
    policy: dict[str, Any] = {}


# ─────────────────────────────────────────────
# Infrastructure Schemas
# ─────────────────────────────────────────────

class SnapshotResponse(BaseModel):
    id: UUID
    name: str
    version: str
    description: str | None = None
    checksum: str
    captured_at: datetime
    resource_count: int | None = 0
    source_type: str = "seeded_demo"
    discovery_status: str | None = None
    account_id: str | None = None
    region: str | None = None

    model_config = {"from_attributes": True}


class ResourceResponse(BaseModel):
    id: UUID
    resource_type: str
    resource_id: str
    resource_name: str
    provider: str
    region: str | None = None
    health_status: str
    tags: dict = {}

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────
# Change Request Schemas
# ─────────────────────────────────────────────

class ChangeRequestCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str | None = None
    terraform_plan: dict = Field(description="Raw Terraform plan JSON")
    force_reanalysis: bool | None = False

    @field_validator("terraform_plan")
    @classmethod
    def validate_terraform_plan(cls, v: dict) -> dict:
        """Basic structural validation of Terraform plan."""
        if "format_version" not in v and "terraform_version" not in v:
            raise ValueError(
                "Does not appear to be a valid Terraform plan JSON. "
                "Expected 'format_version' or 'terraform_version' fields."
            )
        return v


class ChangeRequestResponse(BaseModel):
    id: UUID
    title: str
    description: str | None = None
    status: str
    is_active_revision: bool | None = True
    revision_number: int | None = 1
    raw_content_hmac: str | None = None
    redacted_checksum: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ChangeRequestDetail(ChangeRequestResponse):
    parsed_changes: dict = {}
    assessment: AssessmentResponse | None = None
    passport: PassportResponse | None = None


# ─────────────────────────────────────────────
# Assessment Schemas
# ─────────────────────────────────────────────

class RiskFindingResponse(BaseModel):
    id: UUID
    category: str
    severity: str
    title: str
    description: str
    evidence: dict = {}
    affected_resources: list = []
    confidence: float
    recommended_action: str

    model_config = {"from_attributes": True}


class AssessmentResponse(BaseModel):
    id: UUID
    risk_score: float
    risk_level: str
    summary: dict = {}
    dependency_graph: dict | None = None
    blast_radius: dict = {}
    risk_findings: list[RiskFindingResponse] = []
    assessed_at: datetime

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────
# Dashboard Summary Schema
# ─────────────────────────────────────────────

class DashboardStats(BaseModel):
    total_resources: int
    healthy_resources: int
    critical_resources: int
    total_changes: int
    pending_changes: int
    active_experiments: int
    open_resilience_debt: int
    security_findings: int
    recent_changes: list[ChangeRequestResponse] = []
    risk_distribution: dict[str, int] = {}


# ─────────────────────────────────────────────
# Health Schemas
# ─────────────────────────────────────────────

class ServiceHealth(BaseModel):
    status: str
    latency_ms: float | None = None
    details: str | None = None


class HealthResponse(BaseModel):
    status: str  # "healthy" | "degraded" | "unhealthy"
    version: str
    environment: str
    timestamp: datetime
    services: dict[str, ServiceHealth] = {}


# ─────────────────────────────────────────────
# Passport & Governance Schemas
# ─────────────────────────────────────────────

class PassportResponse(BaseModel):
    id: UUID
    change_request_id: UUID | None = None
    passport_number: str
    version: str
    status: str
    content_hash: str
    signature: str | None = None
    issued_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class MinimalVerificationResponse(BaseModel):
    passport_number: str
    status: str
    is_valid: bool
    content_hash: str
    issued_at: datetime | None = None


class ApprovalSubmission(BaseModel):
    passport_id: UUID
    decision: str  # "approved" | "rejected" | "conditional"
    comments: str | None = None
    conditions: dict = {}


class ApprovalResponse(BaseModel):
    id: UUID
    passport_id: UUID
    reviewer_id: UUID | None = None
    decision: str
    comments: str | None = None
    decided_at: datetime

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────
# Resilience Debt Schemas
# ─────────────────────────────────────────────

class DebtStatusUpdate(BaseModel):
    status: DebtStatus
    resolution_notes: str | None = None


class ResilienceDebtResponse(BaseModel):
    id: UUID
    change_request_id: UUID | None = None
    title: str
    description: str
    severity: str
    evidence: dict = {}
    affected_resources: list = []
    suggested_remediation: str
    owner: str | None = None
    status: str
    resolved_at: datetime | None = None
    accepted_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────
# Security Finding Schemas
# ─────────────────────────────────────────────

class SecurityFindingResponse(BaseModel):
    id: UUID
    change_request_id: UUID | None = None
    check_id: str
    title: str
    description: str
    severity: str
    affected_resources: list = []
    evidence: dict = {}
    remediation: str
    is_resolved: bool
    found_at: datetime

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────
# Simulation Schemas
# ─────────────────────────────────────────────

class SimulationScenarioResponse(BaseModel):
    id: UUID
    name: str
    description: str | None = None
    status: str
    comparison_result: dict = {}
    created_at: datetime

    model_config = {"from_attributes": True}


ChangeRequestDetail.model_rebuild()
