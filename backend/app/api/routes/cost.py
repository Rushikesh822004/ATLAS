"""ATLAS — Cost Intelligence Routes"""
from fastapi import APIRouter, Depends
from app.api.routes.auth import get_current_user
from app.models import User

router = APIRouter(prefix="/cost")

@router.get("/summary", summary="Cost Summary")
async def cost_summary(current_user: User = Depends(get_current_user)):
    return {
        "total_estimated_monthly": 0.0,
        "currency": "USD",
        "source": "estimates",
        "note": "Cost data will appear after infrastructure snapshots are imported.",
        "breakdown": []
    }

