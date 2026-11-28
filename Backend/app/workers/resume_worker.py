"""
Background worker for resume processing tasks.
Celery task for full pipeline + individual stages.
"""
import logging
from typing import Optional
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.database.session import SessionLocal
from app.workers.celery_app import celery
from app.services.resume_service.resume_pipeline import ResumePipelineService
from app.services.resume_service.resume_manager import ResumeManager
from app.services.resume_service.optimizer import ResumeOptimizer

def _run_full_pipeline(resume_id: int, user_id: int) -> None:
    """Full resume pipeline (parse -> embed -> ATS -> match). Raises on failure."""
    import asyncio
    from app.models.resume import Resume

    db = SessionLocal()
    try:
        resume = db.query(Resume).filter(Resume.id == resume_id, Resume.user_id == user_id).first()
        if not resume or not resume.file_path:
            raise ValueError(f"Resume {resume_id} not found or no file_path")

        pipeline = ResumePipelineService(db)
        # process_resume_upload is async; tasks run in a sync context (Celery worker or threadpool)
        result = asyncio.run(pipeline.process_resume_upload(resume_id, resume.file_path, user_id))

        if not result.get("success"):
            raise ValueError(f"Pipeline failed: {result.get('errors')}")
        logger.info(f"Pipeline complete for resume {resume_id}")
    finally:
        db.close()


def run_full_pipeline_in_process(resume_id: int, user_id: int) -> None:
    """
    In-process fallback (FastAPI BackgroundTasks) when no Celery broker is reachable.
    Failures are logged, never raised: there is no caller to receive them and no broker to retry with.
    """
    logger.info(f"Running resume pipeline in-process for resume {resume_id}")
    try:
        _run_full_pipeline(resume_id, user_id)
    except Exception as e:
        logger.error(f"In-process pipeline failed for resume {resume_id}: {e}", exc_info=True)


if celery:
    @celery.task(bind=True, name='resume_worker.process_full_pipeline', max_retries=3)
    def process_resume_full_pipeline(self, resume_id: int, user_id: int):
        """Celery task: Full resume pipeline, retried on failure."""
        logger.info(f"Celery task: Starting full pipeline for resume {resume_id}")
        try:
            _run_full_pipeline(resume_id, user_id)
        except Exception as e:
            logger.error(f"Pipeline Celery task failed for resume {resume_id}: {str(e)}")
            raise self.retry(exc=e, countdown=30)
else:
    process_resume_full_pipeline = run_full_pipeline_in_process


def process_resume_parsing(resume_id: int, user_id: int):
    """Background task to parse a resume PDF."""
    db = SessionLocal()
    try:
        logger.info(f"Starting resume parsing for resume {resume_id}")
        manager = ResumeManager(db)
        import asyncio
        result = asyncio.run(manager.parse_resume_file(resume_id, user_id))
        if result:
            logger.info(f"Successfully parsed resume {resume_id}")
        else:
            logger.warning(f"Failed to parse resume {resume_id}")
    except Exception as e:
        logger.error(f"Error parsing resume {resume_id}: {str(e)}")
    finally:
        db.close()


def process_ats_analysis(resume_id: int, user_id: int, job_description: str = ""):
    """Background task to calculate ATS score."""
    db = SessionLocal()
    try:
        logger.info(f"Starting ATS analysis for resume {resume_id}")
        manager = ResumeManager(db)
        import asyncio
        result = asyncio.run(manager.get_ats_score(resume_id, user_id, job_description))
        if result:
            logger.info(f"ATS score calculated for resume {resume_id}: {result.get('overall_score')}")
        else:
            logger.warning(f"Failed to calculate ATS score for resume {resume_id}")
    except Exception as e:
        logger.error(f"Error in ATS analysis for resume {resume_id}: {str(e)}")
    finally:
        db.close()


def process_resume_optimization(resume_id: int, user_id: int, optimization_type: str = "comprehensive", job_description: str = ""):
    """Background task to optimize a resume."""
    db = SessionLocal()
    try:
        logger.info(f"Starting AI-powered resume optimization for resume {resume_id}")
        optimizer = ResumeOptimizer(db)
        import asyncio
        result = asyncio.run(optimizer.optimize_resume(
            resume_id=resume_id,
            user_id=user_id,
            optimization_type=optimization_type,
            job_description=job_description
        ))
        
        if result.get("success"):
            from app.models import Resume
            resume = db.query(Resume).filter(Resume.id == resume_id, Resume.user_id == user_id).first()
            if resume:
                resume.status = "optimized"
                db.commit()
                logger.info(f"Resume {resume_id} successfully optimized by AI")
        else:
            logger.error(f"AI Optimization failed for resume {resume_id}: {result.get('error')}")
    except Exception as e:
        logger.error(f"Error in AI optimization worker for resume {resume_id}: {str(e)}")
    finally:
        db.close()

# Add .delay() mock to functions when celery is not available
if not celery:
    def add_delay_mock(func):
        def delay(*args, **kwargs):
            """Sync fallback for .delay() - runs in background thread if loop is running."""
            import asyncio
            try:
                loop = asyncio.get_running_loop()
                # Run sync function in threadpool to avoid blocking event loop
                # This also allows the internal asyncio.run() to work
                import functools
                return loop.run_in_executor(None, functools.partial(func, *args, **kwargs))
            except RuntimeError:
                # No loop running, just call sync
                return func(*args, **kwargs)
        func.delay = delay
        return func

    process_resume_full_pipeline = add_delay_mock(run_full_pipeline_in_process)
    process_resume_parsing = add_delay_mock(process_resume_parsing)
    process_ats_analysis = add_delay_mock(process_ats_analysis)
    process_resume_optimization = add_delay_mock(process_resume_optimization)
