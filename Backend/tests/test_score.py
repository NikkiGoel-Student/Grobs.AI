from app.modules.resumes import taxonomy
from app.modules.resumes.schema import ResumeDocument
from app.modules.resumes.score import ats_score, job_skills, suggestions

FULL = ResumeDocument.model_validate({
    "basics": {"name": "A B", "email": "a@b.co", "phone": "1", "location": "Pune", "summary": "Engineer " * 12, "links": [{"url": "github.com/a"}]},
    "work": [{"position": "Dev", "company": "X", "start": "2020-01", "current": True, "bullets": [f"Built {n} services that cut the page load time by {n} percent for customers" for n in range(12, 24)]}],
    "education": [{"institution": "U", "degree": "BSc", "start": "2016", "end": "2020"}], "skills": [{"name": n} for n in "Python SQL Docker AWS Git".split()]})


def rule_ids(doc, path=None):
    return {s["rule"] for s in suggestions(doc) if path is None or s["path"] == path}


def with_bullet(text):
    d = FULL.model_copy(deep=True)
    d.work[0].bullets[0] = text
    return d


def test_score_is_the_sum_of_explained_items():
    s = ats_score(FULL)
    assert s["score"] == sum(i["points"] for i in s["items"]) and sum(i["max"] for i in s["items"]) == 100
    assert all(i["reason"] for i in s["items"]) and all(i["fix"] for i in s["items"] if i["points"] < i["max"])
    assert s["score"] >= 85


def test_score_is_deterministic_and_empty_is_low():
    assert ats_score(FULL) == ats_score(FULL)
    assert ats_score(ResumeDocument())["score"] <= 20


def test_each_gap_costs_points():
    base = ats_score(FULL)["score"]
    for change in (lambda d: setattr(d.basics, "email", ""), lambda d: setattr(d, "skills", []), lambda d: setattr(d.work[0], "current", False)):
        d = FULL.model_copy(deep=True)
        change(d)
        assert ats_score(d)["score"] < base


def test_no_keyword_component_without_a_job():
    assert not any("keyword" in (i["key"] + i["label"]).lower() for i in ats_score(FULL)["items"])


def test_suggestion_rules():
    p = "work.0.bullets.0"
    assert "weak_verb" in rule_ids(with_bullet("Responsible for managing a team of five engineers in Pune"), p)
    assert "no_number" in rule_ids(with_bullet("Built the internal reporting dashboard for store managers"), p)
    assert "passive" in rule_ids(with_bullet("The system was designed for 40 stores across the region"), p)
    assert "pronoun" in rule_ids(with_bullet("I built 3 dashboards for the sales team"), p)
    assert "too_long" in rule_ids(with_bullet("Built " + "word " * 40 + "5"), p)
    assert not rule_ids(FULL, p)
    d = FULL.model_copy(deep=True)
    d.work[0].end, d.work[0].current = "2019-01", False
    assert "dates" in rule_ids(d)


def test_replacement_options_never_add_facts():
    """Options may change the opening verb; every other word must already be in the bullet."""
    text = "Responsible for managing a team of 5 engineers"
    for s in suggestions(with_bullet(text)):
        for option in s["options"]:
            assert set(option.lower().split()[1:]) <= set(text.lower().split()) | {"to", "on"}


def test_suggestions_do_not_change_the_document():
    before = FULL.model_dump()
    suggestions(FULL)
    assert FULL.model_dump() == before


def test_taxonomy_finds_aliases_and_avoids_english_words():
    assert set(taxonomy.find_skills("ReactJS, k8s and Postgres")) == {"React", "Kubernetes", "PostgreSQL"}
    assert "Go" not in taxonomy.find_skills("You will go to market and go further")
    assert "Go" in taxonomy.find_skills("Experience with Go, Python")
    assert "R" not in taxonomy.find_skills("Strong R&D background")
    assert {"C++", "C#"} <= set(taxonomy.find_skills("C++ and C# developers")) and "C" not in taxonomy.find_skills("C++ and C# developers")
    assert "Excel" not in taxonomy.find_skills("you will excel here") and "Excel" in taxonomy.find_skills("advanced Excel")


def test_job_skills_optional_section():
    skills = {s["name"]: s["required"] for s in job_skills("Requirements:\nPython and SQL\nNice to have:\nDocker\nKubernetes")}
    assert skills["Python"] and not skills["Docker"] and not skills["Kubernetes"]


def _verbs(doc):
    return next(i for i in ats_score(doc)["items"] if i["key"] == "verbs")


def test_ongoing_work_may_start_with_an_ing_verb():
    # Q7.11: "Developing an AI platform…" in an In Progress project was counted as having no action verb
    bullets = ["Developing an AI platform that matches resumes with jobs", "Designing the database schema for the import",
               "Implementing a scoring rubric with clear reasons", "Working on parsing large data files every week"]
    ongoing = ResumeDocument(projects=[{"name": "Grobs", "status": "In Progress", "bullets": bullets}])
    finished = ResumeDocument(projects=[{"name": "Grobs", "status": "Completed", "bullets": bullets}])
    assert _verbs(ongoing)["reason"].startswith("3 of 4")        # "Working on" is still weak
    assert _verbs(finished)["reason"].startswith("0 of 4")
    flagged = {s["text"] for s in suggestions(ongoing) if s["rule"] in ("no_verb", "weak_verb")}
    assert flagged == {"Working on parsing large data files every week"}
    current = ResumeDocument(work=[{"position": "Analyst", "company": "Acme", "start": "2024-01", "current": True, "bullets": bullets[:2]}])
    assert _verbs(current)["reason"].startswith("2 of 2")
