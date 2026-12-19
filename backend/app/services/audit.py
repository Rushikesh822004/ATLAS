"""
ATLAS — Audit Trail Helper (Module 10)
Persists auditable records into `audit_events` across all security, debt,
change analysis, passport, chaos, and governance workflows.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditEvent, User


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
) -> AuditEvent:
    """Create an AuditEvent row attached to the active session."""
    event = AuditEvent(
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

