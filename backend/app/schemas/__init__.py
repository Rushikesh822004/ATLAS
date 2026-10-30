"""
ATLAS Backend — Pydantic Schemas
Request/Response validation models.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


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


# ─────────────────────────────────────────────
# Auth Schemas
# ─────────────────────────────────────────────

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class RefreshRequest(BaseModel):
    refresh_token: str


# ─────────────────────────────────────────────
# User Schemas
# ─────────────────────────────────────────────

class UserBase(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=100)
    role: str = "viewer"


class UserResponse(UserBase):
    id: UUID
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────
# Infrastructure Schemas
# ─────────────────────────────────────────────

class SnapshotResponse(BaseModel):
    id: UUID
    name: str
    version: str
    description: Optional[str]
    checksum: str
    captured_at: datetime
    resource_count: Optional[int] = 0

    model_config = {"from_attributes": True}


class ResourceResponse(BaseModel):
    id: UUID
    resource_type: str
    resource_id: str
    resource_name: str
    provider: str
    region: Optional[str]
    health_status: str
    tags: dict = {}

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────
# Change Request Schemas
# ─────────────────────────────────────────────

class ChangeRequestCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: Optional[str] = None
    terraform_plan: dict = Field(description="Raw Terraform plan JSON")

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
    description: Optional[str]
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ChangeRequestDetail(ChangeRequestResponse):
    parsed_changes: dict
    assessment: Optional["AssessmentResponse"] = None


# ─────────────────────────────────────────────
# Assessment Schemas
# ─────────────────────────────────────────────

class RiskFindingResponse(BaseModel):
    id: UUID
    category: str
    severity: str
    title: str
    description: str
    evidence: dict
    affected_resources: list
    confidence: float
    recommended_action: str

    model_config = {"from_attributes": True}


class AssessmentResponse(BaseModel):
    id: UUID
    risk_score: float
    risk_level: str
    summary: dict
    blast_radius: dict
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
    latency_ms: Optional[float] = None
    details: Optional[str] = None


class HealthResponse(BaseModel):
    status: str  # "healthy" | "degraded" | "unhealthy"
    version: str
    environment: str
    timestamp: datetime
    services: dict[str, ServiceHealth] = {}


class PassportResponse(BaseModel):
    id: UUID
    passport_number: str
    version: str
    status: str
    content_hash: str
    issued_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}

