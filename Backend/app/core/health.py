"""Dependency checks shared by /health/ready and the admin page. Worker count is cached for 10 s."""
import time
from typing import Any, Dict, Tuple

from sqlalchemy import text

from app.core.config import settings
from app.core.logging import get_logger
from app.database.session import engine

logger = get_logger(__name__)
_workers = {"at": 0.0, "n": 0}


def _worker_count() -> int:
    if settings.ENVIRONMENT.lower() == "testing":
        return 0
    if time.monotonic() - _workers["at"] > 10:
        from app.workers.celery_app import celery
        try:
            _workers["n"] = len(celery.control.ping(timeout=1.0) or [])
        except Exception as exc:
            logger.warning(f"Worker ping failed: {type(exc).__name__}")
            _workers["n"] = 0
        _workers["at"] = time.monotonic()
    return _workers["n"]


def readiness() -> Tuple[bool, Dict[str, Any]]:
    checks: Dict[str, str] = {}
    timings: Dict[str, float] = {}

    def check(name, fn):
        t = time.perf_counter()
        try:
            fn()
            checks[name] = "ok"
            timings[name] = round(1000 * (time.perf_counter() - t), 1)
        except Exception as exc:
            logger.error(f"Readiness: {name} unavailable: {type(exc).__name__}")
            checks[name] = "unavailable"

    def db():
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))

    check("database", db)
    if settings.REDIS_URL:
        import redis
        check("redis", lambda: redis.Redis.from_url(settings.REDIS_URL, socket_timeout=2, socket_connect_timeout=2).ping())
    from app.ai import available
    from app.modules.resumes.render import pdf_engine
    from app.workers.email import configured
    ready = all(v == "ok" for v in checks.values())
    body: Dict[str, Any] = {"status": "ready" if ready else "not_ready", "checks": checks, "latency_ms": timings, "workers": _worker_count(),
                            "features": {"ai": available(), "pdf": bool(pdf_engine()), "email": configured(), "payments": bool(settings.STRIPE_SECRET_KEY)}}
    if body["workers"] == 0:
        body["warnings"] = ["No background worker is running; uploads will stay queued. Start one with: "
                            "celery -A app.workers.celery_app worker -P solo -l info"]
    return ready, body
