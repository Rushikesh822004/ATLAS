"""
ATLAS Backend — Canonical FastAPI Application Entry Point
Unified backend API on Port 8080 serving REST APIs (/api/v1/*),
static assets, and the enterprise Standalone Console (/console and /).
"""
from __future__ import annotations

import hmac
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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
from app.cli.bootstrap_admin import bootstrap_first_admin_from_env
from app.core.config import Settings, get_settings
from app.core.database import AsyncSessionLocal, engine, get_db, init_sqlite_wal
from app.core.logging import get_logger, setup_logging
from app.core.rate_limit import RateLimiter
from app.core.security import decode_token
from app.models import Base, User, UserRole
from app.services.aws.client_factory import sanitize_aws_error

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

    active_settings: Settings = getattr(app.state, "settings", settings)
    db_engine = getattr(app.state, "engine", engine)
    session_factory = getattr(app.state, "session_factory", AsyncSessionLocal)

    logger.info(
        "atlas_starting",
        version=active_settings.APP_VERSION,
        port=active_settings.PORT,
        environment=active_settings.ENVIRONMENT,
    )

    # 1. Initialize SQLite WAL mode safely if SQLite is configured
    if "sqlite" in active_settings.DATABASE_URL:
        init_sqlite_wal(active_settings.DATABASE_URL)

    # 2. Synchronize database tables
    async with db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("database_tables_initialized")

    # 3. Temporary env-gated one-time Admin bootstrap (0 DB queries when absent)
    if active_settings.bootstrap_admin_configured:
        await bootstrap_first_admin_from_env(
            active_settings,
            session_factory=session_factory,
            allow_existing_users_noop=True,
        )

    yield

    logger.info("atlas_shutting_down")
    await db_engine.dispose()
    logger.info("atlas_stopped")


# ─────────────────────────────────────────────
# Application Factory
# ─────────────────────────────────────────────

_METRICS = {
    "http_requests_total": 0,
    "http_errors_total": 0,
    "http_duration_ms_sum": 0.0,
}

API_PREFIX = "/api/v1"


def _resolve_rate_limit_bucket(path: str, method: str) -> str | None:
    if method != "POST":
        return None
    if path.endswith("/api/v1/auth/login"):
        return "login"
    if path.endswith("/api/v1/auth/refresh"):
        return "refresh"
    if path.endswith("/api/v1/auth/change-password"):
        return "change_password"
    if path.endswith("/api/v1/changes/upload"):
        return "upload"
    if path.startswith("/api/v1/aws/connections/") and path.endswith("/discover"):
        return "aws_discover"
    return None


def create_app(app_settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application with production-safe API documentation, CORS, rate limits, and security headers."""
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
    application.state.settings = active_settings
    application.state.rate_limiter = RateLimiter(redis_url=active_settings.REDIS_URL)

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    application.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Requested-With",
            "Accept",
            "Origin",
            "X-Metrics-Token",
        ],
    )

    @application.middleware("http")
    async def add_security_and_timing_headers(request: Request, call_next):
        bucket = _resolve_rate_limit_bucket(request.url.path, request.method)
        if bucket is not None:
            client_ip = request.client.host if request.client else "unknown"
            rl_res = await application.state.rate_limiter.check(
                bucket=bucket,
                client_id=client_ip,
                limit=max(active_settings.RATE_LIMIT_PER_MINUTE, 1),
                window_seconds=60,
            )
            if not rl_res.allowed:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    headers={"Retry-After": str(rl_res.retry_after_seconds)},
                    content={
                        "detail": (
                            f"Rate limit exceeded for {bucket}. "
                            f"Please wait {rl_res.retry_after_seconds} seconds and try again."
                        )
                    },
                )

        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        _METRICS["http_requests_total"] += 1
        _METRICS["http_duration_ms_sum"] += elapsed_ms
        if response.status_code >= 400:
            _METRICS["http_errors_total"] += 1

        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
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
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"

        forwarded_proto = request.headers.get("x-forwarded-proto", "").strip().lower()
        if is_prod and (request.url.scheme == "https" or forwarded_proto == "https"):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        return response

    @application.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error(
            "unhandled_exception",
            path=request.url.path,
            method=request.method,
            error=sanitize_aws_error(exc, prefix=type(exc).__name__),
            exc_info=False,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal error occurred. Please try again later."},
        )

    application.include_router(health.router, prefix=API_PREFIX, tags=["Health"])
    application.include_router(auth.router, prefix=API_PREFIX, tags=["Authentication"])
    application.include_router(users.router, prefix=API_PREFIX, tags=["Users"])
    application.include_router(settings_route.router, prefix=API_PREFIX, tags=["Settings"])
    application.include_router(dashboard.router, prefix=API_PREFIX, tags=["Dashboard"])
    application.include_router(aws.router, prefix=API_PREFIX, tags=["AWS Integration"])
    application.include_router(ci.router, prefix=API_PREFIX, tags=["CI/CD Gate"])
    application.include_router(infrastructure.router, prefix=API_PREFIX, tags=["Infrastructure"])
    application.include_router(changes.router, prefix=API_PREFIX, tags=["Changes"])
    application.include_router(graph.router, prefix=API_PREFIX, tags=["Graph"])
    application.include_router(assessments.router, prefix=API_PREFIX, tags=["Assessments"])
    application.include_router(simulations.router, prefix=API_PREFIX, tags=["Simulations"])
    application.include_router(chaos.router, prefix=API_PREFIX, tags=["Chaos"])
    application.include_router(passports.router, prefix=API_PREFIX, tags=["Passports"])
    application.include_router(governance.router, prefix=API_PREFIX, tags=["Governance"])
    application.include_router(resilience.router, prefix=API_PREFIX, tags=["Resilience"])
    application.include_router(security.router, prefix=API_PREFIX, tags=["Security"])
    application.include_router(cost.router, prefix=API_PREFIX, tags=["Cost"])
    application.include_router(memory.router, prefix=API_PREFIX, tags=["Infrastructure Memory"])

    @application.get("/metrics", include_in_schema=False)
    async def prometheus_metrics(request: Request, db: AsyncSession = Depends(get_db)):
        """Live Prometheus-compatible HTTP & process exposition metrics."""
        configured_token = (active_settings.ATLAS_METRICS_TOKEN or "").strip()
        auth_header = request.headers.get("authorization", "")
        bearer_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        metrics_header = request.headers.get("x-metrics-token", "").strip()

        if is_prod or configured_token:
            token_ok = bool(
                configured_token
                and (
                    (metrics_header and hmac.compare_digest(metrics_header, configured_token))
                    or (bearer_token and hmac.compare_digest(bearer_token, configured_token))
                )
            )
            if not token_ok:
                if not bearer_token:
                    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required for /metrics")
                try:
                    payload = decode_token(bearer_token)
                    if payload.get("type") != "access" or not payload.get("sub"):
                        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
                    uid = UUID(str(payload["sub"]))
                except (JWTError, ValueError):
                    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

                user = (await db.execute(select(User).where(User.id == uid, User.is_active.is_(True)))).scalar_one_or_none()
                if not user:
                    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
                if user.role != UserRole.ADMIN:
                    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required for /metrics")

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

    @application.get("/console", include_in_schema=False)
    async def console_page():
        index_file = STATIC_DIR / "index.html"
        if index_file.exists():
            return HTMLResponse(index_file.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>ATLAS Console Online</h1>")

    @application.get("/", include_in_schema=False)
    async def root(request: Request):
        accept = request.headers.get("accept", "")
        if "text/html" in accept:
            return await console_page()
        return {
            "name": active_settings.APP_NAME,
            "tagline": "Know the consequences before you change the cloud.",
            "version": active_settings.APP_VERSION,
            "docs": "/api/docs",
            "console": "/console",
        }

    return application


app = create_app()
