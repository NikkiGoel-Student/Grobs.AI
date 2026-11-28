"""
Applications router for job application tracking.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database.session import get_db
from app.models import User, JobApplication, Notification, Resume
from app.services.resume_service.feedback_service import get_feedback_service
from app.schemas.application import (
    ApplicationCreate,
    ApplicationUpdate,
    ApplicationResponse
)
from app.utils.dependencies import get_current_user
from datetime import datetime

router = APIRouter(prefix="/api/applications", tags=["Applications"])


# ==================== Endpoints ====================

@router.get("", response_model=List[ApplicationResponse])
async def get_applications(
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all applications for current user."""
    query = db.query(JobApplication).filter(JobApplication.user_id == current_user.id)

    if status_filter:
        query = query.filter(JobApplication.status == status_filter)

    applications = query.order_by(JobApplication.created_at.desc()).all()
    return applications


@router.post("", response_model=ApplicationResponse)
async def create_application(
    application: ApplicationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new job application."""
    if application.resume_id is not None:
        owned = db.query(Resume.id).filter(
            Resume.id == application.resume_id, Resume.user_id == current_user.id
        ).first()
        if not owned:
            raise HTTPException(status_code=404, detail="Resume not found")

    new_application = JobApplication(
        user_id=current_user.id,
        job_id=application.job_id,
        resume_id=application.resume_id,
        job_title=application.job_title,
        company=application.company,
        status=application.status,
        notes=application.notes,
        applied_date=datetime.now().isoformat()
    )

    db.add(new_application)
    db.commit()
    db.refresh(new_application)

    # Record feedback for the application
    try:
        feedback_service = get_feedback_service(db=db)
        resume = db.query(Resume).filter(Resume.id == application.resume_id).first()
        ats_score = resume.ats_score if resume else 50

        feedback_service.record_application(
            resume_id=application.resume_id,
            user_id=current_user.id,
            ats_score=ats_score or 50,
            job_description=application.job_title, # Fallback to title
        )
    except Exception as e:
        # Don't fail the request if feedback recording fails
        print(f"Failed to record application feedback: {e}")

    # Create notification
    notif = Notification(
        user_id=current_user.id,
        title="Application Submitted",
        message=f"You applied to {application.job_title} at {application.company}",
        type="success",
        action_url="/app/applications"
    )
    db.add(notif)
    db.commit()

    return new_application


@router.get("/{application_id}", response_model=ApplicationResponse)
async def get_application(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific application."""
    application = db.query(JobApplication).filter(
        JobApplication.id == application_id,
        JobApplication.user_id == current_user.id
    ).first()

    if not application:
        raise HTTPException(status_code=404, detail="Application not found")

    return application


@router.put("/{application_id}", response_model=ApplicationResponse)
async def update_application(
    application_id: int,
    update_data: ApplicationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update an application."""
    application = db.query(JobApplication).filter(
        JobApplication.id == application_id,
        JobApplication.user_id == current_user.id
    ).first()

    if not application:
        raise HTTPException(status_code=404, detail="Application not found")

    # Update fields
    if update_data.status is not None:
        old_status = application.status
        application.status = update_data.status

        # Record outcome feedback if status changed to interview, offer, or rejected
        if update_data.status != old_status and update_data.status in ("interview", "offer", "rejected"):
            try:
                feedback_service = get_feedback_service(db=db)
                resume = db.query(Resume).filter(Resume.id == application.resume_id).first()
                ats_score = resume.ats_score if resume else 50

                feedback_service.record_outcome(
                    resume_id=application.resume_id,
                    user_id=current_user.id,
                    ats_score=ats_score or 50,
                    outcome=update_data.status
                )
            except Exception as e:
                print(f"Failed to record outcome feedback: {e}")

    if update_data.notes is not None:
        application.notes = update_data.notes
    if update_data.next_step is not None:
        application.next_step = update_data.next_step
    if update_data.follow_up_date is not None:
        application.follow_up_date = update_data.follow_up_date

    application.updated_at = datetime.now()

    db.commit()
    db.refresh(application)

    return application


@router.delete("/{application_id}")
async def delete_application(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete an application."""
    application = db.query(JobApplication).filter(
        JobApplication.id == application_id,
        JobApplication.user_id == current_user.id
    ).first()

    if not application:
        raise HTTPException(status_code=404, detail="Application not found")

    db.delete(application)
    db.commit()

    return {"message": "Application deleted successfully"}


@router.get("/stats/summary")
async def get_application_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get application statistics."""
    applications = db.query(JobApplication).filter(
        JobApplication.user_id == current_user.id
    ).all()

    total = len(applications)

    status_counts = {}
    for app in applications:
        status_counts[app.status] = status_counts.get(app.status, 0) + 1

    return {
        "total": total,
        "by_status": status_counts
    }

