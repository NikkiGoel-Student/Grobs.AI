"""
Shared fixtures. Tests run on PostgreSQL (TEST_DATABASE_URL, default: the dev container, database
grobsai_test, which is created and emptied here). There is no SQLite fallback: the product does not
support it (D-004). Celery tasks run eagerly; email, Stripe and the AI provider are never contacted.
"""
import os
import tempfile
import uuid

URL = os.environ.get("TEST_DATABASE_URL", "postgresql://grobsai:grobsai_dev@127.0.0.1:5432/grobsai_test")
assert URL.rsplit("/", 1)[1].split("?")[0].endswith("_test"), "TEST_DATABASE_URL must name a database ending in _test: it is emptied"
TMP = os.environ.setdefault("GROBSAI_TEST_TMP", tempfile.mkdtemp(prefix="grobsai-tests-"))
os.environ.update(ENVIRONMENT="testing", SQLALCHEMY_DATABASE_URL=URL, UPLOAD_DIR=os.path.join(TMP, "uploads"), LOG_FILE="", REDIS_URL="", SMTP_HOST="",
                  ANTHROPIC_API_KEY="", STRIPE_SECRET_KEY="", STRIPE_WEBHOOK_SECRET="", STRIPE_PRO_PRICE_ID="", SENTRY_DSN="", PDF_RENDER_URL="", ENCRYPTION_KEY="",
                  SECRET_KEY="test-secret-key-test-secret-key-test", REFRESH_SECRET_KEY="test-refresh-key-test-refresh-key-te")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text


def _create_database():
    admin = create_engine(URL.rsplit("/", 1)[0] + "/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        if not c.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": URL.rsplit("/", 1)[1]}).first():
            c.execute(text(f'CREATE DATABASE "{URL.rsplit("/", 1)[1]}"'))
    admin.dispose()


_create_database()
from app.database.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

TestingSessionLocal = SessionLocal


@pytest.fixture(scope="session", autouse=True)
def schema():
    # Two test runs on one database would empty it under each other: the second waits for the first.
    lock = engine.connect()
    lock.execute(text("SELECT pg_advisory_lock(7253)"))
    lock.commit()
    with engine.begin() as c:
        c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public; CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    yield
    lock.execute(text("SELECT pg_advisory_unlock(7253)"))
    lock.close()


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


class Account:
    def __init__(self, client, email=None, password="Passw0rd!test"):
        self.client, self.email, self.password = client, email or f"u{uuid.uuid4().hex[:12]}@example.com", password
        r = client.post("/api/auth/register", json={"email": self.email, "password": password, "full_name": "Test Person"})
        assert r.status_code == 201, r.text
        self.tokens = r.json()
        self.headers = {"Authorization": f"Bearer {self.tokens['access_token']}"}
        self.id = client.get("/api/auth/me", headers=self.headers).json()["id"]

    def __getattr__(self, method):
        if method not in ("get", "post", "put", "delete"):
            raise AttributeError(method)
        return lambda url, **kw: getattr(self.client, method)(url, headers=self.headers, **kw)

    def upload(self, name="g01.pdf"):
        path = os.path.join(os.path.dirname(__file__), "golden", name)
        with open(path, "rb") as fh:
            r = self.post("/api/resumes/upload", files={"file": (name, fh, "application/pdf")})
        assert r.status_code == 202, r.text
        return r.json()


@pytest.fixture
def user(client):
    return Account(client)


@pytest.fixture
def other(client):
    return Account(client)


@pytest.fixture
def admin(client, db):
    from app.models import User
    a = Account(client)
    db.get(User, a.id).is_admin = True
    db.commit()
    return a


@pytest.fixture
def auth_headers(user):
    return user.headers
