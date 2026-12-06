import random

import pytest

from app.models import InterviewAnswer
from app.modules.interview import service


class TestBank:
    def test_size_and_shape(self):
        bank = service.bank()
        assert len(bank) >= 290 and len({q["id"] for q in bank}) == len(bank) and len({q["question"] for q in bank}) == len(bank)
        for q in bank:
            assert q["type"] in service.CHECKLISTS and len(q["outline"]) >= 3 and q["tips"], q["id"]
            assert not q.get("role") or q["role"] in service.ROLES, q["id"]

    @pytest.mark.parametrize("role", list(service.ROLES))
    def test_every_role_has_questions(self, role):
        assert sum(q.get("role") == role for q in service.bank()) >= 6

    def test_selection_uses_skills_and_role(self):
        qs = service.select("Data Engineer", ["technical"], "mid", {"SQL", "Airflow"}, 6, rng=random.Random(1))
        assert any("SQL" in q["why"] for q in qs) and all(q.get("role") in (None, "data", "software") or set(q["skills"]) & {"SQL", "Airflow"} for q in qs)
        nurse = service.select("Nurse", ["technical"], "mid", set(), 5, rng=random.Random(1))
        assert nurse and all(q.get("role") in (None, "healthcare") for q in nurse)

    @pytest.mark.parametrize("title, role, skills", [
        ("Data Analyst", "data", {"SQL", "Python", "Java", "JavaScript", "React"}),
        ("Software Engineer", "software", {"SQL", "Statistics", "A/B Testing", "Pandas"}),
        ("Marketing Manager", "marketing", {"Python", "JavaScript", "SQL"}),
        ("Staff Nurse", "healthcare", {"Excel", "Java"}),
    ])
    def test_questions_of_the_target_role_beat_skill_matches_of_other_roles(self, title, role, skills):
        # Q7.1: a "Data Analyst" with Java on the resume was asked Java and JavaScript questions
        for seed in range(20):
            qs = service.select(title, ["technical"], "junior", skills, 5, rng=random.Random(seed))
            assert len(qs) == 5
            off = [q["question"] for q in qs if q.get("role") not in (None, role)]
            assert not off, (seed, off)

    def test_other_roles_fill_in_only_when_the_role_runs_out(self):
        own = sum(q.get("role") == "healthcare" and q["type"] == "technical" for q in service.bank())
        qs = service.select("Staff Nurse", ["technical"], "", {"Java", "SQL"}, own + 10, rng=random.Random(3))
        roles = [q.get("role") for q in qs]
        assert roles.count("healthcare") == own
        first_other = next(i for i, r in enumerate(roles) if r not in (None, "healthcare"))
        assert all(r in (None, "healthcare") for r in roles[:first_other])

    def test_data_analyst_gets_data_questions(self):
        qs = service.select("Data Analyst", ["technical"], "junior", {"SQL", "Java", "JavaScript"}, 4, rng=random.Random(0))
        assert sum(q.get("role") == "data" for q in qs) >= 3
        assert any("SQL" in q["why"] for q in qs)

    def test_coverage_reads_the_answer(self):
        out = service.coverage("I indexed the slow query and measured latency before and after, it fell by 40%", ["Measure the query first", "Add an index", "Explain replication"])
        assert [p["touched"] for p in out["points"]] == [True, True, False] and out["has_number"]
        assert service.coverage("", ["x point here"])["touched"] == 0


def start(user, **kw):
    r = user.post("/api/interview/sessions", json={"job_title": "Backend Developer", "question_count": 3, **kw})
    assert r.status_code == 201, r.text
    return r.json()


class TestSession:
    def test_full_practice(self, user):
        s = start(user)
        q = s["questions"][0]
        assert len(s["questions"]) == 3 and q["outline"] is None and q["why"]
        base = f"/api/interview/sessions/{s['id']}"
        a = user.post(f"{base}/questions/{q['id']}/answers", json={"answer_text": "I led 3 people", "time_taken_seconds": 30}).json()
        assert a["outline"] and a["attempts"][0]["coverage"]["kind"] == "self_review" and a["attempts"][0]["ai_feedback"] is None
        key = a["checklist"][0]["key"]
        rev = user.put(f"{base}/answers/{a['attempts'][0]['id']}/review", json={"checked": [key, "hack"], "note": "ok"}).json()
        assert rev["attempts"][0]["review"]["checked"] == [key]
        user.post(f"{base}/questions/{q['id']}/answers", json={"answer_text": "Second try with more detail"})
        again = user.get(base).json()          # continue where you left off
        assert again["answered"] == 1 and len(again["questions"][0]["attempts"]) == 2 and again["status"] == "in_progress"
        done = user.post(f"{base}/complete").json()
        assert done["status"] == "completed" and done["answered"] == 1 and "score" not in done
        assert user.get("/api/interview/sessions").json()[0]["id"] == s["id"]
        assert user.delete(base).status_code == 200 and user.get(base).status_code == 404

    def test_empty_answers_are_refused(self, user):
        s = start(user)
        for text in ("", "   "):
            assert user.post(f"/api/interview/sessions/{s['id']}/questions/{s['questions'][0]['id']}/answers", json={"answer_text": text}).status_code == 422

    def test_sessions_do_not_repeat_questions(self, user):
        a, b = start(user), start(user)
        assert not {q["question"] for q in a["questions"]} & {q["question"] for q in b["questions"]}

    def test_ai_feedback_without_a_key_is_unavailable_and_stores_nothing(self, user, db):
        s = start(user)
        a = user.post(f"/api/interview/sessions/{s['id']}/questions/{s['questions'][0]['id']}/answers", json={"answer_text": "hello there"}).json()["attempts"][0]
        r = user.post(f"/api/interview/sessions/{s['id']}/answers/{a['id']}/ai-feedback")
        assert r.status_code == 503 and r.json()["status"] == "unavailable"
        row = db.get(InterviewAnswer, a["id"])
        assert row.score is None and row.feedback is None

    def test_other_users_sessions_are_hidden(self, user, other):
        from app.main import app
        s = start(user)
        for path, methods in app.openapi()["paths"].items():
            if "{session_id}" in path:
                for m in methods:
                    url = path.format(session_id=s["id"], question_id=s["questions"][0]["id"], answer_id=1)
                    kw = {} if m in ("get", "delete") else {"json": {"answer_text": "x", "checked": []}}
                    assert getattr(other, m)(url, **kw).status_code == 404, path

    def test_resume_of_another_user_is_refused(self, user, other):
        assert other.post("/api/interview/sessions", json={"resume_id": user.upload()["id"]}).status_code == 404

    def test_questions_endpoint(self, user):
        out = user.get("/api/interview/questions", params={"role": "Nurse", "count": 5}).json()
        assert out["source"] == "question_bank" and len(out["questions"]) == 5
