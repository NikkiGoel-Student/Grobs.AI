"""
ResumeDocument + template -> HTML -> PDF (R1.11, D-009).

The preview shows exactly the HTML that WeasyPrint turns into the PDF, so they cannot differ.
WeasyPrint runs in-process where Pango is installed (the Docker image). On machines without Pango
(Windows development) PDF_RENDER_URL points to the small WeasyPrint container in
docker-compose.dev.yml. There is no other PDF path.
"""
import hashlib
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from typing import Optional, Tuple

import httpx
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

from app.core.config import settings
from app.modules.resumes.schema import ResumeDocument

TEMPLATES = {
    "classic": "Classic — serif headings, traditional order",
    "modern": "Modern — clean sans-serif with an accent colour",
    "compact": "Compact — tighter spacing for long resumes",
}
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


class RenderUnavailable(Exception):
    """No PDF engine can be reached; the message is shown to the user."""


def month(value: str) -> str:
    return f"{_MONTHS[int(value[5:7]) - 1]} {value[:4]}" if len(value) == 7 else value


def period(row) -> str:
    end = "Present" if getattr(row, "current", False) else month(row.end)
    start = month(row.start)
    return f"{start} – {end}" if start and end and start != end else start or end


def href(url: str) -> str:
    return url if url.lower().startswith(("http://", "https://")) else f"https://{url}"


def link(url: str) -> Markup:
    label = url.split("://", 1)[-1].removeprefix("www.").rstrip("/")
    return Markup('<a href="{}">{}</a>').format(href(url), label) if url else Markup("")


@lru_cache(maxsize=1)
def _env() -> Environment:
    env = Environment(loader=FileSystemLoader(str(Path(__file__).parent / "templates")), autoescape=select_autoescape(["html"], default=True),
                      trim_blocks=True, lstrip_blocks=True)
    env.filters.update(month=month, period=period, link=link)
    return env


def skill_groups(doc: ResumeDocument):
    groups = {}
    for s in doc.skills:
        groups.setdefault(s.category, []).append(s.name)
    return list(groups.items())


def to_html(doc: ResumeDocument, template: str = "classic", density: int = 0) -> str:
    name = template if template in TEMPLATES else "classic"
    return _env().get_template("resume.html").render(doc=doc, b=doc.basics, skills=skill_groups(doc), style=name, density=density)


# ---------------------------------------------------------------- fit to page (Q7.12)
DENSITIES = (1, 2)
# html of the normal layout (sha256) -> density that removes a nearly empty last page. Keyed by content, so a value
# never goes stale; small and per process (it is recomputed after a restart).
_FIT: "OrderedDict[str, int]" = OrderedDict()


def page_count(pdf: bytes) -> Optional[int]:
    try:
        import pypdfium2
        return len(pypdfium2.PdfDocument(pdf))
    except Exception:
        return None


def _remember(key: str, density: int) -> None:
    _FIT[key] = density
    _FIT.move_to_end(key)
    while len(_FIT) > 2048:
        _FIT.popitem(last=False)


def fitted(doc: ResumeDocument, template: str = "classic") -> Tuple[str, bytes]:
    """
    (html, pdf) where a resume that spills onto one more page is set tighter if that removes the page.
    Raises RenderUnavailable like to_pdf. The preview uses the same choice (fitted_html).
    """
    base = to_html(doc, template)
    key = hashlib.sha256(base.encode()).hexdigest()
    known = _FIT.get(key)
    if known is not None:
        html = to_html(doc, template, known) if known else base
        return html, to_pdf(html)
    pdf = to_pdf(base)
    pages = page_count(pdf)
    if pages and pages > 1:
        for density in DENSITIES:
            html = to_html(doc, template, density)
            tight = to_pdf(html)
            if (page_count(tight) or pages) < pages:
                _remember(key, density)
                return html, tight
    _remember(key, 0)
    return base, pdf


def fitted_html(doc: ResumeDocument, template: str = "classic") -> str:
    """The HTML the PDF is made from. Without a PDF engine the layout cannot be measured and stays normal."""
    base = to_html(doc, template)
    known = _FIT.get(hashlib.sha256(base.encode()).hexdigest())
    if known is None:
        try:
            return fitted(doc, template)[0]
        except RenderUnavailable:
            return base
    return to_html(doc, template, known) if known else base


def _refuse(url, *args, **kwargs):
    raise ValueError("resume templates do not load external resources")


@lru_cache(maxsize=1)
def _weasyprint():
    try:
        import weasyprint
        return weasyprint
    except (ImportError, OSError):     # OSError: Pango is not installed on this machine
        return None


def pdf_engine() -> str:
    """Which engine will be used; "" when PDF export is not possible."""
    if settings.PDF_RENDER_URL:
        return "service"
    return "weasyprint" if _weasyprint() else ""


def to_pdf(html: str) -> bytes:
    if settings.PDF_RENDER_URL:
        try:
            resp = httpx.post(settings.PDF_RENDER_URL, content=html.encode(), timeout=30)
        except httpx.HTTPError as exc:
            raise RenderUnavailable("PDF export is not available right now. Please try again in a moment.") from exc
        if resp.status_code != 200:
            raise RenderUnavailable("The PDF could not be created.")
        return resp.content
    weasyprint = _weasyprint()
    if weasyprint is None:
        raise RenderUnavailable("PDF export is not set up on this server.")
    return weasyprint.HTML(string=html, url_fetcher=_refuse).write_pdf()


__all__ = ["TEMPLATES", "RenderUnavailable", "to_html", "to_pdf", "fitted", "fitted_html", "page_count", "pdf_engine", "escape"]
