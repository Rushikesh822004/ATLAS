"""
ATLAS — Platform Settings Routes (RBAC: Read for Authenticated, Write for Admin Only)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user, require_role, resolve_user_tenant_id
from app.core.database import get_db
from app.core.policy import get_active_policy
from app.models import TenantPlatformSetting, User
from app.schemas import PlatformSettingsResponse, PlatformSettingsUpdate
from app.services.audit import record_audit_event

router = APIRouter(prefix="/settings")

ALLOWED_REGIONS = {
    "us-east-1",
    "us-east-2",
    "us-west-2",
    "eu-west-1",
    "eu-central-1",
    "ap-south-1",
    "ap-southeast-1",
}


@router.get("/platform", response_model=PlatformSettingsResponse, summary="Get Platform Settings")
async def get_platform_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return current tenant platform settings and authoritative governance policy."""
    tenant_id = resolve_user_tenant_id(current_user)
    res = await db.execute(
        select(TenantPlatformSetting).where(TenantPlatformSetting.tenant_id == tenant_id)
    )
    row = res.scalar_one_or_none()
    return PlatformSettingsResponse(
        tenant_id=tenant_id,
        default_region=row.default_region if row else "us-east-1",
        require_change_description=row.require_change_description if row else False,
        allow_engineer_simulations=row.allow_engineer_simulations if row else True,
        updated_at=row.updated_at if row else None,
        policy=get_active_policy().to_dict(),
    )


@router.put("/platform", response_model=PlatformSettingsResponse, summary="Update Platform Settings (Admin Only)")
async def update_platform_settings(
    payload: PlatformSettingsUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    """Persist tenant platform operational settings. Strictly restricted to Admin role."""
    region = payload.default_region.strip().lower()
    if region not in ALLOWED_REGIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported AWS reference region '{payload.default_region}'.",
        )

    tenant_id = resolve_user_tenant_id(current_user)
    res = await db.execute(
        select(TenantPlatformSetting).where(TenantPlatformSetting.tenant_id == tenant_id)
    )
    row = res.scalar_one_or_none()
    before_state = (
        {
            "default_region": row.default_region,
            "require_change_description": row.require_change_description,
            "allow_engineer_simulations": row.allow_engineer_simulations,
        }
        if row
        else None
    )

    if not row:
        row = TenantPlatformSetting(
            tenant_id=tenant_id,
            default_region=region,
            require_change_description=payload.require_change_description,
            allow_engineer_simulations=payload.allow_engineer_simulations,
            updated_by_id=current_user.id,
        )
        db.add(row)
    else:
        row.default_region = region
        row.require_change_description = payload.require_change_description
        row.allow_engineer_simulations = payload.allow_engineer_simulations
        row.updated_by_id = current_user.id

    await db.flush()
    await record_audit_event(
        db=db,
        user=current_user,
        action="platform_settings_updated",
        resource_type="platform_settings",
        resource_id=tenant_id,
        before_state=before_state,
        after_state={
            "default_region": row.default_region,
            "require_change_description": row.require_change_description,
            "allow_engineer_simulations": row.allow_engineer_simulations,
        },
    )
    await db.commit()
    await db.refresh(row)

    return PlatformSettingsResponse(
        tenant_id=tenant_id,
        default_region=row.default_region,
        require_change_description=row.require_change_description,
        allow_engineer_simulations=row.allow_engineer_simulations,
        updated_at=row.updated_at,
        policy=get_active_policy().to_dict(),
    )
