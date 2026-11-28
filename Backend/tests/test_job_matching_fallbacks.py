"""Job matching with pipeline-parsed resumes (skills in parsed_data) on SQLite."""
import asyncio
import json
import uuid

from app.models import Job, Resume, User
from app.services.hybrid_search import HybridSearchService
from app.services.job_service.job_matcher import JobMatcher, resume_skill_names
from tests.conftest import TestingSessionLocal


def _seed(db):
    tag = uuid.uuid4().hex[:8]
    user = User(email=f"match_{tag}@example.com", hashed_password="x", is_active=True)
    db.add(user)
    db.flush()
    python_job = Job(title=f"Python Backend Engineer {tag}", company="Initech",
                     description="FastAPI and PostgreSQL services", skills_required=["Python", "FastAPI", "PostgreSQL"],
                     job_link=f"https://example.com/{tag}/1")
    design_job = Job(title=f"Graphic Designer {tag}", company="Globex",
                     description="Branding and illustration", skills_required=["Photoshop", "Illustrator"],
                     job_link=f"https://example.com/{tag}/2")
    db.add_all([python_job, design_job])
    resume = Resume(user_id=user.id, title="upload.pdf", parsed_data=json.dumps({
        "skills": [{"name": "Python"}, {"name": "FastAPI"}, "PostgreSQL"],
        "summary": "Backend engineer",
    }))
    db.add(resume)
    db.commit()
    return user, resume, python_job, design_job


def test_skill_names_fall_back_to_parsed_data():
    db = TestingSessionLocal()
    try:
        _, resume, _, _ = _seed(db)
        assert resume_skill_names(resume) == ["Python", "FastAPI", "PostgreSQL"]
    finally:
        db.close()


def test_keyword_search_works_on_sqlite():
    db = TestingSessionLocal()
    try:
        _, _, python_job, design_job = _seed(db)
        ids = [r["id"] for r in HybridSearchService(db)._get_bm25_results("Python FastAPI", 50)]
        assert python_job.id in ids
        assert design_job.id not in ids
    finally:
        db.close()


def test_resume_matches_relevant_job_with_skill_overlap_score():
    db = TestingSessionLocal()
    try:
        user, resume, python_job, _ = _seed(db)
        matches = asyncio.run(JobMatcher(db).match_resume_to_jobs(resume.id, user.id, limit=50))
        by_id = {m["job"].id: m for m in matches}
        assert python_job.id in by_id
        assert by_id[python_job.id]["match_score"] == 100
    finally:
        db.close()
