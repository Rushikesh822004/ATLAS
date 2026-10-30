"""ATLAS — Simulation Routes"""
from fastapi import APIRouter, Depends
from app.api.routes.auth import get_current_user
from app.models import User

router = APIRouter(prefix="/simulations")

@router.get("/scenarios", summary="Simulation Scenarios")
async def list_scenarios(current_user: User = Depends(get_current_user)):
    return {"scenarios": [], "total": 0}

