"""
ATLAS Backend — Canonical FastAPI Application Entry Point
Unified backend API on Port 8080 serving REST APIs (/api/v1/*),
static assets, and the enterprise Standalone Console (/console and /).
"""
from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import (
    assessments,
    auth,
    aws,
    changes,
    chaos,
    ci,
    cost,
    dashboard,
    governance,
    graph,
    health,
    infrastructure,
    memory,
    passports,
    resilience,
    security,
    simulations,
    users,
)
from app.api.routes import settings as settings_route
from app.core.config import Settings, get_settings
from app.core.database import engine, init_sqlite_wal
from app.core.logging import get_logger, setup_logging
from app.models import Base

settings = get_settings()
setup_logging(log_level=settings.LOG_LEVEL, environment=settings.ENVIRONMENT)
logger = get_logger(__name__)

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle management."""
    if os.environ.get("ATLAS_TESTING") == "1":
        yield
        return

    logger.info("atlas_starting", version=settings.APP_VERSION, port=settings.PORT, environment=settings.ENVIRONMENT)

    # 1. Initialize SQLite WAL mode safely if SQLite is configured
    if "sqlite" in settings.DATABASE_URL:
        init_sqlite_wal(settings.DATABASE_URL)

    # 2. Synchronize database tables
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

def create_app(app_settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application with production-safe API documentation settings."""
    active_settings = app_settings or settings
    is_prod = active_settings.ENVIRONMENT.strip().lower() == "production"

    application = FastAPI(
        title=active_settings.APP_NAME,
        description=active_settings.APP_DESCRIPTION,
        version=active_settings.APP_VERSION,
        docs_url=None if is_prod else "/api/docs",
        redoc_url=None if is_prod else "/api/redoc",
        openapi_url=None if is_prod else "/api/openapi.json",
        lifespan=lifespan,
    )

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    application.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return application


app = create_app()


_METRICS = {
    "http_requests_total": 0,
    "http_errors_total": 0,
    "http_duration_ms_sum": 0.0,
}
_LOGIN_ATTEMPTS: dict[str, list[float]] = {}


# ── Request Timing, Telemetry, Rate Limiting & Security Middleware ────────────
@app.middleware("http")
async def add_security_and_timing_headers(request: Request, call_next):
    # Basic brute-force protection on login endpoint
    if request.url.path.endswith("/api/v1/auth/login") and request.method == "POST":
        client_ip = request.client.host if request.client else "unknown"
        now_ts = time.time()
        window = [ts for ts in _LOGIN_ATTEMPTS.get(client_ip, []) if now_ts - ts < 60.0]
        if len(window) >= max(settings.RATE_LIMIT_PER_MINUTE, 60):
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too many login attempts. Please wait 60 seconds and try again."},
            )
        window.append(now_ts)
        _LOGIN_ATTEMPTS[client_ip] = window

    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    _METRICS["http_requests_total"] += 1
    _METRICS["http_duration_ms_sum"] += elapsed_ms
    if response.status_code >= 400:
        _METRICS["http_errors_total"] += 1

    response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"

    # Strict Content Security Policy (Zero inline scripts permitted)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' https://cdn.tailwindcss.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self' ws:;"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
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
API_PREFIX = "/api/v1"

app.include_router(health.router, prefix=API_PREFIX, tags=["Health"])
app.include_router(auth.router, prefix=API_PREFIX, tags=["Authentication"])
app.include_router(users.router, prefix=API_PREFIX, tags=["Users"])
app.include_router(settings_route.router, prefix=API_PREFIX, tags=["Settings"])
app.include_router(dashboard.router, prefix=API_PREFIX, tags=["Dashboard"])
app.include_router(aws.router, prefix=API_PREFIX, tags=["AWS Integration"])
app.include_router(ci.router, prefix=API_PREFIX, tags=["CI/CD Gate"])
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
app.include_router(memory.router, prefix=API_PREFIX, tags=["Infrastructure Memory"])


@app.get("/metrics", include_in_schema=False)
async def prometheus_metrics():
    """Live Prometheus-compatible HTTP & process exposition metrics."""
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(
        "# HELP atlas_app_up ATLAS backend service status (1=up)\n"
        "# TYPE atlas_app_up gauge\n"
        "atlas_app_up 1\n"
        "# HELP atlas_http_requests_total Total HTTP requests handled since startup\n"
        "# TYPE atlas_http_requests_total counter\n"
        f"atlas_http_requests_total {_METRICS['http_requests_total']}\n"
        "# HELP atlas_http_errors_total Total HTTP 4xx/5xx responses since startup\n"
        "# TYPE atlas_http_errors_total counter\n"
        f"atlas_http_errors_total {_METRICS['http_errors_total']}\n"
        "# HELP atlas_http_request_duration_ms_sum Cumulative HTTP handling duration in ms\n"
        "# TYPE atlas_http_request_duration_ms_sum counter\n"
        f"atlas_http_request_duration_ms_sum {_METRICS['http_duration_ms_sum']:.2f}\n",
        media_type="text/plain; version=0.0.4",
    )


# ── Console Web UI ────────────────────────────────────────────────────────────
@app.get("/console", include_in_schema=False)
async def console_page():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return HTMLResponse(index_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>ATLAS Console Online</h1>")


@app.get("/", include_in_schema=False)
async def root(request: Request):
    accept = request.headers.get("accept", "")
    if "text/html" in accept:
        return await console_page()
    return {
        "name": settings.APP_NAME,
        "tagline": "Know the consequences before you change the cloud.",
        "version": settings.APP_VERSION,
        "docs": "/api/docs",
        "console": "/console",
    }
