import re

import pytest

from app.models import Resume, User
from app.modules.auth import service as auth
from app.workers import email as mail


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(auth, "_mail", lambda to, template, data: sent.append((to, template, data)))
    return sent


class TestReset:
    def test_full_flow_signs_out_other_devices_and_works_once(self, user, client, outbox):
        assert client.post("/api/auth/password-reset", json={"email": user.email.upper()}).status_code == 200
        token = outbox[-1][2]["token"]
        body = {"token": token, "new_password": "Another-pass-9"}
        assert client.post("/api/auth/password-reset/confirm", json=body).status_code == 200
        assert client.post("/api/auth/password-reset/confirm", json=body).status_code == 400
        assert user.get("/api/auth/me").status_code == 401
        assert client.post("/api/auth/refresh", json={"refresh_token": user.tokens["refresh_token"]}).status_code == 401
        assert client.post("/api/auth/token", data={"username": user.email, "password": user.password}).status_code == 401
        assert client.post("/api/auth/token", data={"username": user.email, "password": "Another-pass-9"}).status_code == 200
        assert outbox[-1][1] == "password_changed"

    def test_unknown_email_gets_the_same_answer_and_no_mail(self, user, client, outbox):
        a = client.post("/api/auth/password-reset", json={"email": "nobody@example.com"})
        assert not outbox
        assert a.json() == client.post("/api/auth/password-reset", json={"email": user.email}).json()

    def test_bad_tokens(self, client, user):
        for t in ("", "junk", user.tokens["access_token"]):
            assert client.post("/api/auth/password-reset/confirm", json={"token": t, "new_password": "longenough1"}).status_code == 400

    @pytest.mark.parametrize("pw", ["short", "x" * 73, " " * 10])
    def test_password_rules(self, client, pw):
        assert client.post("/api/auth/register", json={"email": "p@example.com", "password": pw}).status_code == 422


class TestVerification:
    def test_verify(self, client, outbox):
        from tests.conftest import Account
        a = Account(client)
        assert a.get("/api/auth/me").json()["email_verified"] is False
        token = next(d["token"] for to, t, d in outbox if t == "welcome" and to == a.email)
        assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 200
        assert a.get("/api/auth/me").json()["email_verified"] is True

    def test_resend_says_when_email_is_not_set_up(self, user):
        assert user.post("/api/auth/verify-email/resend").status_code == 503

    def test_reset_token_cannot_verify(self, client, user, outbox):
        client.post("/api/auth/password-reset", json={"email": user.email})
        assert client.post("/api/auth/verify-email", json={"token": outbox[-1][2]["token"]}).status_code == 400


class TestAccount:
    def test_email_cannot_be_changed_through_the_profile(self, user, other):
        user.put("/api/users/me", json={"email": other.email, "full_name": "New"})
        me = user.get("/api/users/me").json()
        assert me["email"] == user.email and me["full_name"] == "New"

    def test_profile_rejects_script_links(self, user):
        assert user.put("/api/users/me", json={"website": "javascript:alert(1)"}).status_code == 422

    def test_profile_cannot_grant_admin(self, user):
        user.put("/api/users/me", json={"is_admin": True, "is_active": False})
        assert user.get("/api/users/me").json()["is_admin"] is False

    def test_email_is_case_insensitive(self, client, user):
        assert client.post("/api/auth/register", json={"email": user.email.upper(), "password": "longenough1"}).status_code == 409
        assert client.post("/api/auth/token", data={"username": user.email.upper(), "password": user.password}).status_code == 200

    def test_change_password_keeps_this_device(self, user, client):
        r = user.put("/api/auth/password", json={"old_password": user.password, "new_password": "Brand-new-1"})
        assert r.status_code == 200 and user.get("/api/auth/me").status_code == 401
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).status_code == 200
        assert user.put("/api/auth/password", json={"old_password": "x", "new_password": "Brand-new-1"}).status_code == 401

    def test_delete_account_removes_everything(self, user, db):
        rid = user.upload()["id"]
        user.post("/api/applications", json={"job_title": "a", "company": "b", "resume_id": rid})
        user.post("/api/interview/sessions", json={"job_title": "Dev", "question_count": 1, "resume_id": rid})
        user.post("/api/calendar/events", json={"title": "x", "date": "2026-12-01", "time": "10:00"})
        user.get("/api/users/me/settings")
        user.post(f"/api/resumes/{rid}/match", json={"job_description": "Python and SQL and Power BI are required for this job."})
        assert user.post("/api/auth/delete-account", json={"password": "wrong"}).status_code == 400
        assert user.post("/api/auth/delete-account", json={"password": user.password}).status_code == 200
        assert db.get(User, user.id) is None and db.get(Resume, rid) is None
        assert user.get("/api/auth/me").status_code == 401

    def test_settings(self, user):
        out = user.put("/api/users/me/settings", json={"job_alerts": False}).json()
        prefs = out.pop("job_preferences")
        assert out == {"email_notifications": True, "job_alerts": False, "job_country": "", "job_city": "", "include_remote": True}
        assert prefs["country"] == "" and prefs["include_remote"] is True          # no resume yet: nothing inferred

    def test_dashboard_and_analytics_have_no_invented_numbers(self, user):
        d = user.get("/api/users/me/dashboard").json()
        assert d["average_score"] is None and d["resumes"] == 0
        a = user.get("/api/analytics/user").json()
        assert a["interview_rate"] is None and a["average_score"] is None and a["skills"] == [] and all(t["applications"] == 0 for t in a["trend"])
        user.post("/api/applications", json={"job_title": "a", "company": "b", "status": "interview"})
        a = user.get("/api/analytics/user").json()
        assert a["applications"] == 1 and a["interview_rate"] == 100.0 and sum(t["applications"] for t in a["trend"]) == 1


class TestEmail:
    def test_not_configured_is_said(self):
        assert mail.deliver("a@example.com", "welcome", {"name": "", "token": "t"}) == "not_configured"

    @pytest.mark.parametrize("template", list(mail.SUBJECTS))
    def test_every_template_renders_with_text_part(self, monkeypatch, template):
        sent = []

        class SMTP:
            def __init__(self, *a, **k): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def starttls(self): pass
            def login(self, *a): pass
            def send_message(self, m): sent.append(m)
        monkeypatch.setattr(mail.smtplib, "SMTP", SMTP)
        monkeypatch.setattr(mail.settings, "SMTP_HOST", "x")
        assert mail.deliver("a@example.com", template, {"name": "<b>Jo</b>", "token": "tok", "title": "CV", "resume_id": 4}) == "sent"
        text, html = (p.get_payload(decode=True).decode() for p in sent[0].get_payload())
        assert "&lt;b&gt;Jo" in html and "<b>Jo</b>" in text and "<p>" not in text and "{{" not in html
        if template == "password_reset":
            assert re.search(r"/reset-password\?token=tok", text)


class TestNotifications:
    def test_list_read_delete_and_isolation(self, user, other):
        user.upload()
        n = user.get("/api/notifications").json()[0]
        assert user.get("/api/notifications/unread-count").json()["count"] >= 1
        assert other.put(f"/api/notifications/{n['id']}/read").status_code == 404 and other.delete(f"/api/notifications/{n['id']}").status_code == 404
        user.put("/api/notifications/read-all")
        assert user.get("/api/notifications/unread-count").json()["count"] == 0
        assert user.delete(f"/api/notifications/{n['id']}").status_code == 200

    def test_reminders_once_a_day(self, user):
        from app.modules.notifications.tasks import reminders
        from datetime import date
        today = date.today().isoformat()
        user.post("/api/calendar/events", json={"title": "Interview at X", "date": today, "time": "10:00"})
        user.post("/api/applications", json={"job_title": "Dev", "company": "X", "follow_up_date": today})
        reminders()
        reminders()
        assert len([n for n in user.get("/api/notifications").json() if n["title"] in ("Today in your calendar", "Follow up today")]) == 2

    def test_event_stream_needs_a_token(self, client):
        assert client.get("/api/events").status_code == 401


class TestAdmin:
    PATHS = ["/api/admin/overview", "/api/admin/users", "/api/admin/resumes", "/api/admin/job-sources", "/api/admin/health"]

    @pytest.mark.parametrize("path", PATHS)
    def test_admins_only(self, client, user, admin, path):
        assert client.get(path).status_code == 401 and user.get(path).status_code == 403 and admin.get(path).status_code == 200

    def test_numbers_come_from_the_database(self, admin, user, db):
        user.upload()
        o = admin.get("/api/admin/overview").json()
        assert o["users"]["total"] == db.query(User).count() and o["resumes"]["total"] == db.query(Resume).count() and o["pipeline"]["p95_ms"] > 0

    def test_deactivate(self, admin, user):
        assert user.post(f"/api/admin/users/{user.id}/deactivate").status_code == 403
        assert admin.post(f"/api/admin/users/{user.id}/deactivate").json()["is_active"] is False
        assert user.get("/api/auth/me").status_code == 401
        assert admin.post(f"/api/admin/users/{admin.id}/deactivate").status_code == 409
        assert admin.get("/api/admin/users", params={"q": user.email}).json()["total"] == 1
