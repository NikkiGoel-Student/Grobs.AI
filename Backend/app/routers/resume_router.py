"""
Resume router for managing resumes.
Includes multi-resume support and all resume actions.
"""
import json
import logging
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks, status, Form
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import List, Optional, Any

from app.database.session import get_db
from app.models import User, Resume, ResumeVersion, Notification
from app.utils.dependencies import get_current_user
from app.utils.cache import cache_response
from app.services.resume_service.resume_manager import ResumeManager
from app.services.resume_service.optimizer import ResumeOptimizer
from app.services.job_service.job_matcher import JobMatcher
from app.services.resume_service.resume_pipeline import ResumePipelineService
from app.schemas.resume import (
    ResumeCreate,
    ResumeUpdate,
    ResumeResponse,
    ResumeDetailResponse,
    ATSScoreRequest,
    OptimizeResumeRequest,
    OptimizeResumeResponse,
    ResumeVersionResponse,
    BulkDeleteRequest,
    BulkDeleteResponse,
    ResumeUploadResponse
)
from app.utils.cache import cache_instance
from app.schemas.job import (
    JobMatchResponse,
    JobRecommendationResponse
)

from app.integrations.cloud_storage import cloud_storage_service

from app.workers.celery_app import celery
from app.workers.base_worker import celery_broker_available
from app.core.config import settings
from app.workers.resume_worker import process_resume_parsing, process_ats_analysis, process_resume_full_pipeline, run_full_pipeline_in_process

# Backward compatibility alias
JobRecommender = JobMatcher

router = APIRouter(prefix="/api/resumes", tags=["Resumes"])


# Accepted resume formats: extension -> (magic bytes, content type)
ALLOWED_RESUME_TYPES = {
    ".pdf": (b"%PDF", "application/pdf"),
    ".docx": (b"PK\x03\x04", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
}


async def _read_validated_upload(file: UploadFile) -> tuple:
    """Read an uploaded resume, enforcing size, extension and file signature."""
    import os

    filename = os.path.basename((file.filename or "").replace("\\", "/"))
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_RESUME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported file type. Please upload a PDF or DOCX file."
        )

    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File is too large. Maximum size is {settings.MAX_FILE_SIZE_MB} MB."
        )
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    magic, content_type = ALLOWED_RESUME_TYPES[ext]
    if not content.startswith(magic):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="File content does not match its extension."
        )
    return filename, content, content_type


# ==================== Endpoints ====================

@router.get("", response_model=List[ResumeResponse])
@cache_response(ttl=60)
async def get_resumes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all resumes for current user."""
    manager = ResumeManager(db)
    resumes = manager.get_user_resumes(current_user.id)
    return resumes


@router.post("", response_model=ResumeResponse)
async def create_resume(
    resume_data: ResumeCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new resume."""
    manager = ResumeManager(db)
    resume = manager.create_resume(
        user=current_user,
        resume_data=resume_data.dict()
    )

    # Clear cache for get_resumes
    cache_instance.clear()

    return resume


@router.post("/upload", response_model=ResumeUploadResponse)
async def upload_resume(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    target_role: Optional[str] = Form(None),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Upload a resume PDF file and trigger full async pipeline."""
    logger = logging.getLogger(__name__)
    filename, file_content, content_type = await _read_validated_upload(file)
    try:
        logger.info(f"Upload started: user_id={current_user.id}, size={len(file_content)}, type={content_type}")

        manager = ResumeManager(db)

        # Create resume with file
        resume = manager.create_resume(
            user=current_user,
            resume_data={
                "full_name": "Uploaded Resume",
                "email": current_user.email,
                "title": title or filename,
                "target_role": target_role
            },
            file_content=file_content,
            filename=filename,
            content_type=content_type
        )

        # Trigger FULL pipeline task
        dispatched = False
        if celery and celery_broker_available():
            try:
                # Fire-and-forget background task via Celery
                process_resume_full_pipeline.delay(resume.id, current_user.id)
                dispatched = True
            except Exception as e:
                logger.warning(f"Celery dispatch failed for resume {resume.id}, running in-process: {e}")
        if not dispatched:
            # Fallback to FastAPI BackgroundTasks if Celery is not available
            # This avoids the "asyncio.run() cannot be called from a running event loop" error
            # as BackgroundTasks will run the sync function in a threadpool where asyncio.run() works.
            logger.info(f"Celery unavailable. Using FastAPI BackgroundTasks for resume {resume.id}")
            background_tasks.add_task(run_full_pipeline_in_process, resume.id, current_user.id)

        # Return response with pipeline status
        return {
            "id": resume.id,
            "status": "pipeline_queued",
            "message": f"Resume '{title or filename}' uploaded. Full processing pipeline queued in background.",
            "title": title or filename,
            "pipeline": {
                "resume_id": resume.id,
                "stages_completed": [],
                "success": True,
                "status": "queued",
                "message": "Processing started"
            }
        }

    except ValueError as e:
        logger.error(f"ValueError in upload_resume: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception(f"Unexpected error in upload_resume: {str(e)}")
        raise HTTPException(status_code=500, detail="Error uploading resume. Please try again.")


@router.get("/{resume_id}", response_model=ResumeDetailResponse)
@cache_response(ttl=60)
async def get_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific resume with all details."""
    manager = ResumeManager(db)
    resume = manager.get_resume(resume_id, current_user.id)

    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    # Use our custom from_orm to handle complex fields
    return ResumeDetailResponse.from_orm(resume)

@router.put("/{resume_id}", response_model=ResumeDetailResponse)
async def update_resume(
    resume_id: int,
    resume_data: ResumeUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update a resume."""
    manager = ResumeManager(db)

    # Filter out None values
    update_data = {k: v for k, v in resume_data.dict().items() if v is not None}

    resume = manager.update_resume(resume_id, current_user.id, update_data)

    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    # Clear cache for get_resume and get_resumes endpoints
    cache_instance.clear()

    return ResumeDetailResponse.from_orm(resume)


@router.delete("/{resume_id}")
async def delete_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a resume."""
    manager = ResumeManager(db)
    success = manager.delete_resume(resume_id, current_user.id)

    if not success:
        raise HTTPException(status_code=404, detail="Resume not found")

    return {"message": "Resume deleted successfully"}


@router.post("/{resume_id}/parse")
async def parse_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Parse a resume PDF and extract data."""
    manager = ResumeManager(db)
    result = await manager.parse_resume_file(resume_id, current_user.id)

    if not result:
        raise HTTPException(status_code=400, detail="Could not parse resume")

    return {"message": "Resume parsed successfully", "data": result}


@router.post("/{resume_id}/ats-score")
async def get_ats_score(
    resume_id: int,
    request: Optional[ATSScoreRequest] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get ATS score for a resume."""
    manager = ResumeManager(db)
    resume = manager.get_resume(resume_id, current_user.id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    job_description = request.job_description if request else ""
    result = await manager.get_ats_score(resume_id, current_user.id, job_description)

    if not result:
        raise HTTPException(status_code=400, detail="Could not calculate ATS score")

    return result


@router.post("/{resume_id}/ats-check")
async def ats_check(
    resume_id: int,
    request: Optional[ATSScoreRequest] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Alias for get_ats_score for frontend compatibility."""
    return await get_ats_score(resume_id, request, current_user, db)


@router.post("/{resume_id}/job-match", response_model=JobRecommendationResponse)
async def match_jobs(
    resume_id: int,
    limit: int = 10,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Match resume to jobs (POST version)."""
    manager = ResumeManager(db)
    resume = manager.get_resume(resume_id, current_user.id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    recommender = JobRecommender(db)
    matches = await recommender.match_resume_to_jobs(resume_id, current_user.id, limit)

    return {
        "resume_id": resume_id,
        "recommendations": matches,
        "total": len(matches)
    }


@router.get("/{resume_id}/job-recommendations", response_model=JobRecommendationResponse)
@cache_response(ttl=300)
async def get_job_recommendations(
    resume_id: int,
    limit: int = 10,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get job recommendations for resume (GET version for frontend)."""
    return await match_jobs(resume_id, limit, current_user, db)


@router.post("/{resume_id}/optimize", response_model=OptimizeResumeResponse)
async def optimize_resume(
    resume_id: int,
    request: OptimizeResumeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Optimize a resume using AI."""
    manager = ResumeManager(db)
    resume = manager.get_resume(resume_id, current_user.id)
    if not resume:
        raise HTTPException(
            status_code=404,
            detail=f"Resume with id {resume_id} not found or you don't have access to it"
        )

    # Add debug logging
    logger = logging.getLogger(__name__)
    logger.info(f"Optimizing resume {resume_id}: parsed_data_len={len(resume.parsed_data) if resume.parsed_data else 0}, summary_len={len(resume.summary) if resume.summary else 0}, experience_count={len(resume.experience) if resume.experience else 0}")

    # Validate that the resume has some useful data for optimization
    has_parsed = bool(resume.parsed_data and len(resume.parsed_data) > 20) # Min threshold for JSON
    has_summary = bool(resume.summary and len(resume.summary) > 10)
    has_experience = bool(resume.experience and len(resume.experience) > 0)
    has_skills = bool(resume.skills and len(resume.skills) > 0)
    has_projects = bool(resume.projects and len(resume.projects) > 0)

    if not (has_parsed or has_summary or has_experience or has_skills or has_projects):
        logger.warning(f"Resume {resume_id} has insufficient data for optimization")
        # Try a tiny AI fallback if possible, or fail with clear message
        if request.job_description:
             logger.info(f"Attempting to proceed with job description for empty resume {resume_id}")
             # We let it pass to the optimizer which might be able to generate something
             # from just the JD and target role if any
        else:
            return OptimizeResumeResponse(
                success=False,
                resume_id=resume_id,
                error="Resume has insufficient data for optimization. Please add some experience, skills, or a summary first."
            )

    optimizer = ResumeOptimizer(db)
    try:
        result = await optimizer.optimize_resume(
            resume_id=resume_id,
            user_id=current_user.id,
            optimization_type=request.optimization_type,
            job_description=request.job_description,
            job_id=request.job_id,
            save_as_new=request.save_as_new,
            provider=request.provider
        )

        # Ensure result is a structured response even on failure
        if not result.get("success"):
            error_msg = result.get("error", "Optimization failed")
            return OptimizeResumeResponse(
                success=False,
                resume_id=resume_id,
                error=error_msg
            )

        return result
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.exception(f"Unexpected error during resume optimization for resume {resume_id}")
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred during optimization. Please try again or contact support if the issue persists."
        )


@router.post("/{resume_id}/process-pipeline")
async def process_resume_pipeline(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Run full resume processing pipeline (parse -> embed -> ats-score)."""
    resume = db.query(Resume).filter(Resume.id == resume_id, Resume.user_id == current_user.id).first()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    pipeline = ResumePipelineService(db)

    # Check if we have a file path
    if resume.file_path:
        result = await pipeline.process_resume_upload(resume_id, resume.file_path, current_user.id)
    else:
        # For manually created resumes, we skip parsing but need embeddings and ATS
        # Generate embeddings
        embed_result = pipeline.generate_resume_embeddings(resume_id, current_user.id)
        # Run ATS
        ats_result = await pipeline.run_ats_analysis(resume_id, current_user.id)

        result = {
            "success": embed_result.get("success") and ats_result.get("success"),
            "resume_id": resume_id,
            "stages_completed": ["embeddings", "ats_analysis"] if embed_result.get("success") and ats_result.get("success") else [],
            "errors": []
        }
        if not embed_result.get("success"): result["errors"].append(f"Embed: {embed_result.get('error')}")
        if not ats_result.get("success"): result["errors"].append(f"ATS: {ats_result.get('error')}")

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=f"Pipeline failed: {', '.join(result.get('errors', []))}")

    return result


@router.get("/{resume_id}/pipeline-status")
async def get_pipeline_status(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get the current processing status of a resume pipeline."""
    logger = logging.getLogger(__name__)
    logger.info(f"Pipeline status request for resume {resume_id}, user {current_user.id}")

    pipeline = ResumePipelineService(db)
    status = pipeline.get_pipeline_status(resume_id, current_user.id)

    if status.get("error"):
        logger.warning(f"Pipeline status error for resume {resume_id}: {status['error']}")
        raise HTTPException(status_code=404, detail=status["error"])

    logger.info(f"Pipeline status for resume {resume_id}: progress={status.get('progress', 0)}%, status={status['current_status']}")
    return status


@router.get("/{resume_id}/versions", response_model=List[ResumeVersionResponse])
@cache_response(ttl=300)
async def get_resume_versions(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all versions of a resume."""
    manager = ResumeManager(db)
    versions = manager.get_resume_versions(resume_id, current_user.id)
    return versions


@router.post("/bulk-delete", response_model=BulkDeleteResponse)
async def bulk_delete_resumes(
    request: BulkDeleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Bulk delete multiple resumes for the current user."""
    if not request.ids:
        raise HTTPException(status_code=400, detail="No resume IDs provided")

    manager = ResumeManager(db)
    result = manager.bulk_delete(request.ids, current_user.id)

    message = f"Successfully deleted {result['deleted']} resume(s). {result['failed']} failed."

    return BulkDeleteResponse(
        deleted=result["deleted"],
        failed=result["failed"],
        message=message
    )


@router.get("/{resume_id}/download")
async def download_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Download resume as PDF."""
    manager = ResumeManager(db)
    resume = manager.get_resume(resume_id, current_user.id)

    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    if not resume.file_path:
        raise HTTPException(status_code=400, detail="Resume has no associated file for download")

    try:
        if hasattr(cloud_storage_service.provider, "_get_file_path"):
            import os
            full_path = cloud_storage_service.provider._get_file_path(resume.file_path)
            if not os.path.isfile(full_path):
                raise HTTPException(status_code=404, detail="Resume file not found")
            filename = resume.filename or f"resume_{resume.id}.pdf"
            ext = os.path.splitext(resume.file_path)[1].lower()
            media_type = ALLOWED_RESUME_TYPES.get(ext, (None, "application/octet-stream"))[1]
            return FileResponse(full_path, media_type=media_type, filename=filename)
        else:
            signed_url = cloud_storage_service.get_file_url(resume.file_path)
            from fastapi.responses import RedirectResponse
            return RedirectResponse(signed_url)
    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"Download error for resume {resume_id}: {e}")
        raise HTTPException(status_code=500, detail="Download failed")

@router.get("/{resume_id}/preview")
async def preview_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Preview a resume."""
    return await download_resume(resume_id, current_user, db)
