"""
ATLAS Backend — FastAPI Application Entry Point
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import engine
from app.core.logging import get_logger, setup_logging
from app.models import Base

settings = get_settings()
setup_logging(log_level=settings.LOG_LEVEL, environment=settings.ENVIRONMENT)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    logger.info("atlas_starting", version=settings.APP_VERSION, environment=settings.ENVIRONMENT)

    # Create all tables (safe to call multiple times — only creates missing)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("database_tables_initialized")

    yield

    logger.info("atlas_shutting_down")
    await engine.dispose()
    logger.info("atlas_stopped")


# ─────────────────────────────────────────────
# Application Factory
# ─────────────────────────────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    description=settings.APP_DESCRIPTION,
    version=settings.APP_VERSION,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

# ── CORS Middleware ───────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request Timing Middleware ─────────────────────────────────────────────────
@app.middleware("http")
async def add_request_timing(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
    return response


# ── Global Exception Handler ──────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(
        "unhandled_exception",
        path=request.url.path,
        method=request.method,
        error=str(exc),
        exc_info=True,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal error occurred. Please try again later."},
    )


# ── Routers ───────────────────────────────────────────────────────────────────
from app.api.routes import (
    auth,
    users,
    health,
    infrastructure,
    changes,
    graph,
    assessments,
    dashboard,
    chaos,
    passports,
    governance,
    resilience,
    security,
    cost,
    simulations,
)

API_PREFIX = "/api/v1"

app.include_router(health.router, prefix=API_PREFIX, tags=["Health"])
app.include_router(auth.router, prefix=API_PREFIX, tags=["Authentication"])
app.include_router(users.router, prefix=API_PREFIX, tags=["Users"])
app.include_router(dashboard.router, prefix=API_PREFIX, tags=["Dashboard"])
app.include_router(infrastructure.router, prefix=API_PREFIX, tags=["Infrastructure"])
app.include_router(changes.router, prefix=API_PREFIX, tags=["Changes"])
app.include_router(graph.router, prefix=API_PREFIX, tags=["Graph"])
app.include_router(assessments.router, prefix=API_PREFIX, tags=["Assessments"])
app.include_router(simulations.router, prefix=API_PREFIX, tags=["Simulations"])
app.include_router(chaos.router, prefix=API_PREFIX, tags=["Chaos"])
app.include_router(passports.router, prefix=API_PREFIX, tags=["Passports"])
app.include_router(governance.router, prefix=API_PREFIX, tags=["Governance"])
app.include_router(resilience.router, prefix=API_PREFIX, tags=["Resilience"])
app.include_router(security.router, prefix=API_PREFIX, tags=["Security"])
app.include_router(cost.router, prefix=API_PREFIX, tags=["Cost"])


@app.get("/", include_in_schema=False)
async def root():
    return {
        "name": settings.APP_NAME,
        "tagline": "Know the consequences before you change the cloud.",
        "version": settings.APP_VERSION,
        "docs": "/api/docs",
    }

