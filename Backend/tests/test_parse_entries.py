"""
Exact checks for shapes found in the first real-resume test (2026-12-06, ROADMAP Q7.6-Q7.9), on golden
records that copy them with invented people: w09 (that resume's layout) and w01 (the same LaTeX template).
"""
import pytest

from app.modules.resumes.extract import extract
from app.modules.resumes.parse import parse
from eval.parse_eval import GOLDEN


@pytest.fixture(scope="module")
def w09():
    return parse(extract(GOLDEN / "w09.pdf"))


@pytest.fixture(scope="module")
def w01():
    return parse(extract(GOLDEN / "w01.pdf"))


# Q7.6 · sub-title, status and link lines of projects and jobs
def test_project_sub_title_and_status_are_fields_not_bullets(w09):
    p = {x.name: x for x in w09.projects}
    rp, ql = p["RetailPulse – Sales Insight Dashboard"], p["QueueLess"]
    assert (rp.description, rp.status, rp.technologies) == ("Business Intelligence Tool", "In Progress", "Python, PostgreSQL, Tableau")
    assert (ql.description, ql.status, ql.technologies) == ("Mobile Web Application", "Completed", "React.js, Firebase")
    assert rp.bullets[0].startswith("Building a dashboard") and len(rp.bullets) == 2 and len(ql.bullets) == 1


def test_link_lines_become_the_entry_link(w09, w01):
    assert [p.url for p in w09.projects] == ["github.com/aaravm/retailpulse", "github.com/aaravm/queueless"]
    assert w09.work[0].url == "github.com/aaravm/brightline-reports" and w01.work[0].url == "github.com/ritikas/inventory"
    for doc in (w09, w01):
        for entry in [*doc.work, *doc.projects]:
            assert not any("github.com" in b for b in entry.bullets), entry


def test_same_template_other_person(w01):
    p = {x.name: x for x in w01.projects}
    assert (p["PlantDoc – Leaf Disease Detector"].description, p["PlantDoc – Leaf Disease Detector"].status) == ("Computer Vision App", "Completed")
    assert (p["Split Fare"].description, p["Split Fare"].status) == ("Mobile Application", "In Progress")
    assert p["Split Fare"].bullets == ["Splits cab fares between friends by distance."]


# Q7.9 · the place on the right of the school line
def test_school_location_is_kept(w09, w01):
    assert (w09.education[0].institution, w09.education[0].location) == ("Amity University, Noida", "Noida, Uttar Pradesh")
    assert (w01.education[0].institution, w01.education[0].location) == ("Chitkara University", "Rajpura, Punjab")


# Q7.7 · "Tool (A, B, C)"
def test_brackets_split_only_into_real_skills(w09):
    names = [s.name for s in w09.skills]
    assert "Firebase (Firestore, Authentication, Hosting)" in names
    assert not {"Authentication", "Hosting", "Firestore", "Database", "Storage"} & set(names)
    assert {"Advanced Excel", "Pivot Tables", "VLOOKUP"} <= set(names)


def test_a_tool_with_its_features_still_counts_as_that_skill(w09):
    from app.modules.resumes import taxonomy
    from app.modules.resumes.score import job_match
    assert taxonomy.canonical("Supabase (Database, Authentication, Storage)") == "Supabase"
    assert taxonomy.canonical("Something Unknown (A, B)") == "Something Unknown (A, B)"
    out = job_match(w09, "Data analyst. We use Firebase, SQL, Python, Tableau and PostgreSQL every day.", similarity=0.5)
    assert {m["name"]: m["listed"] for m in out["matched"]}.get("Firebase") is True


# Q7.8 · labelled certificates and awards
def test_certificate_label_issuer_and_year(w09):
    assert [(c.name, c.issuer, c.date) for c in w09.certificates] == [("Python (Basic) Certification", "HackerRank", "2024")]


def test_award_year_in_the_middle_and_specific_labels_kept(w09):
    assert [(a.title, a.date) for a in w09.awards] == [("Hackathon Achievements: Winner, Smart City Hackathon — built a parking finder in 24 hours", "2024")]


@pytest.mark.parametrize("line, expected", [
    ("Technical Certifications: SQL (Intermediate) Certification (HackerRank, 2025)", ("SQL (Intermediate) Certification", "HackerRank", "2025")),
    ("Certifications: AWS Cloud Practitioner (Amazon Web Services, 2023)", ("AWS Cloud Practitioner", "Amazon Web Services", "2023")),
    ("Google Data Analytics Certificate (Coursera)", ("Google Data Analytics Certificate (Coursera)", "", "")),
    ("SQL (Intermediate) Certification, HackerRank", ("SQL (Intermediate) Certification, HackerRank", "", "")),
])
def test_certificate_lines(line, expected):
    from app.modules.resumes.parse import _certificate
    c = _certificate(line)
    assert (c.name, c.issuer, c.date) == expected
