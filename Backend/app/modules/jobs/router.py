from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import Job, JobSourceRun, Resume, SavedJob, User
from app.modules.jobs import geo, service
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/api/jobs", tags=["Jobs"])


@router.get("/search")
def search(q: str = Query("", max_length=200), location: str = Query("", max_length=100), remote: Optional[bool] = None, company: str = Query("", max_length=100),
           job_type: str = Query("", max_length=40), source: str = Query("", max_length=40), days: int = Query(0, ge=0, le=365),
           sort: str = Query("relevance", pattern="^(relevance|date)$"), page: int = Query(1, ge=1, le=200), size: int = Query(20, ge=1, le=50),
           country: str = Query("", pattern="^([A-Za-z]{2})?$"), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    out = service.search(db, q, location, remote, company, job_type, source, days, sort, page, size, country)
    last = db.query(JobSourceRun).filter(JobSourceRun.status == "ok").order_by(JobSourceRun.finished_at.desc()).first()
    saved = {j for j, in db.query(SavedJob.job_id).filter(SavedJob.user_id == user.id)}
    for j in out["jobs"]:
        j["saved"] = j["id"] in saved
    return {**out, "updated_at": last.finished_at.isoformat() + "Z" if last else None}


@router.get("/recommendations")
def recommendations(resume_id: int, limit: int = Query(20, ge=1, le=50), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.id == resume_id, Resume.user_id == user.id).first()
    if resume is None:
        raise HTTPException(404, "Resume not found")
    out = service.recommend(db, resume, limit, service.preferences(db, user, resume.get_document()))
    saved = {j for j, in db.query(SavedJob.job_id).filter(SavedJob.user_id == user.id)}
    for j in out["jobs"]:
        j["saved"] = j["id"] in saved
    return out


@router.get("/countries")
def countries(user: User = Depends(get_current_user)):
    """Countries a preference can name (Q7.3)."""
    return [{"code": c, "name": n} for c, n in sorted(geo.COUNTRIES.items(), key=lambda x: x[1])]


@router.get("/saved")
def saved(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(SavedJob).filter(SavedJob.user_id == user.id, SavedJob.job_id.isnot(None)).order_by(SavedJob.id.desc()).all()
    return [{"id": s.id, "saved_date": s.saved_date.isoformat() + "Z", "job": {**service.job_dict(s.job), "saved": True}} for s in rows if s.job]


@router.get("/{job_id}")
def get_job(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    is_saved = db.query(SavedJob.id).filter(SavedJob.user_id == user.id, SavedJob.job_id == job_id).first() is not None
    return {**service.job_dict(job, full=True), "saved": is_saved}


@router.post("/{job_id}/save", status_code=201)
def save(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if not db.query(SavedJob.id).filter(SavedJob.user_id == user.id, SavedJob.job_id == job_id).first():
        db.add(SavedJob(user_id=user.id, job_id=job_id, job_title=job.title, company=job.company))
        db.commit()
    return {"saved": True}


@router.delete("/{job_id}/save")
def unsave(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(SavedJob).filter(SavedJob.user_id == user.id, SavedJob.job_id == job_id).delete()
    db.commit()
    return {"saved": False}
