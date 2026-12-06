"""Q7.2: with AI off, every AI route answers "unavailable" at once and never imports the SDK on the request path."""
import sys
import time

import pytest

import app.ai


@pytest.fixture
def no_sdk(monkeypatch):
    """Importing the gateway (and so the SDK, ~11 s cold) fails loudly instead of happening."""
    monkeypatch.delattr(app.ai, "client", raising=False)
    monkeypatch.setitem(sys.modules, "app.ai.client", None)
    monkeypatch.setitem(sys.modules, "anthropic", None)


def _routes(user):
    rid = user.upload()["id"]
    bullet = user.get(f"/api/resumes/{rid}").json()["document"]["work"][0]["bullets"][:1]
    s = user.post("/api/interview/sessions", json={"job_title": "Data Analyst", "question_count": 1}).json()
    base = f"/api/interview/sessions/{s['id']}"
    a = user.post(f"{base}/questions/{s['questions'][0]['id']}/answers", json={"answer_text": "I joined two tables"}).json()["attempts"][0]
    return {
        "bullet_rewrite": lambda: user.post(f"/api/resumes/{rid}/rewrite", json={"bullets": bullet}),
        "interview_feedback": lambda: user.post(f"{base}/answers/{a['id']}/ai-feedback"),
        "career_chat": lambda: user.post("/api/ai/chat", json={"messages": [{"role": "user", "content": "hi"}]}),
    }


def test_ai_routes_answer_unavailable_without_importing_the_sdk(user, no_sdk):
    assert not app.ai.available()
    for feature, call in _routes(user).items():
        started = time.perf_counter()
        r = call()
        took = time.perf_counter() - started
        assert r.status_code == 503, (feature, r.status_code, r.text[:200])
        assert r.json()["status"] == "unavailable" and r.json()["feature"] == feature
        assert took < 0.5, (feature, took)


def test_the_gateway_checks_availability_before_importing():
    with pytest.raises(app.ai.AIUnavailableError):
        app.ai.gateway()


def test_api_start_warms_the_embedding_model(monkeypatch):
    # Q7.13: the first job match waited 4 s for the model to load inside the request
    from fastapi.testclient import TestClient

    from app.ai import embeddings
    from app.main import app as api
    started = []
    monkeypatch.setattr(embeddings, "warm_in_background", lambda: started.append(True))
    with TestClient(api):
        pass
    assert started == [True]


def test_warm_up_reports_when_the_model_is_off(monkeypatch):
    from app.ai import embeddings
    from app.core.config import settings
    monkeypatch.setattr(settings, "EMBEDDING_IN_TESTS", False)
    assert embeddings.warm() is False
