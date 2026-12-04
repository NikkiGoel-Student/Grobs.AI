"""Search (J3.3) and recommendations (J3.4). Reads only our database; PostgreSQL FTS + pgvector."""
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai import embeddings
from app.models import Job, Resume
from app.modules.resumes import taxonomy

FTS = "search"


VECTOR_CUTOFF = 0.30


def job_dict(job: Job, full: bool = False) -> Dict[str, Any]:
    return {"id": job.id, "title": job.title, "company": job.company, "location": job.location, "job_type": job.job_type, "remote": bool(job.remote),
            "salary_range": job.salary_range, "job_link": job.job_link, "source": job.source, "posted_date": job.posted_date, "is_active": job.is_active,
            "skills": (job.skills_required or [])[:15], "created_at": job.created_at.isoformat() if job.created_at else None,
            "description": (job.description or "") if full else (job.description or "")[:280]}


def search(db: Session, q: str = "", location: str = "", remote: Optional[bool] = None, company: str = "", job_type: str = "", source: str = "", days: int = 0,
           sort: str = "relevance", page: int = 1, size: int = 20) -> Dict[str, Any]:
    """Hybrid: candidates from full-text search and from vectors, merged by reciprocal rank."""
    where, params = ["is_active"], {}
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


def recommend(db: Session, resume: Resume, limit: int = 20) -> Dict[str, Any]:
    """Top jobs with reasons. Score = 65% skills the job names, 25% text similarity, 10% title words."""
    doc = resume.get_document()
    if doc is None or doc.is_empty():
        return {"status": "unavailable", "reason": "This resume has no content to match yet.", "jobs": []}
    have = taxonomy.resume_skills(doc)
    row = resume.embedding
    sims: Dict[int, float] = {}
    if row is not None and row.vector is not None:
        v = str([float(x) for x in row.vector])
        db.execute(text("SET LOCAL hnsw.ef_search = 300"))
        for job_id, dist in db.execute(text("SELECT id, vector <=> CAST(:v AS vector) FROM jobs WHERE is_active AND vector IS NOT NULL "
                                            "ORDER BY vector <=> CAST(:v AS vector) LIMIT 300"), {"v": v}):
            sims[job_id] = 1 - dist
        jobs = db.query(Job).filter(Job.id.in_(sims)).all() if sims else []
    else:
        jobs = []
    if not jobs:
        jobs = db.query(Job).filter(Job.is_active.is_(True)).order_by(Job.posted_date.desc().nullslast()).limit(1000).all()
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
        out.append({**job_dict(job), "score": score, "matched": matched[:12], "missing": missing[:12], "reasons": reasons})
    out.sort(key=lambda j: (-j["score"], j["posted_date"] or ""))
    per_company: Dict[str, int] = {}
    varied = []
    for j in out:
        per_company[j["company"]] = per_company.get(j["company"], 0) + 1
        if per_company[j["company"]] <= 4:
            varied.append(j)
    return {"status": "ok" if sims else "degraded", "reason": None if sims else "Text matching is not available, so only skills and titles were compared.",
            "engine": "rule_based", "resume_id": resume.id, "jobs": varied[:limit]}


_STOP = set("senior junior lead staff principal and the of for with remote intern internship ii iii sr jr level entry mid".split())


def _words(value: str) -> set:
    import re
    return {w for w in re.findall(r"[a-z]{2,}", (value or "").lower()) if w not in _STOP}
