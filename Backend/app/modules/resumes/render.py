"""
ResumeDocument + template -> HTML -> PDF (R1.11, D-009).

The preview shows exactly the HTML that WeasyPrint turns into the PDF, so they cannot differ.
WeasyPrint runs in-process where Pango is installed (the Docker image). On machines without Pango
(Windows development) PDF_RENDER_URL points to the small WeasyPrint container in
docker-compose.dev.yml. There is no other PDF path.
"""
from functools import lru_cache
from pathlib import Path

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


def to_html(doc: ResumeDocument, template: str = "classic") -> str:
    name = template if template in TEMPLATES else "classic"
    return _env().get_template("resume.html").render(doc=doc, b=doc.basics, skills=skill_groups(doc), style=name)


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


__all__ = ["TEMPLATES", "RenderUnavailable", "to_html", "to_pdf", "pdf_engine", "escape"]
