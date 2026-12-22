"""
ATLAS — User & Role Management Routes (Admin-Only RBAC)
All user listing, creation, and role/status transitions enforce Admin role and tenant isolation.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import require_role
from app.core.database import get_db
from app.core.security import hash_password
from app.models import User, UserRole
from app.schemas import UserCreate, UserResponse, UserUpdate
from app.services.audit import record_audit_event

router = APIRouter(prefix="/users")


@router.get("/", response_model=list[UserResponse], summary="List Tenant Users (Admin Only)")
async def list_users(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    """List all users in the caller's tenant. Restricted to Admin role."""
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(
        select(User)
        .where(User.tenant_id == tenant_id)
        .order_by(User.created_at.desc())
    )
    return result.scalars().all()


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED, summary="Create User (Admin Only)")
async def create_user(
    user_in: UserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    """Create a new user in the Admin's tenant. Requires Admin role."""
    try:
        role_enum = UserRole(user_in.role.strip().lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid role '{user_in.role}'. Allowed roles: admin, engineer, reviewer, viewer.",
        )

    existing = await db.execute(select(User).where(User.email == user_in.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    tenant_id = getattr(current_user, "tenant_id", "default")
    user = User(
        tenant_id=tenant_id,
        email=user_in.email,
        full_name=user_in.full_name,
        hashed_password=hash_password(user_in.password),
        role=role_enum,
    )
    db.add(user)
    await db.flush()
    await record_audit_event(
        db=db,
        user=current_user,
        action="user_created",
        resource_type="user",
        resource_id=str(user.id),
        after_state={"email": user.email, "role": user.role.value, "tenant_id": tenant_id},
    )
    await db.commit()
    await db.refresh(user)
    return user


@router.get("/{user_id}", response_model=UserResponse, summary="Get Tenant User (Admin Only)")
async def get_user(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(select(User).where(User.id == user_id, User.tenant_id == tenant_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.patch("/{user_id}", response_model=UserResponse, summary="Update User Role or Status (Admin Only)")
async def update_user(
    user_id: UUID,
    user_in: UserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    """Update a tenant user's role, display name, or active state. Prevents Admin self-demotion."""
    tenant_id = getattr(current_user, "tenant_id", "default")
    result = await db.execute(select(User).where(User.id == user_id, User.tenant_id == tenant_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    before_state = {"full_name": user.full_name, "role": user.role.value, "is_active": user.is_active}

    if user_in.role is not None:
        try:
            new_role = UserRole(user_in.role.strip().lower())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid role '{user_in.role}'. Allowed roles: admin, engineer, reviewer, viewer.",
            )
        if user.id == current_user.id and new_role != UserRole.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Admins cannot demote their own active Admin role.",
            )
        user.role = new_role

    if user_in.is_active is not None:
        if user.id == current_user.id and not user_in.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Admins cannot deactivate their own account.",
            )
        user.is_active = user_in.is_active

    if user_in.full_name is not None:
        user.full_name = user_in.full_name.strip()

    await record_audit_event(
        db=db,
        user=current_user,
        action="user_updated",
        resource_type="user",
        resource_id=str(user.id),
        before_state=before_state,
        after_state={"full_name": user.full_name, "role": user.role.value, "is_active": user.is_active},
    )
    await db.commit()
    await db.refresh(user)
    return user
