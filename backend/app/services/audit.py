"""
ATLAS — Audit Trail Helper (Module 10)
Persists auditable records into `audit_events` across all security, debt,
change analysis, passport, chaos, and governance workflows.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ORPHANED_TENANT_ID, AuditEvent, User


async def record_audit_event(
    db: AsyncSession,
    user: User | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    tenant_id: str | None = None,
) -> AuditEvent:
    """Create an AuditEvent row attached to the active session with explicit tenant assignment."""
    resolved_tenant = tenant_id or getattr(user, "tenant_id", None) or ORPHANED_TENANT_ID
    event = AuditEvent(
        tenant_id=resolved_tenant,
        user_id=getattr(user, "id", None),
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        before_state=before_state,
        after_state=after_state,
        ip_address=ip_address,
        user_agent=user_agent,
        occurred_at=datetime.now(UTC),
    )
    db.add(event)
    return event

