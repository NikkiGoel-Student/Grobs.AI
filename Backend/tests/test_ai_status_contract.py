"""
AI status contract (ROADMAP F0.4, D-007, D-013).

With no AI provider configured (the test environment has no keys), every AI feature must say so
explicitly: no placeholder replies, no invented scores, no rule-based output presented as AI.
"""
import pytest

from app.ai import (
    AIFailedError, AIStatus, AIUnavailableError, UNAVAILABLE_REASON, available, unavailable_payload,
)
from app.services.llm_service import llm_service


def test_no_provider_configured_in_tests():
    assert llm_service.has_provider() is False
    assert available() is False


def test_local_is_not_a_provider():
    """The old 'local' provider answered with placeholder text; it must never count as available."""
    assert llm_service._is_provider_available("local") is False


def test_generate_text_raises_unavailable():
    with pytest.raises(AIUnavailableError):
        llm_service.generate_text("Give me career advice")


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_generate_text_async_raises_unavailable(anyio_backend):
    with pytest.raises(AIUnavailableError):
        await llm_service.generate_text_async("Give me career advice")


def test_structured_output_has_no_disguised_heuristic():
    """Resume prompts used to get a rule-based parse returned as if it were an LLM result."""
    with pytest.raises(AIUnavailableError):
        llm_service.generate_structured_output(
            "RESUME TEXT:\nJane Doe\njane@example.com", schema={"type": "object"}
        )


def test_streaming_raises_unavailable():
    with pytest.raises(AIUnavailableError):
        list(llm_service.stream_response("hello"))


def test_payload_shape():
    body = unavailable_payload(AIUnavailableError(), "career_chat", reply=None)
    assert body == {"status": "unavailable", "reason": UNAVAILABLE_REASON,
                    "feature": "career_chat", "reply": None}
    assert unavailable_payload(AIFailedError(), "x")["status"] == AIStatus.FAILED.value


def test_career_chat_reports_unavailable(client, auth_headers):
    res = client.post("/api/interview/ai-chat",
                      json={"messages": [{"role": "user", "content": "How do I improve my resume?"}]},
                      headers=auth_headers)
    assert res.status_code == 503
    body = res.json()
    assert body["status"] == "unavailable"
    assert body["feature"] == "career_chat"
    assert body["reply"] is None


def test_answer_feedback_reports_unavailable_and_stores_no_score(client, auth_headers):
    session = client.post("/api/interview/sessions", json={
        "job_title": "Software Engineer", "company": "TestCorp",
        "interview_type": "behavioral", "difficulty": "medium",
    }, headers=auth_headers).json()
    questions = client.get(f"/api/interview/sessions/{session['id']}/questions", headers=auth_headers).json()
    question_id = questions[0]["id"]
    client.post(f"/api/interview/sessions/{session['id']}/answer",
                json={"question_id": question_id, "answer_text": "I led a migration to Postgres."},
                headers=auth_headers)

    res = client.post(f"/api/interview/sessions/{session['id']}/feedback/{question_id}", headers=auth_headers)
    assert res.status_code == 503
    assert res.json()["status"] == "unavailable"

    # Nothing was invented and stored for this answer
    from tests.conftest import TestingSessionLocal
    from app.models import InterviewAnswer
    db = TestingSessionLocal()
    try:
        answer = db.query(InterviewAnswer).filter(InterviewAnswer.question_id == question_id).first()
        assert answer is not None
        assert answer.score is None
        assert not answer.feedback
    finally:
        db.close()


def test_job_specific_questions_report_status():
    """Curated questions still work; the AI-tailored part says it is unavailable."""
    from types import SimpleNamespace
    from app.services.ai_services.interview_ai import generate_interview_questions

    resume = SimpleNamespace(id=1, title="Backend Developer", target_role="Backend Developer",
                             full_name="Jane", skills=[], experience=[], projects=[],
                             parsed_data=None, summary="")
    result = generate_interview_questions(resume, job_description="Python and Django role")
    assert result["interview_structure"]["behavioral_questions"]  # curated pool still works
    assert result["interview_structure"]["job_specific_questions"] == []
    assert result["job_specific_status"]["status"] == "unavailable"

    no_jd = generate_interview_questions(resume, job_description="")
    assert no_jd["job_specific_status"]["status"] == "not_requested"


def test_rule_based_optimizer_output_is_labelled():
    from app.services.resume_service.optimizer import _rule_based
    out = _rule_based({"optimized_resume": {}}, {"status": "unavailable", "reason": UNAVAILABLE_REASON})
    assert out["engine"] == "rule_based"
    assert out["ai_status"]["status"] == "unavailable"


def test_ensemble_parser_reports_heuristic_method():
    """Without AI the parse result must be reported as heuristic, not 'ensemble'."""
    from app.services.resume_service.parser import EnsembleParser
    result = EnsembleParser(use_llm=True).parse_resume(
        "Jane Doe\njane@example.com\n\nSKILLS\nPython, SQL\n"
    )
    assert result.parsing_method == "heuristic"
