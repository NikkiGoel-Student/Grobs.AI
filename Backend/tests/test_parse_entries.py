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
