"""Profile, settings and dashboard. The email address cannot be changed here: it identifies the account."""
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import InterviewSession, JobApplication, Resume, SavedJob, User, UserSettings
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/api/users", tags=["Users"])
FIELDS = ("full_name", "phone", "location", "title", "linkedin_url", "website", "bio", "experience_level", "avatar_url")


class Profile(BaseModel):
    full_name: Optional[str] = Field(None, max_length=200)
    phone: Optional[str] = Field(None, max_length=60)
    location: Optional[str] = Field(None, max_length=200)
    title: Optional[str] = Field(None, max_length=200)
    linkedin_url: Optional[str] = Field(None, max_length=500)
    website: Optional[str] = Field(None, max_length=500)
    avatar_url: Optional[str] = Field(None, max_length=500)
    bio: Optional[str] = Field(None, max_length=3000)
    experience_level: Optional[str] = Field(None, max_length=40)

    @field_validator("linkedin_url", "website", "avatar_url")
    @classmethod
    def web_only(cls, v):
        if v and ":" in v.split("/")[0] and not v.lower().startswith(("http://", "https://")):
            raise ValueError("Use a web address (https://…)")
        return v


class Settings(BaseModel):
    email_notifications: Optional[bool] = None
    job_alerts: Optional[bool] = None
    job_country: Optional[str] = Field(None, max_length=2)       # "" = take it from my resume
    job_city: Optional[str] = Field(None, max_length=100)
    include_remote: Optional[bool] = None

    @field_validator("job_country")
    @classmethod
    def known_country(cls, v):
        from app.modules.jobs.geo import COUNTRIES
        if v and v.upper() not in COUNTRIES:
            raise ValueError("Choose a country from the list")
        return v.upper() if v else v


def _profile(u: User) -> dict:
    return {"id": u.id, "email": u.email, "is_admin": u.is_admin, "email_verified": bool(u.email_verified_at), "created_at": u.created_at, **{f: getattr(u, f) for f in FIELDS}}


def _settings(db: Session, user: User) -> UserSettings:
    row = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()
    if row is None:
        row = UserSettings(user_id=user.id)
        db.add(row)
        db.commit()
    return row


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return _profile(user)


@router.put("/me")
def update_me(body: Profile, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(user, k, (v or "").strip() or None)
    db.commit()
    return _profile(user)


@router.get("/me/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resumes = db.query(Resume).filter(Resume.user_id == user.id).order_by(Resume.updated_at.desc()).all()
    apps = db.query(JobApplication).filter(JobApplication.user_id == user.id).order_by(JobApplication.id.desc()).all()
    scores = [r.ats_score for r in resumes if r.ats_score is not None]
    by_status: dict = {}
    for a in apps:
        by_status[a.status] = by_status.get(a.status, 0) + 1
    from app.modules.resumes.service import summary
    return {"resumes": len(resumes), "average_score": round(sum(scores) / len(scores), 1) if scores else None, "applications": len(apps), "by_status": by_status,
            "saved_jobs": db.query(SavedJob).filter(SavedJob.user_id == user.id).count(),
            "practice_sessions": db.query(InterviewSession).filter(InterviewSession.user_id == user.id).count(),
            "latest_resumes": [summary(r) for r in resumes[:4]],
            "latest_applications": [{"id": a.id, "job_title": a.job_title, "company": a.company, "status": a.status, "applied_date": a.applied_date} for a in apps[:5]]}


def _settings_out(db: Session, user: User, s: UserSettings) -> dict:
    from app.modules.jobs.service import preferences
    latest = db.query(Resume).filter(Resume.user_id == user.id).order_by(Resume.updated_at.desc()).first()
    prefs = preferences(db, user, latest.get_document() if latest else None)
    return {"email_notifications": s.email_notifications, "job_alerts": s.job_alerts, "job_country": s.job_country or "", "job_city": s.job_city or "",
            "include_remote": s.include_remote, "job_preferences": prefs}


@router.get("/me/settings")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _settings_out(db, user, _settings(db, user))


@router.put("/me/settings")
def put_settings(body: Settings, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _settings(db, user)
    for k, v in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(s, k, (v.strip() or None) if isinstance(v, str) else v)
    db.commit()
    return _settings_out(db, user, s)
