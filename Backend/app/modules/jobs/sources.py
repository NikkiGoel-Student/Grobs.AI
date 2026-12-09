"""
Public job-board APIs -> plain dicts. A source either returns listings or raises SourceError: an
empty list means the board is empty, never "it failed quietly". No scraping (docs/REUSE.md).
"""
import html
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Tuple

import httpx
import yaml
from bs4 import BeautifulSoup

from app.core.config import settings

CONFIG = Path(__file__).resolve().parents[3] / "config" / "job_sources.yaml"
Job = Dict[str, Any]


class SourceError(Exception):
    pass


def text(value: str) -> str:
    """HTML (sometimes double-escaped) -> readable text with line breaks."""
    if not value:
        return ""
    soup = BeautifulSoup(html.unescape(value) if "&lt;" in value else value, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    for tag in soup.find_all(["p", "br", "li", "div", "h1", "h2", "h3", "h4", "ul", "ol"]):
        tag.insert_after("\n")
    for tag in soup.find_all("li"):
        tag.insert_before("• ")
    out = re.sub(r"[ \t\xa0]+", " ", soup.get_text())
    return re.sub(r"\s*\n\s*", "\n", re.sub(r"\n\s*\n+", "\n", out)).strip()[:20000]


def _get(client: httpx.Client, url: str, **params) -> Any:
    try:
        resp = client.get(url, params=params or None)
    except httpx.HTTPError as exc:
        raise SourceError(f"not reachable ({type(exc).__name__})")
    if resp.status_code != 200:
        raise SourceError(f"answered HTTP {resp.status_code}")
    try:
        return resp.json()
    except ValueError:
        raise SourceError("answered something that is not JSON")


def _iso(value) -> str:
    if isinstance(value, (int, float)) and value:
        return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, timezone.utc).date().isoformat()
    return str(value)[:10] if value and re.match(r"\d{4}-\d\d-\d\d", str(value)) else ""


def _job(title, company, location, link, description, posted, source, job_type="", salary="", remote=False) -> Job:
    location = (location or "").strip()
    return {"title": (title or "").strip()[:300], "company": (company or "").strip()[:200], "location": location[:200], "job_link": link or "",
            "description": text(description), "posted_date": _iso(posted), "source": source, "job_type": (job_type or "").replace("_", " ").strip()[:60],
            "salary_range": (salary or "")[:100], "remote": bool(remote) or "remote" in f"{location} {title}".lower()}


def greenhouse(c, slug, name) -> List[Job]:
    data = _get(c, f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", content="true")
    return [_job(j["title"], name, (j.get("location") or {}).get("name"), j.get("absolute_url"), j.get("content"), j.get("first_published") or j.get("updated_at"), "Greenhouse")
            for j in data.get("jobs", [])]


def lever(c, slug, name) -> List[Job]:
    out = []
    for j in _get(c, f"https://api.lever.co/v0/postings/{slug}", mode="json"):
        cat = j.get("categories") or {}
        body = (j.get("description") or "") + "".join(f"<p>{x.get('text', '')}</p><ul>{x.get('content', '')}</ul>" for x in j.get("lists") or [])
        out.append(_job(j.get("text"), name, cat.get("location"), j.get("hostedUrl"), body, j.get("createdAt"), "Lever", cat.get("commitment"),
                        remote=j.get("workplaceType") == "remote"))
    return out


def ashby(c, slug, name) -> List[Job]:
    data = _get(c, f"https://api.ashbyhq.com/posting-api/job-board/{slug}", includeCompensation="true")
    return [_job(j["title"], name, j.get("location"), j.get("jobUrl"), j.get("descriptionHtml") or j.get("descriptionPlain"), j.get("publishedAt"), "Ashby",
                 re.sub(r"(?<=[a-z])(?=[A-Z])", "-", j.get("employmentType") or ""), (j.get("compensation") or {}).get("compensationTierSummary") or "", j.get("isRemote"))
            for j in data.get("jobs", []) if j.get("isListed", True)]


def workable(c, slug, name) -> List[Job]:
    data = _get(c, f"https://apply.workable.com/api/v1/widget/accounts/{slug}", details="true")
    return [_job(j["title"], name, ", ".join(filter(None, [j.get("city"), j.get("country")])), j.get("url"), j.get("description"), j.get("published_on"), "Workable",
                 j.get("employment_type"), remote=j.get("telecommuting")) for j in data.get("jobs", [])]


def smartrecruiters(c, slug, name) -> List[Job]:
    data = _get(c, f"https://api.smartrecruiters.com/v1/companies/{slug}/postings", limit=40)
    out = []
    for j in data.get("content", []):
        loc = j.get("location") or {}
        detail = _get(c, f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{j['id']}")
        sections = ((detail.get("jobAd") or {}).get("sections") or {}).values()
        body = "".join(f"<h3>{s.get('title', '')}</h3>{s.get('text', '')}" for s in sections if isinstance(s, dict))
        out.append(_job(j.get("name"), name, ", ".join(filter(None, [loc.get("city"), (loc.get("country") or "").upper()])),
                        f"https://jobs.smartrecruiters.com/{slug}/{j['id']}", body, j.get("releasedDate"), "SmartRecruiters",
                        (j.get("typeOfEmployment") or {}).get("label"), remote=loc.get("remote")))
    return out


def arbeitnow(c, pages=3) -> List[Job]:
    out = []
    for page in range(1, pages + 1):
        rows = _get(c, "https://www.arbeitnow.com/api/job-board-api", page=page).get("data", [])
        out += [_job(j.get("title"), j.get("company_name"), j.get("location"), j.get("url"), j.get("description"), j.get("created_at"), "Arbeitnow",
                     ", ".join(j.get("job_types") or []), remote=j.get("remote")) for j in rows]
        if not rows:
            break
    return out


def muse(c, pages=10) -> List[Job]:
    out = []
    for page in range(1, pages + 1):
        rows = _get(c, "https://www.themuse.com/api/public/jobs", page=page).get("results", [])
        out += [_job(j.get("name"), (j.get("company") or {}).get("name"), "; ".join(l["name"] for l in (j.get("locations") or [])[:3]),
                     (j.get("refs") or {}).get("landing_page"), j.get("contents"), j.get("publication_date"), "The Muse") for j in rows]
        if not rows:
            break
    return out


def remotive(c) -> List[Job]:
    return [_job(j.get("title"), j.get("company_name"), j.get("candidate_required_location") or "Remote", j.get("url"), j.get("description"), j.get("publication_date"),
                 "Remotive", j.get("job_type"), j.get("salary"), True) for j in _get(c, "https://remotive.com/api/remote-jobs").get("jobs", [])]


def adzuna(c, country, pages=3) -> List[Job]:
    out = []
    for page in range(1, pages + 1):
        rows = _get(c, f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}", app_id=settings.ADZUNA_APP_ID, app_key=settings.ADZUNA_API_KEY,
                    results_per_page=50, max_days_old=21).get("results", [])
        for j in rows:
            lo, hi = j.get("salary_min"), j.get("salary_max")
            out.append(_job(j.get("title"), (j.get("company") or {}).get("display_name"), (j.get("location") or {}).get("display_name"), j.get("redirect_url"),
                            j.get("description"), j.get("created"), "Adzuna", j.get("contract_time"), f"{lo:,.0f} – {hi:,.0f}" if lo and hi and not j.get("salary_is_predicted") == "1" else ""))
        if not rows:
            break
    return out


BOARDS: Dict[str, Callable] = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "workable": workable, "smartrecruiters": smartrecruiters}
FEEDS: Dict[str, Callable] = {"arbeitnow": arbeitnow, "muse": muse, "remotive": remotive}


def configured() -> Iterator[Tuple[str, Callable[[httpx.Client], List[Job]]]]:
    """(source name, fetch function) for every entry of config/job_sources.yaml."""
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
    for kind, fn in BOARDS.items():
        for slug, name in (cfg.get(kind) or {}).items():
            yield f"{kind}:{slug}", lambda c, fn=fn, s=slug, n=name: fn(c, s, n)
    for kind in cfg.get("feeds") or []:
        if kind in FEEDS:
            yield kind, FEEDS[kind]
    if settings.ADZUNA_APP_ID and settings.ADZUNA_API_KEY:
        for country in cfg.get("adzuna_countries") or []:
            yield f"adzuna:{country}", lambda c, k=country: adzuna(c, k)
