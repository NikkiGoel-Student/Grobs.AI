"""Q7.3: recommendations follow the person's country, remote choice and seniority; search can filter by country."""
import pytest

from app.models import Job, JobApplication, SavedJob, UserSettings
from app.modules.jobs import geo, service, tasks

D = "We need SQL, Python, Excel, Tableau and data cleaning skills for weekly reporting. " * 3


def row(n, title, location, remote=False):
    return {"title": title, "company": f"Company {n}", "location": location, "job_link": f"https://jobs.example/{n}", "description": D,
            "posted_date": "2026-11-01", "source": "Test", "job_type": "Full-time", "salary_range": "", "remote": remote}


@pytest.fixture(autouse=True)
def jobs(db):
    db.query(JobApplication).delete()
    db.query(SavedJob).delete()
    db.query(Job).delete()
    db.commit()
    tasks.store(db, [
        row(1, "Data Analyst", "Bengaluru, Karnataka"), row(2, "Junior Data Analyst", "Gurugram"), row(3, "Senior Data Analyst", "Noida, Uttar Pradesh"),
        row(4, "Data Analyst", "Paris, France"), row(5, "Data Analyst", "Amsterdam, Netherlands"), row(6, "Data Analyst Intern", "Remote, Global", True),
        row(7, "Data Analyst", "Remote - United States", True), row(8, "Analytics Manager", "Pune, Maharashtra"), row(9, "Data Analyst", "London, UK"),
    ])
    yield
    db.query(Job).delete()
    db.commit()


@pytest.mark.parametrize("location, remote, countries", [
    ("Bangalore, Karnataka", False, {"IN"}), ("Remote - United States", True, {"US"}), ("Remote, Global", True, {"*"}), ("Hybrid", False, set()),
    ("San Francisco, CA | New York City, NY", False, {"US"}), ("Austin, TX", False, {"US"}), ("Indianapolis, IN", False, set()),
    ("London | Bengaluru", False, {"GB", "IN"}), ("Zürich", False, {"CH"}), ("Remote", True, set()), ("Washington, D.C.", False, {"US"}),
])
def test_countries_of_a_location(location, remote, countries):
    assert geo.countries_of(location, remote) == countries


def test_levels():
    assert [service.job_level(t) for t in ("Senior Data Analyst", "Data Analyst Intern", "Data Analyst", "Analytics Manager", "Associate Data Analyst")] \
        == ["senior", "junior", "mid", "senior", "junior"]


def _recs(user, rid):
    return user.get("/api/jobs/recommendations", params={"resume_id": rid}).json()


def test_a_student_in_india_gets_indian_and_open_remote_jobs_but_no_senior_roles(user):
    rid = user.upload("w09.pdf")["id"]                 # school in Noida, one internship
    out = _recs(user, rid)
    f = out["filters"]
    assert (f["country"], f["country_source"], f["level"], f["level_source"]) == ("IN", "resume", "junior", "resume")
    titles = {(j["title"], j["location"]) for j in out["jobs"]}
    assert titles == {("Data Analyst", "Bengaluru, Karnataka"), ("Junior Data Analyst", "Gurugram"), ("Data Analyst Intern", "Remote, Global")}
    assert out["notice"] is None


def test_settings_change_the_country_and_remote_choice(user):
    rid = user.upload("w09.pdf")["id"]
    r = user.put("/api/users/me/settings", json={"job_country": "nl", "include_remote": False})
    assert r.status_code == 200 and r.json()["job_country"] == "NL" and r.json()["job_preferences"]["country_source"] == "settings"
    assert {j["location"] for j in _recs(user, rid)["jobs"]} == {"Amsterdam, Netherlands"}
    assert user.put("/api/users/me/settings", json={"job_country": "XX"}).status_code == 422
    user.put("/api/users/me/settings", json={"job_country": "", "include_remote": True})
    assert _recs(user, rid)["filters"]["country"] == "IN"          # empty again: from the resume


def test_city_is_preferred(user):
    rid = user.upload("w09.pdf")["id"]
    user.put("/api/users/me/settings", json={"job_city": "Gurugram"})
    top = _recs(user, rid)["jobs"][0]
    assert top["location"] == "Gurugram" and "In Gurugram" in top["reasons"]


def test_no_listings_in_the_country_shows_all_and_says_so(user, db):
    rid = user.upload("w09.pdf")["id"]
    user.put("/api/users/me/settings", json={"job_country": "JP"})
    out = _recs(user, rid)
    assert out["jobs"] and "no listings in Japan" in out["notice"]


def test_search_by_country(user):
    out = user.get("/api/jobs/search", params={"q": "data analyst", "country": "IN"}).json()
    assert {j["location"] for j in out["jobs"]} == {"Bengaluru, Karnataka", "Gurugram", "Noida, Uttar Pradesh", "Remote, Global"}
    assert user.get("/api/jobs/search", params={"country": "India"}).status_code == 422
