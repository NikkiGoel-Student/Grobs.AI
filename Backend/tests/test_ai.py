"""AI status contract and gateway. The provider is replaced at the network edge only."""
import json

import pytest

from app.ai import AIFailedError, AIUnavailableError, available
from app.core.config import settings
from app.modules.resumes.ai_assist import invented

httpx2 = pytest.importorskip("httpx2")


def message(text, stop="end_turn"):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": settings.AI_MODEL, "stop_reason": stop, "stop_sequence": None,
            "content": [{"type": "text", "text": text}] if text is not None else [], "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}


@pytest.fixture
def provider(monkeypatch):
    import anthropic
    from app.ai import client
    calls = []

    def use(status, body):
        def handler(request):
            calls.append(json.loads(request.content))
            return httpx2.Response(status, json=body)
        fake = anthropic.AsyncAnthropic(api_key="test", max_retries=0, http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)))
        monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test")
        monkeypatch.setattr(client, "_client", lambda: fake)
        return calls
    return use


GOOD = {"score": 71, "feedback": "Clear situation and a concrete result, but the action is thin.", "strengths": ["Result with a number"], "improvements": ["Say what you did"]}


def ask(user):
    s = user.post("/api/interview/sessions", json={"job_title": "Dev", "question_count": 1}).json()
    base = f"/api/interview/sessions/{s['id']}"
    a = user.post(f"{base}/questions/{s['questions'][0]['id']}/answers", json={"answer_text": "I fixed 3 bugs"}).json()["attempts"][0]
    return lambda: user.post(f"{base}/answers/{a['id']}/ai-feedback")


def test_unavailable_without_key(user):
    assert not available()
    assert user.get("/api/ai/status").json()["status"] == "unavailable"
    r = user.post("/api/ai/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 503 and r.json()["status"] == "unavailable" and r.json()["reply"] is None
    rid = user.upload()["id"]
    b = user.get(f"/api/resumes/{rid}").json()["document"]["work"][0]["bullets"][:1]
    assert user.post(f"/api/resumes/{rid}/rewrite", json={"bullets": b}).json()["status"] == "unavailable"


def test_feedback_ok(user, provider):
    calls = provider(200, message(json.dumps(GOOD)))
    r = ask(user)()
    assert r.status_code == 200 and r.json()["answer"]["ai_feedback"]["score"] == 71
    assert calls[0]["model"] == settings.AI_MODEL and "I fixed 3 bugs" in json.dumps(calls[0]["messages"])


@pytest.mark.parametrize("status,body", [
    (500, {"type": "error", "error": {"type": "api_error", "message": "x"}}), (429, {"type": "error", "error": {"type": "rate_limit_error", "message": "x"}}),
    (200, message("not json")), (200, message(json.dumps({**GOOD, "score": 400}))), (200, message(json.dumps({**GOOD, "feedback": ""}))), (200, message("{}")),
    (200, message(None, "refusal")), (200, message(json.dumps(GOOD), "max_tokens"))])
def test_bad_results_are_failures_and_store_nothing(user, provider, db, status, body):
    provider(status, body)
    call = ask(user)
    r = call()
    assert r.status_code == 503 and r.json()["status"] in ("failed", "unavailable") and r.json()["reason"]
    from app.models import InterviewAnswer
    row = db.query(InterviewAnswer).order_by(InterviewAnswer.id.desc()).first()
    assert row.score is None and row.feedback is None


def test_bad_credentials_mean_unavailable(user, provider):
    provider(401, {"type": "error", "error": {"type": "authentication_error", "message": "x"}})
    assert ask(user)().json()["status"] == "unavailable"


@pytest.mark.parametrize("rewrite,flags", [
    ("Built a sales dashboard used by 40 managers.", []), ("Built a sales dashboard used by 45 managers.", ["45"]),
    ("Built a sales dashboard in Tableau used by 40 managers.", ["Tableau"]), ("Built a dashboard for Contoso used by 40 managers.", ["Contoso"])])
def test_invention_check(rewrite, flags):
    assert [f.rstrip(".") for f in invented("Was responsible for building a sales dashboard used by 40 managers", rewrite)] == flags


def test_rewrite_flags_inventions(user, provider):
    rid = user.upload()["id"]
    b = user.get(f"/api/resumes/{rid}").json()["document"]["work"][0]["bullets"][0]
    provider(200, message(json.dumps({"rewrites": [b.replace("40", "90")]})))
    out = user.post(f"/api/resumes/{rid}/rewrite", json={"bullets": [b]}).json()["rewrites"][0]
    assert out["flags"] == ["90"] and out["safe"] is False
    assert user.post(f"/api/resumes/{rid}/rewrite", json={"bullets": ["text that is not mine"]}).status_code == 422


def test_only_the_gateway_imports_the_sdk():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "app"
    users = [p.relative_to(root).as_posix() for p in root.rglob("*.py") if any(l.startswith(("import anthropic", "from anthropic")) for l in p.read_text(encoding="utf-8").splitlines())]
    assert users == ["ai/client.py"]
    for p in root.rglob("*.py"):
        s = p.read_text(encoding="utf-8")
        assert "import openai" not in s and "google.generativeai" not in s and "sentence_transformers" not in s, p


def test_no_random_numbers_outside_question_choice():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "app"
    assert [p.name for p in root.rglob("*.py") if "random." in p.read_text(encoding="utf-8") and p.parent.name != "interview"] == []
