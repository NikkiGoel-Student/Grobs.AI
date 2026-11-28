"""Startup checks: the API refuses to start without PostgreSQL and Redis (D-004, D-005)."""
import pytest
from sqlalchemy import create_engine

from app.core.config import Settings
from app.core.startup_checks import config_errors, connection_errors, verify_services

POSTGRES = "postgresql://u:p@127.0.0.1:5432/db"
# Nothing listens on port 1: connections are refused immediately.
DEAD_REDIS = "redis://127.0.0.1:1/0"


def _settings(**overrides) -> Settings:
    values = dict(
        ENVIRONMENT="development",
        SQLALCHEMY_DATABASE_URL=POSTGRES,
        REDIS_URL="redis://127.0.0.1:6379/0",
        CELERY_BROKER_URL="redis://127.0.0.1:6379/0",
    )
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_testing_environment_skips_all_checks():
    s = _settings(ENVIRONMENT="testing", SQLALCHEMY_DATABASE_URL="sqlite:///x.db", REDIS_URL=None)
    assert config_errors(s) == []
    verify_services(s, engine=None)  # must not touch the engine


def test_sqlite_is_refused_outside_tests():
    errors = config_errors(_settings(SQLALCHEMY_DATABASE_URL="sqlite:///./grobs.db"))
    assert any("PostgreSQL is required" in e for e in errors)


def test_missing_redis_url_is_refused():
    errors = config_errors(_settings(REDIS_URL=None))
    assert any("REDIS_URL is not set" in e for e in errors)


def test_valid_config_has_no_config_errors():
    assert config_errors(_settings()) == []


def test_unreachable_services_are_reported(tmp_path):
    s = _settings(REDIS_URL=DEAD_REDIS, CELERY_BROKER_URL=DEAD_REDIS)
    broken_db = create_engine("postgresql://u:p@127.0.0.1:1/db", connect_args={"connect_timeout": 2})
    errors = connection_errors(s, broken_db)
    assert any(e.startswith("Database unreachable") for e in errors)
    assert any(e.startswith("Redis unreachable") for e in errors)
    assert any(e.startswith("Celery broker unreachable") for e in errors)


def test_verify_services_raises_with_instructions():
    with pytest.raises(RuntimeError) as exc:
        verify_services(_settings(SQLALCHEMY_DATABASE_URL="sqlite:///./grobs.db"), engine=None)
    message = str(exc.value)
    assert "Refusing to start" in message
    assert "docker compose -f docker-compose.dev.yml up -d" in message


def test_broker_probe_is_not_done_per_request(monkeypatch):
    """celery_broker_available() must never open a connection (it used to cost ~4 s per request)."""
    from app.workers import base_worker
    from app.core.config import settings

    monkeypatch.setattr(settings, "ENVIRONMENT", "development")

    def _fail(*a, **k):
        raise AssertionError("celery_broker_available() tried to connect")

    import app.workers.celery_app as celery_app_module
    if celery_app_module.celery is not None:
        monkeypatch.setattr(celery_app_module.celery, "connection_for_write", _fail)
    assert base_worker.celery_broker_available() is base_worker.CELERY_AVAILABLE
