"""
ATLAS — Health Check Routes
Provides liveness and readiness probes for orchestration systems.
"""
from __future__ import annotations

import time
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.schemas import HealthResponse, ServiceHealth

router = APIRouter()
settings = get_settings()
logger = get_logger(__name__)


@router.get("/health", response_model=HealthResponse, summary="Health Check")
async def health_check(db: AsyncSession = Depends(get_db)):
    """
    Comprehensive health check.
    Returns status of all dependent services.
    """
    services: dict[str, ServiceHealth] = {}
    overall_healthy = True

    # ── Database health ───────────────────────────────────────────────────────
    try:
        t0 = time.perf_counter()
        await db.execute(text("SELECT 1"))
        latency = (time.perf_counter() - t0) * 1000
        services["database"] = ServiceHealth(status="healthy", latency_ms=round(latency, 2))
    except Exception as exc:
        logger.error("health_database_check_failed", error=type(exc).__name__)
        services["database"] = ServiceHealth(status="unhealthy", details="Database connectivity check failed")
        overall_healthy = False

    return HealthResponse(
        status="healthy" if overall_healthy else "degraded",
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        timestamp=datetime.now(UTC),
        services=services,
    )


@router.get("/health/live", summary="Liveness Probe")
async def liveness():
    """Simple liveness probe — returns 200 if the process is running."""
    return {"status": "alive", "timestamp": datetime.now(UTC).isoformat()}


@router.get("/health/ready", summary="Readiness Probe")
async def readiness(db: AsyncSession = Depends(get_db)):
    """Readiness probe — returns 200 when the app can serve traffic."""
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ready", "timestamp": datetime.now(UTC).isoformat()}
    except Exception:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="Service not ready — database unavailable")

