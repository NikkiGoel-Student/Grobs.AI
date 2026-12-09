"""GrobsAI API."""
import contextvars
import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

import app.models  # noqa: F401  (registers all models with Base.metadata)
from app.core import limits
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.health import readiness
from app.core.logging import setup_logging
from app.database.session import engine
from app.modules.admin.router import router as admin_router
from app.modules.auth.router import router as auth_router
from app.modules.billing.router import router as billing_router
from app.modules.interview.chat import router as chat_router
from app.modules.interview.router import router as interview_router
from app.modules.jobs.applications import router as applications_router
from app.modules.jobs.router import router as jobs_router
from app.modules.notifications.router import router as notifications_router
from app.modules.resumes.router import router as resumes_router
from app.routers.analytics_router import router as analytics_router
from app.routers.calendar_router import router as calendar_router
from app.routers.users_router import router as users_router

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class _RequestId(logging.Filter):
    def filter(self, record):
        record.request_id = request_id_var.get()
        return True


logger = setup_logging()
for _handler in logging.getLogger().handlers:
    _handler.addFilter(_RequestId())
    if _handler.formatter and "%(request_id)s" not in (_handler.formatter._fmt or ""):
        _handler.setFormatter(type(_handler.formatter)(_handler.formatter._fmt.replace("%(message)s", "[%(request_id)s] %(message)s"), _handler.formatter.datefmt))

if settings.SENTRY_DSN:
    try:
        import sentry_sdk
        sentry_sdk.init(dsn=settings.SENTRY_DSN, environment=settings.ENVIRONMENT, release=f"grobsai-backend@{settings.APP_VERSION}",
                        traces_sample_rate=0.1, send_default_pii=False, max_request_body_size="never", include_local_variables=False)
        logger.info("Sentry error monitoring enabled")
    except Exception as e:  # never block startup on monitoring
        logger.warning(f"Sentry initialisation failed: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION} (environment={settings.ENVIRONMENT})")
    # PostgreSQL and Redis are required outside tests (D-004, D-005). The schema is managed only by Alembic.
    from app.core.startup_checks import verify_services
    verify_services(settings, engine)
    from app import ai
    if ai.available():
        ai.gateway()        # import the SDK (seconds) once here, never inside a request (Q7.2)
    from app.ai import embeddings
    embeddings.warm_in_background()     # first match/search would otherwise wait ~4 s for the model (Q7.13)
    yield
    engine.dispose()


app = FastAPI(title=settings.APP_NAME, description="Career platform backend", version=settings.APP_VERSION, lifespan=lifespan,
              docs_url="/docs" if settings.docs_enabled else None, redoc_url="/redoc" if settings.docs_enabled else None,
              openapi_url="/openapi.json" if settings.docs_enabled else None)
register_exception_handlers(app)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), geolocation=(), payment=()",
}
# Credential endpoints get a much stricter limit to slow down brute force and abuse
AUTH_PATHS = {"/api/auth/token", "/api/auth/register", "/api/auth/password-reset", "/api/auth/password-reset/confirm", "/api/auth/delete-account",
              "/api/auth/password", "/api/auth/verify-email/resend"}


class RequestContext:
    """
    Request id, rate limit, security headers and one log line per request. A plain ASGI middleware:
    BaseHTTPMiddleware would buffer the event streams.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] == "OPTIONS":
            return await self.app(scope, receive, send)
        start, path = time.perf_counter(), scope["path"]
        headers = dict(scope["headers"])
        given = headers.get(b"x-request-id", b"").decode("latin-1")
        request_id = given if re.fullmatch(r"[A-Za-z0-9-]{8,64}", given) else uuid.uuid4().hex[:16]
        token = request_id_var.set(request_id)
        # Behind a proxy, gunicorn's forwarded_allow_ips makes this the real client address
        ip = scope["client"][0] if scope.get("client") else "unknown"
        status = 500

        async def send_wrapped(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                have = {k.lower() for k, _ in message["headers"]}
                extra = {"X-Request-ID": request_id, **SECURITY_HEADERS}
                if settings.is_production:
                    extra["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
                message["headers"] = [*message["headers"], *((k.lower().encode(), v.encode()) for k, v in extra.items() if k.lower().encode() not in have)]
            await send(message)

        try:
            if settings.ENVIRONMENT.lower() != "testing" and not path.startswith("/health"):
                auth = path in AUTH_PATHS
                allowed = await limits.allow(f"auth:{ip}" if auth else f"ip:{ip}", settings.AUTH_RATE_LIMIT_PER_MINUTE if auth else settings.RATE_LIMIT_PER_MINUTE)
                if not allowed:
                    logger.warning(f"rate limit exceeded on {path}")
                    return await JSONResponse({"detail": "Too many requests. Please wait a minute and try again."}, 429, headers={"Retry-After": "60"})(
                        scope, receive, send_wrapped)
            await self.app(scope, receive, send_wrapped)
        finally:
            if not path.startswith("/health"):      # probes are frequent; query strings may hold personal data and are never logged
                logger.info(f"{scope['method']} {path} {status} {time.perf_counter() - start:.3f}s")
            request_id_var.reset(token)


app.add_middleware(RequestContext)

# CORS is added last, so it is the outermost middleware and also covers 429 responses
cors_origins = list(settings.CORS_ORIGINS)
if settings.ENVIRONMENT == "development":
    for port in (5173, 5174, 3000):
        for host in ("localhost", "127.0.0.1"):
            if f"http://{host}:{port}" not in cors_origins:
                cors_origins.append(f"http://{host}:{port}")
app.state.cors_origins = cors_origins       # exception handlers reflect only these origins
app.add_middleware(CORSMiddleware, allow_origins=cors_origins, allow_credentials=True, allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With", "X-Request-ID"], expose_headers=["Content-Disposition", "X-Request-ID"])

for _router in (auth_router, resumes_router, jobs_router, applications_router, users_router, interview_router, chat_router, billing_router, admin_router,
                calendar_router, analytics_router, notifications_router):
    app.include_router(_router)


@app.get("/health", tags=["Health"])
async def health_check():
    """Liveness probe."""
    return {"status": "healthy", "service": settings.APP_NAME, "version": settings.APP_VERSION}


@app.get("/health/ready", tags=["Health"])
async def readiness_check(request: Request):
    """Readiness probe: the database and Redis are reachable. Details are for admins and development only."""
    ready, body = await run_in_threadpool(readiness)
    if settings.is_production:
        body = {"status": body["status"], "checks": body["checks"]}
    return JSONResponse(status_code=200 if ready else 503, content=body)


@app.get("/")
async def root():
    return {"message": f"Welcome to {settings.APP_NAME} API", "version": settings.APP_VERSION, **({"docs": "/docs"} if settings.docs_enabled else {})}
