"""ATLAS — Graph Routes"""
from fastapi import APIRouter, Depends
from app.api.routes.auth import get_current_user
from app.models import User

router = APIRouter(prefix="/graph")

@router.get("/topology", summary="Infrastructure Topology")
async def get_topology(current_user: User = Depends(get_current_user)):
    """Returns infrastructure dependency graph for visualization."""
    return {"nodes": [], "edges": [], "message": "Graph engine initializing — upload a Terraform plan to populate."}

