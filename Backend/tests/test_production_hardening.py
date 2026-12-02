"""
Regression tests for production-hardening fixes:
token handling, upload validation, authorization checks, CORS and config validation.
"""
import io
import uuid

import pytest

from app.core import security
from app.core.config import Settings
from tests.conftest import TestingSessionLocal


def _register(client, email=None, password="TestPassword123!"):
    email = email or f"user_{uuid.uuid4().hex[:10]}@example.com"
    res = client.post("/api/auth/register", json={"email": email, "password": password})
    assert res.status_code == 201, res.text
    data = res.json()
    return email, {"Authorization": f"Bearer {data['access_token']}"}, data["refresh_token"]


# ==================== Tokens ====================

class TestTokenHandling:
    def test_password_reset_token_is_not_an_access_token(self, client):
        email, _, _ = _register(client)
        reset_token = security.create_password_reset_token(email)
        res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {reset_token}"})
        assert res.status_code == 401

    def test_email_verification_token_is_not_an_access_token(self, client):
        email, _, _ = _register(client)
        token = security.create_email_verification_token(email)
        res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 401

    def test_refresh_token_is_single_use(self, client):
        _, _, refresh_token = _register(client)
        first = client.post("/api/auth/refresh", json={"refresh_token": refresh_token})
        assert first.status_code == 200
        assert first.json()["refresh_token"] != refresh_token

        # Re-using the rotated token must fail
        again = client.post("/api/auth/refresh", json={"refresh_token": refresh_token})
        assert again.status_code == 401

        # The new one works
        new = client.post("/api/auth/refresh", json={"refresh_token": first.json()["refresh_token"]})
        assert new.status_code == 200

    def test_logout_revokes_refresh_token(self, client):
        _, headers, refresh_token = _register(client)
        res = client.post("/api/auth/logout", json={"refresh_token": refresh_token}, headers=headers)
        assert res.status_code == 200
        res = client.post("/api/auth/refresh", json={"refresh_token": refresh_token})
        assert res.status_code == 401

    def test_password_reset_token_single_use(self, client):
        from app.models import User

        email, _, _ = _register(client)
        db = TestingSessionLocal()
        try:
            user = db.query(User).filter(User.email == email).first()
            token = security.create_password_reset_token(email, user.hashed_password)
        finally:
            db.close()

        ok = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "NewPassword123!"})
        assert ok.status_code == 200, ok.text

        reused = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "Another123!!"})
        assert reused.status_code == 400

    def test_deactivated_user_token_rejected(self, client):
        from app.models import User

        email, headers, _ = _register(client)
        assert client.get("/api/auth/me", headers=headers).status_code == 200

        db = TestingSessionLocal()
        try:
            db.query(User).filter(User.email == email).update({"is_active": False})
            db.commit()
        finally:
            db.close()

        assert client.get("/api/auth/me", headers=headers).status_code == 401


# ==================== Uploads ====================

class TestUploadValidation:
    def test_rejects_unsupported_extension(self, client):
        _, headers, _ = _register(client)
        res = client.post(
            "/api/resumes/upload",
            files={"file": ("resume.exe", io.BytesIO(b"MZ\x90\x00"), "application/octet-stream")},
            headers=headers,
        )
        assert res.status_code == 415

    def test_rejects_content_not_matching_extension(self, client):
        _, headers, _ = _register(client)
        res = client.post(
            "/api/resumes/upload",
            files={"file": ("resume.pdf", io.BytesIO(b"<html>not a pdf</html>"), "application/pdf")},
            headers=headers,
        )
        assert res.status_code == 415

    def test_rejects_oversized_file(self, client, monkeypatch):
        from app.core.config import settings

        monkeypatch.setattr(settings, "MAX_FILE_SIZE_MB", 1)
        _, headers, _ = _register(client)
        big = b"%PDF-1.4\n" + b"0" * (1024 * 1024 + 10)
        res = client.post(
            "/api/resumes/upload",
            files={"file": ("resume.pdf", io.BytesIO(big), "application/pdf")},
            headers=headers,
        )
        assert res.status_code == 413

    def test_storage_key_cannot_escape_upload_dir(self, tmp_path):
        from app.integrations.cloud_storage import LocalStorageService

        storage = LocalStorageService(base_dir=str(tmp_path))
        with pytest.raises(ValueError):
            storage._get_file_path("../../etc/passwd")

    def test_traversal_filename_is_sanitised(self, tmp_path, monkeypatch):
        from app.integrations import cloud_storage
        from app.integrations.cloud_storage import LocalStorageService

        service = cloud_storage.CloudStorageService()
        monkeypatch.setattr(service, "provider", LocalStorageService(base_dir=str(tmp_path)))
        obj = service.upload_resume(1, b"%PDF-1.4", "../../../../evil name.pdf")
        assert ".." not in obj.key
        assert obj.key.endswith("_evil_name.pdf")
        assert (tmp_path / obj.key).exists()


# ==================== Authorization ====================

class TestAuthorization:
    def test_every_route_needs_a_login_unless_listed(self, client):
        from app.main import app
        public = {"/health", "/health/ready", "/", "/api/subscriptions/plans", "/api/auth/register", "/api/auth/token", "/api/auth/refresh", "/api/auth/logout",
                  "/api/auth/password-reset", "/api/auth/password-reset/confirm", "/api/auth/verify-email"}
        for path, methods in app.openapi()["paths"].items():
            for method in methods:
                if path not in public:
                    url = path.replace("{action}", "activate")
                    for name in ("resume_id", "version_id", "job_id", "application_id", "session_id", "question_id", "answer_id", "user_id", "notification_id", "event_id"):
                        url = url.replace("{%s}" % name, "1")
                    assert getattr(client, method)(url).status_code == 401, (method, path)

    def test_recommendations_for_other_users_resume_are_hidden(self, client):
        from app.models import Resume, User

        owner_email, _, _ = _register(client)
        _, other_headers, _ = _register(client)

        db = TestingSessionLocal()
        try:
            owner = db.query(User).filter(User.email == owner_email).first()
            resume = Resume(user_id=owner.id, title="Owner resume")
            db.add(resume)
            db.commit()
            resume_id = resume.id
        finally:
            db.close()

        res = client.get(f"/api/jobs/recommendations?resume_id={resume_id}", headers=other_headers)
        assert res.status_code == 404

    def test_application_with_other_users_resume_rejected(self, client):
        from app.models import Resume, User

        owner_email, _, _ = _register(client)
        _, other_headers, _ = _register(client)

        db = TestingSessionLocal()
        try:
            owner = db.query(User).filter(User.email == owner_email).first()
            resume = Resume(user_id=owner.id, title="Owner resume")
            db.add(resume)
            db.commit()
            resume_id = resume.id
        finally:
            db.close()

        res = client.post(
            "/api/applications",
            json={"resume_id": resume_id, "job_title": "Engineer", "company": "Acme", "status": "applied"},
            headers=other_headers,
        )
        assert res.status_code == 404


# ==================== CORS / headers ====================

class TestHttpHardening:
    def test_error_response_does_not_reflect_unknown_origin(self, client):
        res = client.get("/api/auth/me", headers={"Origin": "https://evil.example"})
        assert res.status_code == 401
        assert res.headers.get("access-control-allow-origin") != "https://evil.example"

    def test_error_response_reflects_allowed_origin(self, client):
        res = client.get("/api/auth/me", headers={"Origin": "http://localhost:5173"})
        assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"

    def test_security_headers_present(self, client):
        res = client.get("/health")
        assert res.status_code == 200
        assert res.headers["x-content-type-options"] == "nosniff"
        assert res.headers["x-frame-options"] == "DENY"

    def test_readiness_reports_database(self, client):
        res = client.get("/health/ready")
        assert res.json()["checks"]["database"] == "ok"


# ==================== Configuration ====================

class TestProductionConfig:
    def _settings(self, **overrides):
        base = dict(
            ENVIRONMENT="production",
            SECRET_KEY="s" * 40,
            REFRESH_SECRET_KEY="r" * 40,
            ENCRYPTION_KEY="cw_0x689RpI-jtRR7oE8h_eQsKImvJapLeSbXpwF4e4=",
            REDIS_URL="redis://redis:6379/0",
            SQLALCHEMY_DATABASE_URL="postgresql://u:p@db/grobs",
            CORS_ORIGINS=["https://app.example.com"],
            DEBUG=False,
        )
        base.update(overrides)
        return Settings(_env_file=None, **base)

    def test_valid_production_config_passes(self):
        self._settings().validate_for_production()

    @pytest.mark.parametrize("override", [
        {"SECRET_KEY": "your-super-secret-key-change-this-in-production-min-32-chars"},
        {"REFRESH_SECRET_KEY": "s" * 40},  # same as SECRET_KEY
        {"ENCRYPTION_KEY": "not-a-fernet-key"},
        {"SQLALCHEMY_DATABASE_URL": "sqlite:///./grobs.db"},
        {"REDIS_URL": None},
        {"DEBUG": True},
        {"CORS_ORIGINS": ["*"]},
    ])
    def test_unsafe_production_config_rejected(self, override):
        with pytest.raises(RuntimeError):
            self._settings(**override).validate_for_production()

    def test_docs_disabled_in_production_by_default(self):
        assert self._settings().docs_enabled is False
        assert self._settings(ENABLE_DOCS=True).docs_enabled is True

    def test_cors_origins_accept_comma_separated(self, monkeypatch):
        monkeypatch.setenv("CORS_ORIGINS", "https://a.example, https://b.example/")
        s = Settings(_env_file=None)
        assert s.CORS_ORIGINS == ["https://a.example", "https://b.example"]
