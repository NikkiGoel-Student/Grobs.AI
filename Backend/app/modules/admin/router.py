"""Admin: real numbers only. Anything that cannot be measured is null, never a placeholder."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.database.session import get_db
from app.models import Job, JobApplication, JobSourceRun, Resume, User, UserSubscription
from app.utils.dependencies import get_current_admin_user as admin_user

router = APIRouter(prefix="/api/admin", tags=["Admin"], dependencies=[Depends(admin_user)])
logger = get_logger(__name__)


def _percentile(values, p):
    return sorted(values)[min(len(values) - 1, int(p * len(values)))] if values else None


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    week = datetime.utcnow() - timedelta(days=7)
    count = lambda model, *f: db.query(func.count(model.id)).filter(*f).scalar()
    stages = dict(db.query(Resume.stage, func.count(Resume.id)).group_by(Resume.stage).all())
    recent = db.query(Resume.stage, Resume.processing_ms).filter(Resume.file_path.isnot(None), Resume.created_at >= week).all()
    done = [ms for st, ms in recent if st == "completed" and ms]
    failed, finished = sum(st == "failed" for st, _ in recent), sum(st in ("failed", "completed") for st, _ in recent)
    errors = db.query(Resume.stage_error, func.count(Resume.id)).filter(Resume.stage == "failed").group_by(Resume.stage_error).order_by(func.count(Resume.id).desc()).limit(5).all()
    return {
        "users": {"total": count(User), "new_7d": count(User, User.created_at >= week), "verified": count(User, User.email_verified_at.isnot(None)),
                  "inactive": count(User, User.is_active.is_(False))},
        "resumes": {"total": count(Resume), "new_7d": count(Resume, Resume.created_at >= week), "by_stage": stages},
        "pipeline": {"uploads_7d": len(recent), "failure_rate": round(100 * failed / finished, 1) if finished else None,
                     "p50_ms": _percentile(done, 0.5), "p95_ms": _percentile(done, 0.95), "errors": [{"message": m, "count": c} for m, c in errors]},
        "jobs": {"active": count(Job, Job.is_active.is_(True)), "total": count(Job), "without_vector": count(Job, Job.is_active.is_(True), Job.vector.is_(None))},
        "applications": {"total": count(JobApplication), "new_7d": count(JobApplication, JobApplication.created_at >= week)},
        "subscriptions": dict(db.query(UserSubscription.status, func.count(UserSubscription.id)).group_by(UserSubscription.status).all()),
    }


@router.get("/health")
def health():
    from app.core.health import readiness
    return readiness()[1]


@router.get("/job-sources")
def job_sources(db: Session = Depends(get_db)):
    latest = db.query(func.max(JobSourceRun.id)).group_by(JobSourceRun.source)
    rows = db.query(JobSourceRun).filter(JobSourceRun.id.in_(latest)).order_by(JobSourceRun.source).all()
    return [{"source": r.source, "status": r.status, "error": r.error, "found": r.found, "added": r.added, "finished_at": r.finished_at.isoformat() + "Z"} for r in rows]


@router.post("/job-sources/ingest", status_code=202)
def ingest():
    from app.modules.jobs.tasks import ingest as task
    task.delay()
    return {"message": "Ingestion queued"}


@router.get("/users")
def users(q: str = Query("", max_length=100), page: int = Query(1, ge=1), size: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    query = db.query(User)
    if q:
        query = query.filter(or_(User.email.ilike(f"%{q}%"), User.full_name.ilike(f"%{q}%")))
    total = query.count()
    rows = query.order_by(User.id.desc()).offset((page - 1) * size).limit(size).all()
    counts = dict(db.query(Resume.user_id, func.count(Resume.id)).filter(Resume.user_id.in_([u.id for u in rows])).group_by(Resume.user_id).all())
    return {"total": total, "page": page, "size": size, "users": [
        {"id": u.id, "email": u.email, "full_name": u.full_name, "is_active": u.is_active, "is_admin": u.is_admin, "verified": bool(u.email_verified_at),
         "created_at": u.created_at.isoformat() + "Z", "resumes": counts.get(u.id, 0)} for u in rows]}


@router.post("/users/{user_id}/{action}")
def set_active(user_id: int, action: str, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    if action not in ("activate", "deactivate"):
        raise HTTPException(404, "Unknown action")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    if user.id == admin.id:
        raise HTTPException(409, "You cannot change your own account here.")
    user.is_active = action == "activate"
    db.commit()
    logger.info(f"admin {admin.id}: {action} user {user.id}")
    return {"id": user.id, "is_active": user.is_active}


@router.get("/resumes")
def resumes(stage: str = Query("", max_length=20), page: int = Query(1, ge=1), size: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    """Pipeline view. Titles and contents are personal data and are not shown."""
    query = db.query(Resume)
    if stage:
        query = query.filter(Resume.stage == stage)
    return {"total": query.count(), "page": page, "size": size, "resumes": [
        {"id": r.id, "user_id": r.user_id, "stage": r.stage, "stage_error": r.stage_error, "processing_ms": r.processing_ms, "parser_version": r.parser_version,
         "created_at": r.created_at.isoformat() + "Z"} for r in query.order_by(Resume.id.desc()).offset((page - 1) * size).limit(size).all()]}
