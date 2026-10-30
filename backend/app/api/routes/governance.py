"""ATLAS — Governance Routes"""
from fastapi import APIRouter, Depends
from app.api.routes.auth import get_current_user
from app.models import User

router = APIRouter(prefix="/governance")

@router.get("/approvals", summary="Approval Queue")
async def list_approvals(current_user: User = Depends(get_current_user)):
    return {"approvals": [], "total": 0}

