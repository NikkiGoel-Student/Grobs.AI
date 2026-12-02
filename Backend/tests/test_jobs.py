import httpx
import pytest

from app.models import Job, JobApplication, JobSourceRun, SavedJob
from app.modules.jobs import service, sources, tasks

D = "We need Python, SQL, Docker and Kubernetes. " * 4


def row(**kw):
    return {"title": "Data Engineer", "company": "Acme", "location": "Pune", "job_link": "https://jobs.example/1", "description": D, "posted_date": "2026-11-01", "source": "Test",
            "job_type": "Full-time", "salary_range": "", "remote": False, **kw}


@pytest.fixture(autouse=True)
def clean(db):
    db.query(JobApplication).delete()
    db.query(SavedJob).delete()
    db.query(Job).delete()
    db.query(JobSourceRun).delete()
    db.commit()


class TestStore:
    def test_insert_refresh_and_dedupe(self, db):
        assert tasks.store(db, [row(), row(job_link="https://other.example/9")]) == 1
        assert tasks.store(db, [row(description=D + "Airflow")]) == 0
        job = db.query(Job).one()
        assert "Airflow" in job.skills_required and job.is_active

    @pytest.mark.parametrize("bad", [{"title": ""}, {"job_link": "javascript:alert(1)"}, {"description": "short"}])
    def test_unusable_listings_are_skipped(self, db, bad):
        assert tasks.store(db, [row(**bad)]) == 0

    def test_stale_jobs_expire_and_return(self, db):
        from datetime import datetime, timedelta
        tasks.store(db, [row()])
        db.query(Job).update({"last_seen_at": datetime.utcnow() - timedelta(days=4)})
        db.commit()
        assert tasks.expire() == 1
        assert service.search(db, "data")["total"] == 0
        tasks.store(db, [row()])
        assert service.search(db, "data")["total"] == 1


class TestSources:
    def client(self, handler):
        return httpx.Client(transport=httpx.MockTransport(handler))

    def test_failure_is_an_error_not_an_empty_list(self):
        with pytest.raises(sources.SourceError, match="HTTP 500"):
            sources.greenhouse(self.client(lambda r: httpx.Response(500)), "x", "X")
        with pytest.raises(sources.SourceError, match="not JSON"):
            sources.lever(self.client(lambda r: httpx.Response(200, text="<html>")), "x", "X")

    def test_greenhouse_shape(self):
        body = {"jobs": [{"title": "Dev", "location": {"name": "Remote - India"}, "absolute_url": "https://g/1", "content": "&lt;p&gt;Use &lt;b&gt;Python&lt;/b&gt;&lt;/p&gt;", "updated_at": "2026-10-02T10:00:00Z"}]}
        job, = sources.greenhouse(self.client(lambda r: httpx.Response(200, json=body)), "x", "X Corp")
        assert job["description"] == "Use Python" and job["posted_date"] == "2026-10-02" and job["remote"] and job["company"] == "X Corp"

    def test_one_failing_source_does_not_stop_the_run(self, db, monkeypatch):
        def bad(c):
            raise sources.SourceError("answered HTTP 404")
        monkeypatch.setattr(sources, "configured", lambda: iter([("bad", bad), ("good", lambda c: [row()])]))
        out = tasks.ingest()
        assert out["failed"] == 1 and out["added"] == 1
        assert {r.source: r.status for r in db.query(JobSourceRun)} == {"bad": "failed", "good": "ok"}


class TestSearch:
    @pytest.fixture(autouse=True)
    def jobs(self, db):
        tasks.store(db, [row(), row(title="Nurse", company="City Hospital", location="London", job_link="https://j/2", description="Patient care and triage. " * 8),
                         row(title="Frontend Developer", company="Pixel 100%", location="Remote", remote=True, job_link="https://j/3", description="React and TypeScript. " * 8, posted_date="2026-11-20")])

    @pytest.mark.parametrize("params,titles", [
        ({"q": "nurse"}, ["Nurse"]), ({"q": "kubernetes"}, ["Data Engineer"]), ({"location": "london"}, ["Nurse"]), ({"remote": True}, ["Frontend Developer"]),
        ({"company": "100%"}, ["Frontend Developer"]), ({"location": "_____"}, []), ({"q": "astronaut"}, []), ({"q": "'; drop table jobs; --"}, []),
        ({}, ["Frontend Developer", "Data Engineer", "Nurse"])])
    def test_filters(self, user, params, titles):
        out = user.get("/api/jobs/search", params=params).json()
        assert sorted(j["title"] for j in out["jobs"]) == sorted(titles) and out["total"] == len(titles)

    def test_save_apply_track(self, user):
        job = user.get("/api/jobs/search", params={"q": "nurse"}).json()["jobs"][0]
        assert user.post(f"/api/jobs/{job['id']}/save").status_code == 201
        user.post(f"/api/jobs/{job['id']}/save")
        assert [s["job"]["id"] for s in user.get("/api/jobs/saved").json()] == [job["id"]]
        assert user.get(f"/api/jobs/{job['id']}").json()["saved"] is True
        body = {"job_id": job["id"], "job_title": job["title"], "company": job["company"]}
        assert user.post("/api/applications", json=body).status_code == 201
        assert user.post("/api/applications", json=body).status_code == 409
        assert user.delete(f"/api/jobs/{job['id']}/save").json() == {"saved": False}

    def test_recommendations_show_reasons(self, user):
        out = user.get("/api/jobs/recommendations", params={"resume_id": user.upload("g16.pdf")["id"]}).json()
        assert out["status"] == "degraded" and out["reason"]        # no vectors in unit tests: said, not hidden
        top = out["jobs"][0]
        assert top["title"] == "Data Engineer" and top["reasons"] and "SQL" in top["matched"] and "Kubernetes" in top["missing"]
        assert "Nurse" not in [j["title"] for j in out["jobs"]]

    def test_vector_ranking(self, db):
        from app.models import Resume, User
        jobs = {j.title: j for j in db.query(Job)}
        for t, v in (("Data Engineer", [1.0] + [0.0] * 383), ("Nurse", [0.0, 1.0] + [0.0] * 382)):
            jobs[t].vector = v
        db.commit()
        from app.modules.resumes import service as rs
        from app.modules.resumes.schema import ResumeDocument
        u = User(email="vec@example.com", hashed_password="x")
        db.add(u)
        db.commit()
        r = rs.create_from_document(db, u, ResumeDocument.model_validate({"skills": [{"name": "SQL"}, {"name": "Python"}]}), "t", None)
        rs.set_embedding(db, r, [1.0] + [0.0] * 383, "test")
        db.commit()
        out = service.recommend(db, db.get(Resume, r.id))
        assert out["status"] == "ok" and out["jobs"][0]["title"] == "Data Engineer"


class TestApplications:
    def test_crud_and_validation(self, user, other):
        a = user.post("/api/applications", json={"job_title": "Dev", "company": "X", "follow_up_date": "2026-12-01"}).json()
        assert a["status"] == "applied" and a["applied_date"]
        assert user.put(f"/api/applications/{a['id']}", json={"status": "interview", "follow_up_date": None}).json()["follow_up_date"] is None
        assert user.put(f"/api/applications/{a['id']}", json={"status": "nonsense"}).status_code == 422
        assert user.post("/api/applications", json={"job_title": "", "company": "X"}).status_code == 422
        assert user.post("/api/applications", json={"job_title": "D", "company": "X", "follow_up_date": "soon"}).status_code == 422
        for m, kw in (("get", {}), ("put", {"json": {}}), ("delete", {})):
            assert getattr(other, m)(f"/api/applications/{a['id']}", **kw).status_code == 404
        assert [x["id"] for x in user.get("/api/applications?status=interview").json()] == [a["id"]]
        assert user.delete(f"/api/applications/{a['id']}").status_code == 200

    def test_deleting_a_resume_keeps_the_application(self, user):
        rid = user.upload()["id"]
        a = user.post("/api/applications", json={"job_title": "Dev", "company": "X", "resume_id": rid}).json()
        assert user.delete(f"/api/resumes/{rid}").status_code == 200
        assert user.get(f"/api/applications/{a['id']}").json()["resume_id"] is None
