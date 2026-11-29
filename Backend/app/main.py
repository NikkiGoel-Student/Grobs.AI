"""
GrobsAI Backend - Main Application Entry Point

This is the main FastAPI application with:
- FastAPI app initialization
- Middleware configuration (CORS, rate limiting, logging)
- Router registration
- Database setup
- Request logging
- Error handling

Architecture:
- API Layer: routers/
- Service Layer: services/
- AI Services: ai_services/
- Pipelines: pipelines/
- Workers: workers/
- Core: core/ (config, database, security, logging, exceptions)
"""
import time
from contextlib import asynccontextmanager
from collections import defaultdict, deque
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from typing import Deque, Dict

# Import from new core module
from app.core.config import settings
from app.database.session import engine
import app.models  # noqa: F401  (registers all models with Base.metadata)
from app.core.logging import get_logger, setup_logging
from app.core.exceptions import register_exception_handlers
from app.routers import (
    auth_router,
    resume_router,
    jobs_router,
    applications_router,
    users_router,
    interview_router,
    subscription_router,
    admin_router,
    calendar_router,
    websocket_router,
)
from app.routers.analytics_router import router as analytics_router
from app.routers.notifications_router import router as notifications_router
from app.routers.evaluation_router import router as evaluation_router

# Configure logging
logger = setup_logging()

# Error monitoring (optional)
if settings.SENTRY_DSN:
    try:
        import sentry_sdk
        sentry_sdk.init(
            dsn=settings.SENTRY_DSN,
            environment=settings.ENVIRONMENT,
            release=f"grobsai-backend@{settings.APP_VERSION}",
            traces_sample_rate=0.1,
            send_default_pii=False,
        )
        logger.info("Sentry error monitoring enabled")
    except Exception as e:  # never block startup on monitoring
        logger.warning(f"Sentry initialisation failed: {e}")


# ==================== Rate Limiter ====================

class SimpleRateLimiter:
    """
    Sliding-window, in-memory rate limiter keyed by client IP.

    Limits are per process: with N workers the effective limit is N x the configured
    value. Put a shared limiter (reverse proxy / API gateway) in front for strict limits.
    """

    def __init__(self, requests_per_minute: int = 60):
        self.requests_per_minute = requests_per_minute
        self.requests: Dict[str, Deque[float]] = defaultdict(deque)
        self._last_purge = time.monotonic()

    def is_allowed(self, key: str) -> bool:
        """Check (and record) a request for the given key."""
        now = time.monotonic()
        window_start = now - 60

        bucket = self.requests[key]
        while bucket and bucket[0] <= window_start:
            bucket.popleft()

        if len(bucket) >= self.requests_per_minute:
            return False

        bucket.append(now)
        self._maybe_purge(now)
        return True

    def _maybe_purge(self, now: float) -> None:
        """Drop idle clients so memory does not grow without bound."""
        if now - self._last_purge < 60:
            return
        self._last_purge = now
        window_start = now - 60
        for key in [k for k, v in self.requests.items() if not v or v[-1] <= window_start]:
            del self.requests[key]


rate_limiter = SimpleRateLimiter(requests_per_minute=settings.RATE_LIMIT_PER_MINUTE)
auth_rate_limiter = SimpleRateLimiter(requests_per_minute=settings.AUTH_RATE_LIMIT_PER_MINUTE)

# Credential endpoints get a much stricter limit to slow down brute force / abuse
AUTH_RATE_LIMITED_PATHS = {
    "/api/auth/token",
    "/api/auth/register",
    "/api/auth/password-reset",
    "/api/auth/password-reset/confirm",
}


# ==================== Lifespan ====================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION} (environment={settings.ENVIRONMENT})")

    # Validate LLM provider configuration
    from app.services.llm_service import llm_service
    llm_status = llm_service.validate_api_keys()

    if llm_status["is_valid"]:
        logger.info(f"LLM Provider: {llm_status['active_provider']} configured successfully")
    else:
        logger.warning("No AI provider configured - AI features are unavailable (D-013)")
        for warning in llm_status.get("warnings", []):
            logger.warning(warning)

    # PostgreSQL and Redis are required outside tests (D-004, D-005): fail fast with a clear message.
    # The schema is managed only by Alembic (`alembic upgrade head`) in every environment.
    from app.core.startup_checks import verify_services
    verify_services(settings, engine)
    if settings.ENVIRONMENT.lower() != "testing":
        logger.info("Database and Redis reachable")

    yield

    # Shutdown
    logger.info("Shutting down GrobsAI Backend...")
    engine.dispose()


# ==================== App Initialization ====================

app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered career platform backend",
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)


# ==================== Exception Handlers ====================

register_exception_handlers(app)


# ==================== Custom Middleware ====================

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), geolocation=(), payment=()",
}


@app.middleware("http")
async def log_requests_and_rate_limit(request: Request, call_next):
    """Log HTTP requests, apply rate limiting and add security headers."""
    # Handle CORS preflight requests - let CORS middleware handle them
    if request.method == "OPTIONS":
        return await call_next(request)

    start_time = time.time()

    # Client IP. Behind a reverse proxy, run uvicorn with --proxy-headers and
    # --forwarded-allow-ips so this reflects X-Forwarded-For instead of the proxy.
    client_ip = request.client.host if request.client else "unknown"

    if settings.ENVIRONMENT != "testing":
        limiter = auth_rate_limiter if request.url.path in AUTH_RATE_LIMITED_PATHS else rate_limiter
        if not limiter.is_allowed(client_ip):
            logger.warning(f"Rate limit exceeded for IP: {client_ip} on {request.url.path}")
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please try again later."},
                headers={"Retry-After": "60"},
            )

    response = await call_next(request)

    process_time = time.time() - start_time

    # Health probes are frequent; keep them out of the logs
    if not request.url.path.startswith("/health"):
        logger.info(
            f"{request.method} {request.url.path} - "
            f"Status: {response.status_code} - "
            f"Time: {process_time:.3f}s - "
            f"IP: {client_ip}"
        )

    response.headers["X-Process-Time"] = f"{process_time:.4f}"
    for header, value in SECURITY_HEADERS.items():
        response.headers.setdefault(header, value)
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

    return response


# ==================== CORS Middleware (Must be outermost) ====================
# In FastAPI/Starlette, the LAST middleware added is the OUTERMOST, so CORS headers
# are also applied to responses produced by the middleware above (e.g. 429s).

cors_origins = list(settings.CORS_ORIGINS)

# Ensure local frontend origins are always allowed in development
if settings.ENVIRONMENT == "development":
    dev_origins = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5174", "http://127.0.0.1:5174"]
    for origin in dev_origins:
        if origin not in cors_origins:
            cors_origins.append(origin)

# Exception handlers reflect only these origins
app.state.cors_origins = cors_origins
logger.info(f"CORS enabled for origins: {cors_origins}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With"],
    expose_headers=["Content-Disposition", "X-Process-Time"],
)


# ==================== Routers ====================

app.include_router(auth_router.router)
app.include_router(resume_router.router)
app.include_router(jobs_router.router)
app.include_router(applications_router.router)
app.include_router(users_router.router)
app.include_router(interview_router.router)
app.include_router(subscription_router.router)
app.include_router(admin_router.router)
app.include_router(calendar_router.router)
app.include_router(websocket_router.router)
app.include_router(analytics_router)
app.include_router(notifications_router)
app.include_router(evaluation_router)

# ==================== Static Files (Uploads) ====================

# NOTE: Static mount of uploads directory is removed for security.
# Files should be served through protected endpoints (e.g., /api/resumes/{id}/preview)
# to ensure only authorized users can access their files.


# ==================== Health Check ====================

@app.get("/health", tags=["Health"])
async def health_check():
    """Liveness probe: the process is up and serving requests."""
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


@app.get("/health/ready", tags=["Health"])
async def readiness_check():
    """Readiness probe: dependencies (database, Redis when configured) are reachable."""
    from starlette.concurrency import run_in_threadpool

    checks: Dict[str, str] = {}

    def _check_db():
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))

    try:
        await run_in_threadpool(_check_db)
        checks["database"] = "ok"
    except Exception as e:
        logger.error(f"Readiness check: database unavailable: {e}")
        checks["database"] = "unavailable"

    if settings.REDIS_URL:
        def _check_redis():
            import redis
            redis.Redis.from_url(settings.REDIS_URL, socket_timeout=2, socket_connect_timeout=2).ping()
        try:
            await run_in_threadpool(_check_redis)
            checks["redis"] = "ok"
        except Exception as e:
            logger.error(f"Readiness check: redis unavailable: {e}")
            checks["redis"] = "unavailable"

    ready = all(v == "ok" for v in checks.values())
    body: Dict[str, object] = {"status": "ready" if ready else "not_ready", "checks": checks}

    # Background workers are reported but don't gate readiness: the API can serve requests
    # without them, but queued work (resume processing, emails) waits until one is running.
    def _ping_workers() -> int:
        from app.workers.celery_app import celery as _celery
        if _celery is None or not settings.REDIS_URL:
            return 0
        return len(_celery.control.ping(timeout=1.0) or [])

    try:
        workers = await run_in_threadpool(_ping_workers)
    except Exception as e:
        logger.warning(f"Readiness check: worker ping failed: {e}")
        workers = 0
    body["workers"] = workers
    if workers == 0:
        body["warnings"] = ["No background worker is running; uploads will stay queued. "
                            "Start one with: celery -A app.workers.celery_app worker -P solo -l info"]

    # LLM provider details help when debugging, but should not be published in production
    if not settings.is_production:
        from app.services.llm_service import llm_service
        body["llm_provider"] = llm_service.validate_api_keys()

    return JSONResponse(status_code=200 if ready else 503, content=body)


@app.get("/")
async def root():
    """Root endpoint."""
    body = {
        "message": f"Welcome to {settings.APP_NAME} API",
        "version": settings.APP_VERSION
    }
    if settings.docs_enabled:
        body["docs"] = "/docs"
    return body


# ==================== Run ====================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host=settings.HOST,
        port=settings.PORT,
        log_level=settings.LOG_LEVEL.lower()
    )

