import io

import pytest

from app.models import Notification, Resume, ResumeCorrection, ResumeVersion
from app.modules.resumes import tasks


def doc(user, rid):
    return user.get(f"/api/resumes/{rid}").json()["document"]


class TestUpload:
    def test_upload_runs_to_completed_and_is_readable(self, user, db):
        r = user.upload()
        assert r["stage"] == "completed" and r["ats_score"] > 0 and r["processing_ms"] < 5000
        d = doc(user, r["id"])
        assert d["basics"]["name"] == "Aarav Mehta" and [w["company"] for w in d["work"]] == ["Nimbus Retail Pvt Ltd", "Orbit Analytics"]
        assert d["source"] == "rule_based"
        assert db.query(Notification).filter_by(user_id=user.id, title="Resume ready").count() == 1

    def test_missing_text_matching_is_reported_not_hidden(self, user):
        assert "Text matching is not available" in user.upload()["warning"]

    @pytest.mark.parametrize("name", ["g05.docx", "g03.pdf", "w01.pdf"])
    def test_other_formats(self, user, name):
        assert user.upload(name)["stage"] == "completed"

    def test_unreadable_file_ends_failed_with_a_reason_and_can_be_retried(self, user, db, monkeypatch):
        monkeypatch.setattr("shutil.which", lambda n: None)
        r = user.upload("g15.pdf")
        assert r["stage"] == "failed" and "scanned image" in r["stage_error"]
        assert user.get(f"/api/resumes/{r['id']}/score").status_code == 409
        assert user.post(f"/api/resumes/{r['id']}/retry").json()["stage"] == "failed"
        assert db.query(Notification).filter_by(user_id=user.id, type="error").count() >= 1

    def test_crash_in_a_step_ends_failed(self, user, monkeypatch):
        def boom(*a):
            raise RuntimeError("secret detail")
        monkeypatch.setattr(tasks, "parse", boom)
        r = user.upload()
        assert r["stage"] == "failed" and r["stage_error"] == tasks.UNEXPECTED

    def test_stuck_run_is_swept(self, user, db):
        from datetime import datetime, timedelta
        r = user.upload()
        db.query(Resume).filter_by(id=r["id"]).update({"stage": "parsing", "updated_at": datetime.utcnow() - timedelta(minutes=10)})
        db.commit()
        assert tasks.sweep_stuck() >= 1
        assert user.get(f"/api/resumes/{r['id']}").json()["stage"] == "failed"

    @pytest.mark.parametrize("name,data,code", [("a.exe", b"MZ", 415), ("a.pdf", b"<html>", 415), ("a.pdf", b"", 400), ("a.docx", b"PK\x03\x04junk", 415)])
    def test_bad_files_are_refused(self, user, name, data, code):
        assert user.post("/api/resumes/upload", files={"file": (name, io.BytesIO(data), "application/pdf")}).status_code == code

    def test_zip_bomb_docx_is_refused(self, user, monkeypatch):
        import zipfile
        from app.modules.resumes import router
        monkeypatch.setattr(router, "MAX_UNZIPPED", 1000)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", "0" * 5000)
        assert user.post("/api/resumes/upload", files={"file": ("a.docx", buf.getvalue(), "x")}).status_code == 413

    def test_skills_are_kept_for_two_users_with_the_same_skill(self, user, other):
        a, b = user.upload(), other.upload()
        assert doc(user, a["id"])["skills"] == doc(other, b["id"])["skills"] != []


class TestPrivacy:
    def test_no_plaintext_personal_data_in_any_column(self, user, db):
        from sqlalchemy import text
        r = user.upload()
        user.put(f"/api/resumes/{r['id']}", json={"document": doc(user, r["id"])})
        for table in ("resumes", "resume_versions", "resume_corrections", "resume_embeddings"):
            for row in db.execute(text(f"SELECT t::text FROM {table} t")):
                assert "aarav" not in row[0].lower().replace("aaravm.pdf", "") and "98201" not in row[0]

    def test_delete_removes_file_and_rows(self, user, db):
        import os
        from app.integrations.cloud_storage import cloud_storage_service as s
        r = user.upload()
        path = s.provider._get_file_path(db.get(Resume, r["id"]).file_path)
        assert os.path.exists(path)
        assert user.delete(f"/api/resumes/{r['id']}").status_code == 200
        assert not os.path.exists(path) and db.query(ResumeVersion).filter_by(resume_id=r["id"]).count() == 0

    def test_two_uploads_in_the_same_second_do_not_share_a_file(self, user, db):
        a, b = user.upload(), user.upload()
        assert db.get(Resume, a["id"]).file_path != db.get(Resume, b["id"]).file_path


class TestEdit:
    def test_edit_saves_scores_and_versions(self, user):
        r = user.upload()
        d = doc(user, r["id"])
        d["work"] = []
        out = user.put(f"/api/resumes/{r['id']}", json={"document": d, "title": "New title"}).json()
        assert out["title"] == "New title" and out["document"]["work"] == [] and out["ats_score"] < r["ats_score"]
        assert out["ats_score"] == user.get(f"/api/resumes/{r['id']}/score").json()["score"]
        versions = user.get(f"/api/resumes/{r['id']}/versions").json()
        assert [v["number"] for v in versions] == [2, 1]
        back = user.post(f"/api/resumes/{r['id']}/versions/{versions[1]['id']}/restore").json()
        assert len(back["document"]["work"]) == 2

    def test_confirm_clears_confidence_and_keeps_the_correction(self, user, db):
        r = user.upload()
        d = doc(user, r["id"])
        assert d["confidence"]
        d["basics"]["headline"] = "Lead Analyst"
        out = user.post(f"/api/resumes/{r['id']}/confirm", json={"document": d, "share_consent": False}).json()
        assert out["confirmed"] and out["document"]["confidence"] == {}
        c = db.query(ResumeCorrection).filter_by(resume_id=r["id"]).one()
        assert c.share_consent is False and "Lead" not in c.confirmed
        assert user.post(f"/api/resumes/{r['id']}/retry").status_code == 409

    def test_client_cannot_raise_confidence(self, user):
        r = user.upload()
        d = doc(user, r["id"])
        d["confidence"] = {"basics.name": 1.0, "made.up": 1.0}
        assert user.put(f"/api/resumes/{r['id']}", json={"document": d}).json()["document"]["confidence"] == {}

    def test_create_from_scratch(self, user):
        r = user.post("/api/resumes", json={"title": "Mine", "document": {"basics": {"name": "Jo"}, "skills": [{"name": "SQL"}]}})
        assert r.status_code == 201 and r.json()["stage"] == "completed" and r.json()["document"]["skills"][0]["name"] == "SQL"

    @pytest.mark.parametrize("bad", [{"work": [{"start": "March"}]}, {"basics": {"links": [{"url": "javascript:alert(1)"}]}}, {"skills": [{"name": ""}]},
                                     {"projects": [{"url": "data:text/html,x"}]}])
    def test_invalid_documents_are_refused(self, user, bad):
        assert user.post("/api/resumes", json={"document": bad}).status_code == 422

    def test_bulk_delete(self, user):
        ids = [user.upload()["id"] for _ in range(2)]
        assert user.post("/api/resumes/bulk-delete", json={"ids": ids + [999999]}).json() == {"deleted": 2, "failed": 1}


class TestRender:
    def test_html_shows_everything_and_escapes(self, user):
        r = user.upload()
        d = doc(user, r["id"])
        d["basics"]["summary"] = "<script>alert(1)</script>"
        user.put(f"/api/resumes/{r['id']}", json={"document": d})
        res = user.get(f"/api/resumes/{r['id']}/render")
        assert "<script>" not in res.text and "&lt;script&gt;" in res.text and "sandbox" in res.headers["content-security-policy"]
        for value in ("Aarav Mehta", "Orbit Analytics", "Power BI", "8.4 CGPA", "Churn Explorer"):
            assert value in res.text

    @pytest.mark.parametrize("template", ["classic", "modern", "compact"])
    def test_templates(self, user, template):
        assert user.get(f"/api/resumes/{user.upload()['id']}/render?template={template}").status_code == 200

    def test_unknown_template(self, user):
        assert user.get(f"/api/resumes/{user.upload()['id']}/render?template=../x").status_code == 422

    def test_pdf_is_503_without_an_engine(self, user, monkeypatch):
        from app.modules.resumes import render
        monkeypatch.setattr(render, "_weasyprint", lambda: None)
        assert user.get(f"/api/resumes/{user.upload()['id']}/download.pdf").status_code == 503

    def test_pdf_is_rendered_from_the_preview_html(self, user, monkeypatch):
        from app.modules.resumes import render
        seen = []
        monkeypatch.setattr(render, "to_pdf", lambda html: seen.append(html) or b"%PDF-1.7")
        rid = user.upload()["id"]
        res = user.get(f"/api/resumes/{rid}/download.pdf")
        assert res.content == b"%PDF-1.7" and "Aarav_Mehta.pdf" in res.headers["content-disposition"]
        assert seen == [user.get(f"/api/resumes/{rid}/render").text]

    def test_original_file(self, user):
        res = user.get(f"/api/resumes/{user.upload()['id']}/file")
        assert res.content.startswith(b"%PDF") and res.headers["content-type"] == "application/pdf"


JD = """We are hiring a Data Analyst. Requirements: strong Python, SQL and Power BI, experience with dbt and Snowflake.
Nice to have: Airflow. Good communication skills."""


class TestMatchAndTailor:
    def test_match_lists_matched_and_missing(self, user):
        out = user.post(f"/api/resumes/{user.upload()['id']}/match", json={"job_description": JD}).json()
        assert {m["name"] for m in out["matched"]} >= {"Python", "SQL", "Power BI"}
        assert {m["name"] for m in out["missing"]} >= {"dbt", "Snowflake"}
        assert next(m for m in out["missing"] if m["name"] == "Airflow")["required"] is False
        assert out["status"] == "ok" and 0 < out["score"] < 100

    def test_match_creates_no_resume(self, user):
        rid = user.upload()["id"]
        user.post(f"/api/resumes/{rid}/match", json={"job_description": JD})
        assert len(user.get("/api/resumes").json()) == 1

    def test_unusable_job_text_gets_no_score(self, user):
        out = user.post(f"/api/resumes/{user.upload()['id']}/match", json={"job_description": "Come and join our lovely family company, we are great fun!"}).json()
        assert out["status"] == "degraded" and out["score"] is None and out["reason"]

    def test_tailor_adds_only_confirmed_skills_the_job_names(self, user):
        rid = user.upload()["id"]
        before = doc(user, rid)
        out = user.post(f"/api/resumes/{rid}/tailor", json={"job_description": JD, "confirmed_skills": ["dbt", "Rust"]}).json()
        assert out["added"] == ["dbt"] and out["after"] >= out["before"]
        assert doc(user, rid) == before
        assert {s["name"] for s in out["document"]["skills"]} - {s["name"] for s in before["skills"]} == {"dbt"}
        saved = user.post(f"/api/resumes/{rid}/tailor", json={"job_description": JD, "confirmed_skills": ["dbt"], "save": True}).json()
        assert saved["saved"] and user.get(f"/api/resumes/{rid}/versions").json()[0]["label"] == "Tailored to a job"
        for a, b in zip(before["work"], doc(user, rid)["work"]):
            assert sorted(a["bullets"]) == sorted(b["bullets"]) and a["company"] == b["company"]


def test_every_resume_route_hides_other_users_resumes(user, other):
    """IDOR sweep over the real route table, so a new route cannot be forgotten."""
    from app.main import app
    rid = user.upload()["id"]
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if "{resume_id}" not in path:
            continue
        for method in methods:
            url = path.replace("{resume_id}", str(rid)).replace("{version_id}", "1")
            body = {} if method == "get" or method == "delete" else {"json": {"document": {}, "job_description": JD, "bullets": ["x"]}}
            assert getattr(other, method)(url, **body).status_code == 404, (method, path)
            assert getattr(other.client, method)(url, **body).status_code == 401, (method, path)
            checked += 1
    assert checked >= 14
