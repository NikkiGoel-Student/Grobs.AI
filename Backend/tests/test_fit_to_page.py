"""Q7.12: a resume that spills a little onto another page is set tighter; preview and PDF stay the same HTML."""
import json
import re

import httpx
import pytest

from app.core.config import settings
from app.modules.resumes import render
from app.modules.resumes.extract import extract
from app.modules.resumes.parse import parse
from app.modules.resumes.schema import ResumeDocument
from eval.parse_eval import GOLDEN


@pytest.fixture
def engine(monkeypatch):
    """A real PDF engine: WeasyPrint in-process (CI, Docker) or the dev container (Windows)."""
    render._FIT.clear()
    if render._weasyprint():
        monkeypatch.setattr(settings, "PDF_RENDER_URL", "")
        return
    url = "http://127.0.0.1:8090/"
    try:
        httpx.post(url, content=b"<p>x</p>", timeout=5).raise_for_status()
    except httpx.HTTPError:
        pytest.skip("no PDF engine here (CI renders in-process)")
    monkeypatch.setattr(settings, "PDF_RENDER_URL", url)


def _student(extra_lines: int = 0) -> ResumeDocument:
    """The w09 layout grown to the length of the real resume that overflowed (≈320 words). Invented person."""
    doc = parse(extract(GOLDEN / "w09.pdf"))
    doc.basics.summary += (" Comfortable presenting findings to non-technical teams, documenting every step of an analysis and"
                           " automating recurring reports so that people spend their time on decisions rather than on spreadsheets.")
    doc.work[0].bullets += ["Built a pivot-table workbook that the regional managers now use every Monday to compare weekly targets.",
                            "Documented the cleaning steps so that the next intern could repeat the monthly report without help."]
    doc.projects[1].bullets.append("Added an admin page that shows the queue length and the average waiting time for every counter.")
    doc.extra[0].lines += ["Client-Focused Approach: Strong communication and collaboration skills",
                           "Business Process Understanding: Ability to analyse and break down complex workflows"]
    doc.extra[0].lines += [f"Volunteer work, item {i}: organised a weekend data-literacy workshop for school students" for i in range(extra_lines)]
    return doc


def _pages(html: str) -> int:
    return render.page_count(render.to_pdf(html))


def test_a_resume_that_spills_a_little_fits_on_one_page(engine):
    doc = _student()
    assert _pages(render.to_html(doc)) == 2          # the premise: the normal layout spills onto a second page
    html, pdf = render.fitted(doc)
    assert render.page_count(pdf) == 1 and html != render.to_html(doc)
    assert render.fitted_html(doc) == html           # the preview is the same HTML


def test_a_long_resume_is_not_squeezed(engine):
    doc = _student(extra_lines=60)
    pages = _pages(render.to_html(doc))
    assert pages >= 3
    html, pdf = render.fitted(doc)
    assert render.page_count(pdf) >= pages - 1            # at most one page is saved, by spacing and at most 9.8pt type
    sizes = [float(x) for x in re.findall(r"html \{ font-size: ([\d.]+)pt", html)]
    assert min(sizes) >= 9.5


@pytest.mark.parametrize("name", ["g01", "g07", "h02", "w01", "w05", "w09"])
def test_one_page_sources_export_to_one_page(engine, name):
    meta = json.loads((GOLDEN / f"{name}.json").read_text(encoding="utf-8"))
    doc = parse(extract(GOLDEN / meta["file"]))
    for template in render.TEMPLATES:
        assert render.page_count(render.fitted(doc, template)[1]) == 1, template
