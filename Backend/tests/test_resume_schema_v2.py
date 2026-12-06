"""Schema v2 (D-019, Q7.5): project description/status, education location, work link."""
from app.modules.resumes.render import to_html
from app.modules.resumes.schema import SCHEMA_VERSION, ResumeDocument

V1 = {"schema_version": 1, "source": "user", "basics": {"name": "Asha Rao"},
      "work": [{"position": "Analyst", "company": "Acme", "bullets": ["Built reports"]}],
      "education": [{"institution": "City College", "degree": "BSc"}],
      "projects": [{"name": "Dashboards", "technologies": "SQL", "bullets": ["Weekly sales view"]}]}

V2 = {**V1, "schema_version": 2,
      "work": [{"position": "Analyst", "company": "Acme", "url": "github.com/asha/acme-reports", "bullets": ["Built reports"]}],
      "education": [{"institution": "City College", "degree": "BSc", "location": "Pune, Maharashtra"}],
      "projects": [{"name": "Dashboards", "description": "Sales Analytics Tool", "status": "In Progress", "technologies": "SQL",
                    "bullets": ["Weekly sales view"]}]}


def test_version_one_documents_load_as_version_two_without_losing_anything():
    doc = ResumeDocument.model_validate(V1)
    assert SCHEMA_VERSION == 2 and doc.schema_version == 2
    assert doc.projects[0].description == "" and doc.projects[0].status == "" and doc.education[0].location == "" and doc.work[0].url == ""
    assert doc.work[0].bullets == ["Built reports"] and doc.projects[0].technologies == "SQL"


def test_new_fields_are_in_the_text_and_the_rendered_resume():
    doc = ResumeDocument.model_validate(V2)
    assert "Sales Analytics Tool" in doc.text() and "Pune, Maharashtra" in doc.text()
    html = to_html(doc)
    for value in ("Sales Analytics Tool", "In Progress", "Pune, Maharashtra", "github.com/asha/acme-reports"):
        assert value in html, value


def test_new_fields_survive_saving_through_the_api(user):
    rid = user.post("/api/resumes", json={"title": "v2", "document": V2}).json()["id"]
    doc = user.get(f"/api/resumes/{rid}").json()["document"]
    assert doc["schema_version"] == 2
    assert doc["projects"][0]["description"] == "Sales Analytics Tool" and doc["projects"][0]["status"] == "In Progress"
    assert doc["education"][0]["location"] == "Pune, Maharashtra" and doc["work"][0]["url"] == "github.com/asha/acme-reports"
