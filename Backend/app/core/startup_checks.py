"""
Startup checks: refuse to start when required services are missing (D-004, D-005).

Outside ENVIRONMENT=testing the API needs a PostgreSQL database and a reachable Redis
(queue + refresh tokens). Checking once at startup replaces the per-request broker probe
that used to add seconds to requests whenever Redis was down.
"""
from typing import List

from sqlalchemy import text

from app.core.config import Settings

DEV_SERVICES_HINT = (
    "Start the development services with:\n"
    "    docker compose -f docker-compose.dev.yml up -d\n"
    "and check SQLALCHEMY_DATABASE_URL / REDIS_URL / CELERY_BROKER_URL in Backend/.env "
    "(see Backend/.env.example)."
)


def config_errors(settings: Settings) -> List[str]:
    """Configuration problems that make the services unusable, without connecting to anything."""
    if settings.ENVIRONMENT.lower() == "testing":
        return []
    errors: List[str] = []
    if settings.SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
        errors.append("SQLALCHEMY_DATABASE_URL points to SQLite; PostgreSQL is required (D-004)")
    if not settings.REDIS_URL:
        errors.append("REDIS_URL is not set; Redis is required (D-005)")
    return errors


def connection_errors(settings: Settings, engine) -> List[str]:
    """Try each required service once with a short timeout."""
    errors: List[str] = []

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as e:
        errors.append(f"Database unreachable: {type(e).__name__}: {str(e).splitlines()[0]}")

    import redis

    for name, url in (("Redis", settings.REDIS_URL), ("Celery broker", settings.CELERY_BROKER_URL)):
        if not url or not url.startswith(("redis://", "rediss://")):
            continue
        try:
            redis.Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2).ping()
        except Exception as e:
            errors.append(f"{name} unreachable at {url}: {type(e).__name__}")

    return errors


def verify_services(settings: Settings, engine) -> None:
    """Raise RuntimeError with every problem found; no-op when ENVIRONMENT=testing."""
    if settings.ENVIRONMENT.lower() == "testing":
        return
    errors = config_errors(settings)
    if not errors:
        errors = connection_errors(settings, engine)
    if errors:
        raise RuntimeError(
            "Refusing to start: required services are not available.\n  - "
            + "\n  - ".join(errors)
            + "\n" + DEV_SERVICES_HINT
        )
