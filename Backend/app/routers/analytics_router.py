"""Analytics computed from the user's own records. Anything without data is null or an empty list."""
from collections import Counter
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import InterviewSession, JobApplication, Resume, User
from app.modules.resumes import taxonomy
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])
DAYS = {"7d": 7, "30d": 30, "90d": 90, "1y": 365}


@router.get("/user")
def user_analytics(time_range: str = Query("30d", pattern="^(7d|30d|90d|1y)$"), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now, days = datetime.utcnow(), DAYS[time_range]
    since = now - timedelta(days=days)
    apps = db.query(JobApplication).filter(JobApplication.user_id == user.id, JobApplication.created_at >= since).all()
    resumes = db.query(Resume).filter(Resume.user_id == user.id).order_by(Resume.updated_at.desc()).all()
    sessions = db.query(InterviewSession).filter(InterviewSession.user_id == user.id).order_by(InterviewSession.id.desc()).limit(200).all()
    total = len(apps)
    status = Counter(a.status or "applied" for a in apps)
    rate = lambda n: round(100 * n / total, 1) if total else None

    step = 1 if days <= 7 else 7 if days <= 90 else 30
    trend, start = [], since
    while start < now:
        end = min(start + timedelta(days=step), now)
        inside = [a for a in apps if start <= a.created_at < end or (end == now and a.created_at == now)]
        trend.append({"from": start.date().isoformat(), "applications": len(inside), "interviews": sum(a.status in ("interview", "offer") for a in inside),
                      "offers": sum(a.status == "offer" for a in inside)})
        start = end
    scores = [r.ats_score for r in resumes if r.ats_score is not None]
    skills = Counter()
    for r in resumes[:10]:
        doc = r.get_document()
        if doc:
            skills.update(taxonomy.resume_skills(doc))
    activity = [{"type": "application", "title": f"{a.job_title} at {a.company}", "status": a.status, "at": a.created_at.isoformat() + "Z"} for a in apps] + \
        [{"type": "resume", "title": r.title, "status": r.stage, "at": r.updated_at.isoformat() + "Z"} for r in resumes[:10]] + \
        [{"type": "interview", "title": s.job_title or "Interview practice", "status": s.status, "at": s.created_at} for s in sessions[:10]]
    return {"time_range": time_range, "applications": total, "interview_rate": rate(status["interview"] + status["offer"]), "offer_rate": rate(status["offer"]),
            "average_score": round(sum(scores) / len(scores), 1) if scores else None, "resumes": len(resumes),
            "practice_sessions": sum((s.created_at or "") >= since.isoformat() for s in sessions), "by_status": [{"status": k, "count": v} for k, v in status.most_common()],
            "trend": trend, "scores": [{"title": r.title, "score": r.ats_score} for r in resumes if r.ats_score is not None][:8],
            "skills": [{"name": k, "resumes": v} for k, v in skills.most_common(10)],
            "activity": sorted(activity, key=lambda x: x["at"] or "", reverse=True)[:12]}
