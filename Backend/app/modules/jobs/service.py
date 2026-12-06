"""Search (J3.3) and recommendations (J3.4). Reads only our database; PostgreSQL FTS + pgvector."""
import re
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai import embeddings
from app.models import Job, Resume, User, UserSettings
from app.modules.jobs import geo
from app.modules.resumes import taxonomy

FTS = "search"


VECTOR_CUTOFF = 0.30


def job_dict(job: Job, full: bool = False) -> Dict[str, Any]:
    return {"id": job.id, "title": job.title, "company": job.company, "location": job.location, "job_type": job.job_type, "remote": bool(job.remote),
            "salary_range": job.salary_range, "job_link": job.job_link, "source": job.source, "posted_date": job.posted_date, "is_active": job.is_active,
            "skills": (job.skills_required or [])[:15], "created_at": job.created_at.isoformat() if job.created_at else None,
            "description": (job.description or "") if full else (job.description or "")[:280]}


def search(db: Session, q: str = "", location: str = "", remote: Optional[bool] = None, company: str = "", job_type: str = "", source: str = "", days: int = 0,
           sort: str = "relevance", page: int = 1, size: int = 20, country: str = "") -> Dict[str, Any]:
    """Hybrid: candidates from full-text search and from vectors, merged by reciprocal rank."""
    where, params = ["is_active"], {}
    if country:
        # jobs in that country and remote jobs open to anyone (Q7.3)
        where.append("countries && CAST(:countries AS varchar[])")
        params["countries"] = [country.upper(), geo.ANYWHERE]
    if location:
        where.append("location ILIKE :location")
        params["location"] = f"%{_like(location)}%"
    if remote is not None:
        where.append("remote = :remote")
        params["remote"] = remote
    if company:
        where.append("company ILIKE :company")
        params["company"] = f"%{_like(company)}%"
    if job_type:
        where.append("replace(lower(job_type), ' ', '-') LIKE :job_type")
        params["job_type"] = f"%{_like(job_type.lower().replace(' ', '-'))}%"
    if source:
        where.append("source = :source")
        params["source"] = source
    if days:
        where.append("posted_date >= to_char(now() - make_interval(days => :days), 'YYYY-MM-DD')")
        params["days"] = days
    cond = " AND ".join(where)
    q = q.strip()
    if not q:
        total = db.execute(text(f"SELECT count(*) FROM jobs WHERE {cond}"), params).scalar()
        ids = [r[0] for r in db.execute(text(f"SELECT id FROM jobs WHERE {cond} ORDER BY posted_date DESC NULLS LAST, id DESC LIMIT :n OFFSET :o"),
                                        {**params, "n": size, "o": (page - 1) * size})]
        mode = "all"
    else:
        params["q"] = q
        fts = [r[0] for r in db.execute(text(
            f"SELECT id FROM jobs WHERE {cond} AND {FTS} @@ websearch_to_tsquery('english', :q) "
            f"ORDER BY (title ILIKE :qq) DESC, ts_rank(to_tsvector('english', coalesce(title,'')), websearch_to_tsquery('english', :q)) DESC, posted_date DESC NULLS LAST LIMIT 300"),
            {**params, "qq": f"%{_like(q)}%"})]
        vector = embeddings.embed_query(q) if len(fts) < 300 else None
        vec = []
        if vector:
            # Semantic neighbours help when the words differ. The index answers the ORDER BY; the cut-off is applied
            # afterwards (in the WHERE clause it would disable the index). Measured: nonsense queries start at 0.36.
            rows = db.execute(text(f"SELECT id, vector <=> CAST(:v AS vector) AS d FROM jobs WHERE {cond} AND vector IS NOT NULL "
                                   "ORDER BY vector <=> CAST(:v AS vector) LIMIT 100"), {**params, "v": str(vector)})
            vec = [job_id for job_id, d in rows if d < VECTOR_CUTOFF]
        mode = "hybrid" if vector else "text"
        rank: Dict[int, float] = {}
        for ids_, weight in ((fts, 1.5), (vec, 1.0)):
            for i, job_id in enumerate(ids_):
                rank[job_id] = rank.get(job_id, 0) + weight / (30 + i)
        ordered = sorted(rank, key=rank.get, reverse=True)
        if sort == "date":
            dates = dict(db.query(Job.id, Job.posted_date).filter(Job.id.in_(ordered)).all()) if ordered else {}
            ordered.sort(key=lambda i: dates.get(i) or "", reverse=True)
        total, ids = len(ordered), ordered[(page - 1) * size:page * size]
    jobs = {j.id: j for j in db.query(Job).filter(Job.id.in_(ids)).all()} if ids else {}
    return {"jobs": [job_dict(jobs[i]) for i in ids if i in jobs], "total": total, "page": page, "size": size, "mode": mode}


def _like(value: str) -> str:
    return value.strip().replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")[:100]


# ---------------------------------------------------------------- preferences (Q7.3)
SENIOR = re.compile(r"\b(?:senior|sr\.?|lead|principal|staff|head|director|vp|vice president|chief|manager)\b", re.I)
JUNIOR = re.compile(r"\b(?:intern(?:ship)?|junior|jr\.?|graduate|entry[- ]level|trainee|fresher|apprentice|associate|stagiaire|werkstudent|working student)\b", re.I)


def job_level(title: str) -> str:
    if SENIOR.search(title or ""):
        return "senior"
    return "junior" if JUNIOR.search(title or "") else "mid"


def person_level(stated: str, doc) -> Tuple[str, str]:
    """(level, where it came from): the profile's experience level, else the years of work on the resume."""
    low = (stated or "").lower()
    if low:
        if re.search(r"entry|junior|intern|student|graduate|fresher", low):
            return "junior", "profile"
        if re.search(r"senior|lead|principal|staff|manager|director|executive", low):
            return "senior", "profile"
        return "mid", "profile"
    from app.modules.interview.service import years_of
    years = years_of(doc) if doc is not None else None
    if years is None:
        return "", ""
    return ("junior" if years < 2 else "senior" if years >= 6 else "mid"), "resume"


def resume_country(doc) -> str:
    """Country named in the resume: the person's location, then their schools and jobs (most recent first)."""
    if doc is None:
        return ""
    places = [doc.basics.location, *(e.location for e in doc.education), *(w.location for w in doc.work)]
    return next((c for c in (geo.country_of_text(p) for p in places if p) if c), "")


def preferences(db: Session, user: User, doc) -> Dict[str, Any]:
    s = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()
    country, source = (s.job_country, "settings") if s and s.job_country else (resume_country(doc), "resume")
    level, level_source = person_level(user.experience_level, doc)
    return {"country": country or "", "country_name": geo.COUNTRIES.get(country or "", ""), "country_source": source if country else "",
            "city": (s.job_city or "") if s else "", "include_remote": s.include_remote if s else True,
            "level": level, "level_source": level_source}


def _allowed(prefs: Dict[str, Any]) -> List[str]:
    return [prefs["country"]] + ([geo.ANYWHERE] if prefs.get("include_remote", True) else []) if prefs.get("country") else []


def _fits_level(person: str, job: str) -> bool:
    """A student is not shown "Senior" or "Manager" roles; an experienced person is not shown internships."""
    return not ((person == "junior" and job == "senior") or (person == "senior" and job == "junior"))


def recommend(db: Session, resume: Resume, limit: int = 20, prefs: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Top jobs with reasons. Score = 65% skills the job names, 25% text similarity, 10% title words; filtered by preferences."""
    doc = resume.get_document()
    prefs = prefs or {}
    if doc is None or doc.is_empty():
        return {"status": "unavailable", "reason": "This resume has no content to match yet.", "jobs": [], "filters": prefs}
    have = taxonomy.resume_skills(doc)
    allowed = _allowed(prefs)
    sims, jobs = _candidates(db, resume, allowed)
    jobs = [j for j in jobs if _fits_level(prefs.get("level", ""), job_level(j.title))]
    notice = None
    if allowed and not any(prefs["country"] in (j.countries or []) for j in jobs):
        # nothing in the country itself (open-remote jobs alone do not count): show every country and say so
        sims, jobs = _candidates(db, resume, [])
        jobs = [j for j in jobs if _fits_level(prefs.get("level", ""), job_level(j.title))]
        notice = f"There are no listings in {prefs.get('country_name') or prefs['country']} yet, so jobs from all countries are shown."
    words = {w for t in [resume.target_role or "", doc.basics.headline, *(w.position for w in doc.work[:2])] for w in _words(t)}
    out: List[Dict[str, Any]] = []
    for job in jobs:
        wanted = job.skills_required or []
        matched, missing = [s for s in wanted if s in have], [s for s in wanted if s not in have]
        # a job that names two skills must not score like one that names twelve
        coverage = len(matched) / max(len(wanted), 4) if wanted else 0.0
        title_words = _words(job.title)
        overlap = len(title_words & words) / len(title_words) if title_words and words else 0.0
        sim = sims.get(job.id)
        scaled = None if sim is None else max(0.0, min(1.0, (sim - 0.45) / 0.4))
        score = round(100 * (0.65 * coverage + 0.25 * scaled + 0.10 * overlap if scaled is not None else 0.85 * coverage + 0.15 * overlap))
        if score < 15 or not (matched or overlap):
            continue
        reasons = [f"{len(matched)} of {len(wanted)} skills match"] if wanted else []
        if overlap >= 0.5:
            reasons.append("The title is close to your role")
        if scaled is not None and scaled >= 0.6:
            reasons.append("The description is close to your experience")
        city = prefs.get("city", "").strip().lower()
        in_city = bool(city) and city in (job.location or "").lower()
        if in_city:
            score = min(100, score + 5)
            reasons.append(f"In {prefs['city'].strip()}")
        out.append({**job_dict(job), "score": score, "matched": matched[:12], "missing": missing[:12], "reasons": reasons, "_city": in_city})
    # the city also breaks ties, so it still counts when the score is already 100
    out.sort(key=lambda j: (-j["score"], not j.pop("_city"), j["posted_date"] or ""))
    per_company: Dict[str, int] = {}
    varied = []
    for j in out:
        per_company[j["company"]] = per_company.get(j["company"], 0) + 1
        if per_company[j["company"]] <= 4:
            varied.append(j)
    return {"status": "ok" if sims else "degraded", "reason": None if sims else "Text matching is not available, so only skills and titles were compared.",
            "engine": "rule_based", "resume_id": resume.id, "jobs": varied[:limit], "filters": prefs, "notice": notice}


def _candidates(db: Session, resume: Resume, allowed: List[str]):
    """Jobs nearest to the resume vector (or the newest, without vectors) inside the allowed countries."""
    where = "is_active AND vector IS NOT NULL" + (" AND countries && CAST(:countries AS varchar[])" if allowed else "")
    row = resume.embedding
    sims: Dict[int, float] = {}
    if row is not None and row.vector is not None:
        v = str([float(x) for x in row.vector])
        db.execute(text("SET LOCAL hnsw.ef_search = 300"))
        for job_id, dist in db.execute(text(f"SELECT id, vector <=> CAST(:v AS vector) FROM jobs WHERE {where} "
                                            "ORDER BY vector <=> CAST(:v AS vector) LIMIT 300"), {"v": v, "countries": allowed}):
            sims[job_id] = 1 - dist
    jobs = db.query(Job).filter(Job.id.in_(sims)).all() if sims else []
    if not jobs:
        query = db.query(Job).filter(Job.is_active.is_(True))
        if allowed:
            query = query.filter(Job.countries.overlap(allowed))
        jobs = query.order_by(Job.posted_date.desc().nullslast()).limit(1000).all()
    return sims, jobs


_STOP = set("senior junior lead staff principal and the of for with remote intern internship ii iii sr jr level entry mid".split())


def _words(value: str) -> set:
    import re
    return {w for w in re.findall(r"[a-z]{2,}", (value or "").lower()) if w not in _STOP}
