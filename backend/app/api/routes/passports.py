"""ATLAS — Consequence Passport Routes"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models import ConsequencePassport, User
from app.schemas import PassportResponse

router = APIRouter(prefix="/passports")

@router.get("/", response_model=list[PassportResponse], summary="List Passports")
async def list_passports(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(ConsequencePassport).order_by(ConsequencePassport.created_at.desc()).limit(20))
    return result.scalars().all()

@router.get("/{passport_id}", response_model=PassportResponse, summary="Get Passport")
async def get_passport(
    passport_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.get(ConsequencePassport, passport_id)
    if not result:
        raise HTTPException(status_code=404, detail="Passport not found")
    return result

