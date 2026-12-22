"""
ATLAS — Authentication Routes
JWT-based login, refresh token rotation with replay detection, logout, and password change.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import RevokedToken, RevokedTokenFamily, User
from app.schemas import (
    LoginRequest,
    MessageResponse,
    PasswordChangeRequest,
    RefreshRequest,
    RevocationRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth")
settings = get_settings()
logger = get_logger(__name__)
security = HTTPBearer()


async def _is_revoked_by_password_change(db: AsyncSession, user_id: UUID, payload: dict) -> bool:
    """Reject tokens issued at or before the user's latest password-change revocation timestamp."""
    pwd_res = await db.execute(
        select(RevokedTokenFamily)
        .where(
            RevokedTokenFamily.user_id == user_id,
            RevokedTokenFamily.family_id.like("pwd-change-%"),
        )
        .order_by(RevokedTokenFamily.revoked_at.desc())
        .limit(1)
    )
    pwd_rev = pwd_res.scalar_one_or_none()
    if not pwd_rev or not pwd_rev.revoked_at:
        return False

    revoked_dt = pwd_rev.revoked_at if pwd_rev.revoked_at.tzinfo else pwd_rev.revoked_at.replace(tzinfo=UTC)
    revoked_us = int(revoked_dt.timestamp() * 1_000_000)

    if payload.get("iat_us") is not None:
        token_us = int(payload["iat_us"])
    else:
        token_us = int(float(payload.get("iat", 0)) * 1_000_000)

    return token_us <= revoked_us


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    db: AsyncSession = Depends(get_db),
) -> User:
    """FastAPI dependency: extract, validate and ensure token is not revoked."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(credentials.credentials)
        user_id_str: str = payload.get("sub")
        token_type: str = payload.get("type")
        jti: str | None = payload.get("jti")
        family_id: str | None = payload.get("family_id")
        if not user_id_str or token_type != "access":
            raise credentials_exception
        user_id = UUID(user_id_str)
    except (JWTError, ValueError):
        raise credentials_exception

    # Check if access token JTI is individually revoked
    if jti:
        rev_res = await db.execute(select(RevokedToken).where(RevokedToken.token_jti == jti))
        if rev_res.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )

    # Check if token family is revoked
    if family_id:
        fam_res = await db.execute(
            select(RevokedTokenFamily).where(RevokedTokenFamily.family_id == family_id)
        )
        if fam_res.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )

    # Check if user changed password after this token was issued
    if await _is_revoked_by_password_change(db, user_id, payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session revoked due to password change. Re-authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    result = await db.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))
    user = result.scalar_one_or_none()
    if not user:
        raise credentials_exception
    return user


def require_role(*roles: str):
    """Dependency factory: require specific roles."""
    async def _check(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.value not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required roles: {', '.join(roles)}",
            )
        return current_user
    return _check


@router.post("/login", response_model=TokenResponse, summary="Login")
async def login(credentials: LoginRequest, db: AsyncSession = Depends(get_db)):
    """
    Authenticate with email and password.
    Returns JWT access and refresh tokens bound to a new token family.
    """
    result = await db.execute(
        select(User).where(User.email == credentials.email, User.is_active.is_(True))
    )
    user = result.scalar_one_or_none()

    if not user or not verify_password(credentials.password, user.hashed_password):
        logger.warning("login_failed", email=credentials.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    user.last_login_at = datetime.now(UTC)
    await db.commit()

    family_id = uuid.uuid4().hex
    access_token = create_access_token(
        subject=user.id,
        extra_claims={"role": user.role.value, "email": user.email, "family_id": family_id},
    )
    refresh_token = create_refresh_token(subject=user.id, family_id=family_id, generation=0)

    logger.info("login_success", user_id=str(user.id), email=user.email, family_id=family_id)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/refresh", response_model=TokenResponse, summary="Refresh Token with Rotation")
async def refresh_token(request: RefreshRequest, db: AsyncSession = Depends(get_db)):
    """
    Exchange an unused refresh token for a new access and refresh token pair.
    Detects replay attacks and atomically revokes entire family upon reuse.
    """
    try:
        payload = decode_token(request.refresh_token)
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
        user_id_str = payload.get("sub")
        jti = payload.get("jti")
        family_id = payload.get("family_id")
        gen = payload.get("gen", 0)
        exp = payload.get("exp")
        if not user_id_str or not jti or not family_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed refresh token")
        user_id = UUID(user_id_str)
    except (JWTError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    # 1. Check if token family is already revoked
    fam_check = await db.execute(
        select(RevokedTokenFamily).where(RevokedTokenFamily.family_id == family_id)
    )
    if fam_check.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token family has been revoked. Re-authentication required.",
        )

    # 1b. Check if user changed password after this refresh token was issued
    if await _is_revoked_by_password_change(db, user_id, payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session revoked due to password change. Re-authentication required.",
        )

    # 2. Check if this specific JTI was already consumed
    consumed_check = await db.execute(
        select(RevokedToken).where(RevokedToken.token_jti == jti)
    )
    if consumed_check.scalar_one_or_none():
        # REPLAY ATTACK DETECTED: Immediately revoke entire family
        revoked_family = RevokedTokenFamily(
            family_id=family_id,
            user_id=user_id,
            reason="Replay attack detected: reuse of consumed refresh token",
        )
        db.add(revoked_family)
        await db.commit()
        logger.warning("token_replay_detected", family_id=family_id, user_id=str(user_id), jti=jti)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token reuse detected. All sessions in this family have been terminated.",
        )

    # 3. Consume this JTI atomically
    exp_dt = datetime.fromtimestamp(exp, tz=UTC) if exp else datetime.now(UTC)
    revoked_token_record = RevokedToken(
        token_jti=jti,
        family_id=family_id,
        user_id=user_id,
        expires_at=exp_dt,
    )
    db.add(revoked_token_record)

    try:
        await db.flush()
    except IntegrityError:
        # Concurrent collision on JTI — revoke family
        await db.rollback()
        revoked_family = RevokedTokenFamily(
            family_id=family_id,
            user_id=user_id,
            reason="Concurrent token replay race condition detected",
        )
        db.add(revoked_family)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Concurrent token rotation collision. Family revoked for security.",
        )

    # 4. Verify user exists and is active
    user_res = await db.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))
    user = user_res.scalar_one_or_none()
    if not user:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    # 5. Issue new tokens in same family with generation + 1
    new_access = create_access_token(
        subject=user.id,
        extra_claims={"role": user.role.value, "email": user.email, "family_id": family_id},
    )
    new_refresh = create_refresh_token(
        subject=user.id,
        family_id=family_id,
        generation=gen + 1,
    )

    await db.commit()

    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout", response_model=MessageResponse, summary="Logout & Revoke Family")
async def logout(
    request: RevocationRequest,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    db: AsyncSession = Depends(get_db),
):
    """
    Revoke the submitted refresh token family and caller's access token JTI.
    """
    try:
        access_payload = decode_token(credentials.credentials)
        access_jti = access_payload.get("jti")
        user_id_str = access_payload.get("sub")
        user_id = UUID(user_id_str) if user_id_str else None
        access_exp = access_payload.get("exp")
        exp_dt = datetime.fromtimestamp(access_exp, tz=UTC) if access_exp else datetime.now(UTC)
    except Exception:
        access_jti = None
        user_id = None
        exp_dt = datetime.now(UTC)

    # Revoke access token JTI if present
    if access_jti and user_id:
        db.add(RevokedToken(
            token_jti=access_jti,
            user_id=user_id,
            expires_at=exp_dt,
        ))

    # Revoke refresh token family if provided
    if request.refresh_token:
        try:
            refresh_payload = decode_token(request.refresh_token)
            family_id = refresh_payload.get("family_id")
            sub_id = UUID(refresh_payload.get("sub"))
            if family_id:
                fam_check = await db.execute(
                    select(RevokedTokenFamily).where(RevokedTokenFamily.family_id == family_id)
                )
                if not fam_check.scalar_one_or_none():
                    db.add(RevokedTokenFamily(
                        family_id=family_id,
                        user_id=sub_id,
                        reason="User logout",
                    ))
        except Exception:
            pass

    await db.commit()
    return MessageResponse(message="Successfully logged out and revoked session.")


@router.post("/change-password", response_model=MessageResponse, summary="Change Password & Invalidate All Sessions")
async def change_password(
    req: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Update password and revoke all active token families belonging to user.
    """
    if not verify_password(req.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    current_user.hashed_password = hash_password(req.new_password)

    # Invalidate all sessions issued prior to this password change
    db.add(RevokedTokenFamily(
        family_id=f"pwd-change-{uuid.uuid4().hex}",
        user_id=current_user.id,
        revoked_at=datetime.now(UTC),
        reason="Password changed by user",
    ))

    await db.commit()
    return MessageResponse(message="Password successfully changed. All existing sessions revoked.")


@router.get("/me", response_model=UserResponse, summary="Current User")
async def get_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return current_user
