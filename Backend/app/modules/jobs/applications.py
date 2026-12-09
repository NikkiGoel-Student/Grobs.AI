"""Application tracker."""
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import Job, JobApplication, Resume, User
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/api/applications", tags=["Applications"])
Status = Literal["applied", "reviewing", "interview", "offer", "rejected", "withdrawn"]


class Base(BaseModel):
    notes: Optional[str] = Field(None, max_length=5000)
    next_step: Optional[str] = Field(None, max_length=300)
    applied_date: Optional[str] = None
    follow_up_date: Optional[str] = None
    resume_id: Optional[int] = None

    @field_validator("applied_date", "follow_up_date")
    @classmethod
    def iso(cls, v):
        if v:
            date.fromisoformat(v[:10])
            return v[:10]
        return v or None


class Create(Base):
    job_title: str = Field(min_length=1, max_length=300)
    company: str = Field(min_length=1, max_length=200)
    job_id: Optional[int] = None
    status: Status = "applied"


class Update(Base):
    job_title: Optional[str] = Field(None, min_length=1, max_length=300)
    company: Optional[str] = Field(None, min_length=1, max_length=200)
    status: Optional[Status] = None


def _row(a: JobApplication) -> dict:
    return {"id": a.id, "job_id": a.job_id, "resume_id": a.resume_id, "job_title": a.job_title, "company": a.company, "status": a.status,
            "applied_date": a.applied_date and a.applied_date[:10], "follow_up_date": a.follow_up_date and a.follow_up_date[:10], "notes": a.notes, "next_step": a.next_step,
            "job_link": a.job.job_link if a.job else None, "created_at": a.created_at and a.created_at.isoformat() + "Z",
            "updated_at": a.updated_at and a.updated_at.isoformat() + "Z"}


def _own(application_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> JobApplication:
    row = db.query(JobApplication).filter(JobApplication.id == application_id, JobApplication.user_id == user.id).first()
    if row is None:
        raise HTTPException(404, "Application not found")
    return row


def _check_refs(db, user, body):
    if body.resume_id and not db.query(Resume.id).filter(Resume.id == body.resume_id, Resume.user_id == user.id).first():
        raise HTTPException(404, "Resume not found")
    if getattr(body, "job_id", None) and db.get(Job, body.job_id) is None:
        raise HTTPException(404, "Job not found")


@router.get("")
def list_applications(status: Optional[Status] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(JobApplication).filter(JobApplication.user_id == user.id)
    return [_row(a) for a in (q.filter(JobApplication.status == status) if status else q).order_by(JobApplication.id.desc()).all()]


@router.post("", status_code=201)
def create(body: Create, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _check_refs(db, user, body)
    if body.job_id:
        old = db.query(JobApplication).filter(JobApplication.user_id == user.id, JobApplication.job_id == body.job_id).first()
        if old:
            raise HTTPException(409, "You are already tracking this job.")
    row = JobApplication(user_id=user.id, **{**body.model_dump(), "applied_date": body.applied_date or date.today().isoformat()})
    db.add(row)
    db.commit()
    return _row(row)


@router.get("/{application_id}")
def get_one(row: JobApplication = Depends(_own)):
    return _row(row)


@router.put("/{application_id}")
def update(body: Update, row: JobApplication = Depends(_own), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _check_refs(db, user, body)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is None and k in ("job_title", "company", "status"):
            continue
        setattr(row, k, v)
    db.commit()
    return _row(row)


@router.delete("/{application_id}")
def delete(row: JobApplication = Depends(_own), db: Session = Depends(get_db)):
    db.delete(row)
    db.commit()
    return {"message": "Application deleted"}
