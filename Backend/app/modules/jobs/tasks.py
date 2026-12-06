"""Scheduled ingestion (J3.1) with embeddings (J3.2), expiry of stale listings, and match notifications."""
import hashlib
import re
from datetime import datetime, timedelta
from typing import Dict, List

import httpx
from sqlalchemy import or_

from app.ai import embeddings
from app.core.logging import get_logger
from app.database.session import SessionLocal
from app.models import Job, JobSourceRun, Resume, UserSettings
from app.modules.jobs.geo import countries_of
from app.modules.jobs import sources
from app.modules.notifications.service import notify
from app.modules.resumes.score import job_skills
from app.workers.celery_app import celery

logger = get_logger(__name__)
STALE_AFTER = timedelta(days=3)
BATCH = 64


def dedupe_key(job: dict) -> str:
    norm = lambda s: re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()
    return hashlib.sha1("|".join(norm(job[k]) for k in ("title", "company", "location")).encode()).hexdigest()


def store(db, rows: List[dict]) -> int:
    """Insert new listings, refresh known ones, skip duplicates of a listing from another board."""
    now, added, seen = datetime.utcnow(), 0, set()
    rows = [r for r in rows if r["title"] and r["company"] and r["job_link"].startswith(("http://", "https://")) and len(r["description"]) >= 80]
    for i in range(0, len(rows), 500):
        part = rows[i:i + 500]
        links = {r["job_link"] for r in part}
        keys = {dedupe_key(r) for r in part}
        known: Dict[str, Job] = {}
        for job in db.query(Job).filter(or_(Job.job_link.in_(links), Job.dedupe_key.in_(keys))).all():
            known[job.job_link] = job
            known.setdefault(job.dedupe_key, job)
        for r in part:
            key = dedupe_key(r)
            if r["job_link"] in seen or key in seen:
                continue
            seen |= {r["job_link"], key}
            job = known.get(r["job_link"]) or known.get(key)
            if job is None:
                job = Job(created_at=now)
                db.add(job)
                added += 1
            elif job.job_link != r["job_link"]:
                job.last_seen_at, job.is_active = now, True      # same job on a second board
                continue
            changed = job.description != r["description"] or job.title != r["title"]
            for k, v in r.items():
                setattr(job, k, v)
            job.dedupe_key, job.last_seen_at, job.is_active = key, now, True
            job.countries = sorted(countries_of(r["location"], r["remote"]))
            if changed:
                job.skills_required = [s["name"] for s in job_skills(f"{r['title']}\n{r['description']}") if not s["soft"]][:40]
                job.vector = None
        db.commit()
    return added


@celery.task(name="jobs.ingest")
def ingest(only: str = None):
    totals = {"found": 0, "added": 0, "failed": 0}
    headers = {"User-Agent": "GrobsAI-job-index/1.0", "Accept": "application/json"}
    with httpx.Client(timeout=30, headers=headers, follow_redirects=True) as client:
        for name, fetch in sources.configured():
            if only and not name.startswith(only):
                continue
            with SessionLocal() as db:
                run = JobSourceRun(source=name, status="ok", found=0, added=0)
                try:
                    rows = fetch(client)
                    run.found, run.added = len(rows), store(db, rows)
                except sources.SourceError as exc:
                    run.status, run.error = "failed", str(exc)
                except Exception as exc:
                    db.rollback()
                    logger.exception(f"job source {name} failed")
                    run.status, run.error = "failed", f"unexpected error ({type(exc).__name__})"
                run.finished_at = datetime.utcnow()
                db.add(run)
                db.commit()
                totals["found"] += run.found or 0
                totals["added"] += run.added or 0
                totals["failed"] += run.status == "failed"
    totals["expired"] = expire()
    embed_missing.delay()
    logger.info(f"job ingestion: {totals}")
    return totals


def expire() -> int:
    with SessionLocal() as db:
        n = db.query(Job).filter(Job.is_active.is_(True), Job.last_seen_at < datetime.utcnow() - STALE_AFTER).update({"is_active": False})
        db.query(JobSourceRun).filter(JobSourceRun.finished_at < datetime.utcnow() - timedelta(days=30)).delete()
        db.commit()
        return n


@celery.task(name="jobs.embed_missing")
def embed_missing(limit: int = 20000):
    done = 0
    with SessionLocal() as db:
        while done < limit:
            rows = db.query(Job).filter(Job.vector.is_(None), Job.is_active.is_(True)).order_by(Job.id).limit(BATCH).all()
            if not rows:
                break
            try:
                # title and skills first: bge reads about 512 tokens
                vectors = embeddings.embed([f"{j.title}. {', '.join((j.skills_required or [])[:20])}. {(j.description or '')[:700]}" for j in rows])
            except embeddings.EmbeddingUnavailable as exc:
                logger.error(f"job embeddings skipped: {exc}")
                break
            for job, vector in zip(rows, vectors):
                job.vector = vector
            db.commit()
            done += len(rows)
    return done


@celery.task(name="jobs.notify_matches")
def notify_matches():
    """One notification a day to users with job alerts on, only when there are new strong matches."""
    from app.modules.jobs.service import recommend
    sent = 0
    with SessionLocal() as db:
        users = {uid for uid, in db.query(Resume.user_id).distinct()}
        muted = {uid for uid, in db.query(UserSettings.user_id).filter(UserSettings.job_alerts.is_(False))}
        since = datetime.utcnow() - timedelta(days=1)
        for user_id in users - muted:
            resume = db.query(Resume).filter(Resume.user_id == user_id, Resume.stage == "completed", Resume.document.isnot(None)).order_by(Resume.updated_at.desc()).first()
            if resume is None:
                continue
            fresh = [m for m in recommend(db, resume, 20)["jobs"] if m["score"] >= 60 and m["created_at"] >= since.isoformat()]
            if fresh:
                notify(db, user_id, "New job matches", f"{len(fresh)} new job(s) match “{resume.title}”, for example {fresh[0]['title']} at {fresh[0]['company']}.",
                       "info", "/app/jobs/recommended")
                sent += 1
    return sent
