"""
Resume pipeline (R1.6): extract -> parse -> embed -> score.

A Celery chain; each step writes `stage` to the database and pushes it to the browser. A run always
ends as `completed` or `failed` with a message. Embedding is the only optional step: when the model
is unavailable the run completes with a visible warning.
"""
import os
import time
from dataclasses import asdict
from datetime import datetime, timedelta

from celery import chain

from app.ai import embeddings
from app.core.config import settings
from app.core.logging import get_logger
from app.database.session import SessionLocal
from app.integrations.cloud_storage import cloud_storage_service as storage
from app.models import Resume, User, UserSettings
from app.modules.notifications.service import notify, publish
from app.modules.resumes import service
from app.modules.resumes.extract import Extracted, ExtractionError, Line, extract
from app.modules.resumes.parse import PARSER_VERSION, parse
from app.modules.resumes.schema import ResumeDocument
from app.modules.resumes.score import ats_score
from app.utils.encryption import decrypt, encrypt
from app.workers.celery_app import celery

logger = get_logger(__name__)

NO_MATCHING = "Text matching is not available right now, so job recommendations use skills only."
UNEXPECTED = "Something went wrong while processing this file. Please retry."
STUCK_AFTER = timedelta(minutes=5)


def _stage(db, resume: Resume, stage: str, error: str = None) -> None:
    resume.stage, resume.stage_error = stage, error
    db.commit()
    publish(resume.user_id, "resume_stage", {"id": resume.id, "stage": stage, "stage_error": error, "warning": resume.warning,
                                             "ats_score": resume.ats_score})


def _fail(resume_id: int, message: str) -> None:
    with SessionLocal() as db:
        resume = db.get(Resume, resume_id)
        if resume and resume.stage != "failed":
            _stage(db, resume, "failed", message)
            notify(db, resume.user_id, "Resume could not be processed", f"“{resume.title}”: {message}", "error", f"/app/resumes/{resume.id}")


def _step(name):
    """Register a chain step. A failed or deleted resume stops the chain without retrying forever."""
    def wrap(fn):
        @celery.task(name=f"resumes.{name}", bind=True, soft_time_limit=90, time_limit=120, max_retries=0)
        def task(self, payload):
            if not payload:
                return None
            try:
                with SessionLocal() as db:
                    resume = db.get(Resume, payload["id"])
                    if resume is None or resume.stage == "failed":
                        return None
                    return fn(db, resume, payload)
            except ExtractionError as exc:
                _fail(payload["id"], str(exc))
            except Exception:
                logger.exception(f"resume {payload['id']}: step {name} failed")
                _fail(payload["id"], UNEXPECTED)
            return None
        return task
    return wrap


@_step("extract")
def extract_step(db, resume, payload):
    _stage(db, resume, "extracting")
    path, temporary = _local_file(resume.file_path)
    try:
        result = extract(path)
    finally:
        if temporary:
            os.unlink(path)
    # the text is personal data: it crosses the queue encrypted
    import json
    payload["text"] = encrypt(json.dumps({"lines": [asdict(l) for l in result.lines], "links": result.links, "pages": result.pages,
                                          "columns": result.columns, "ocr": result.ocr}))
    return payload


def _parse(db, resume, source: Extracted):
    """AI parsing for paid plans when it is enabled (AI.2); the rule-based parser otherwise, labelled in parser_version."""
    from app.ai import AIError, available
    if available() and settings.AI_PARSING:
        from app.modules.billing.service import current
        if current(db, db.get(User, resume.user_id))[1].code != "free":
            import asyncio
            from app.modules.resumes import ai_assist
            try:
                return asyncio.run(ai_assist.parse(resume.user_id, source.text)), f"ai:{settings.AI_MODEL}"
            except AIError as exc:
                logger.warning(f"resume {resume.id}: AI parsing {exc.status.value}, using rules")
    return parse(source), PARSER_VERSION


@_step("parse")
def parse_step(db, resume, payload):
    import json
    _stage(db, resume, "parsing")
    raw = json.loads(decrypt(payload.pop("text")))
    source = Extracted([Line(**l) for l in raw["lines"]], raw["links"], raw["pages"], raw["columns"], raw["ocr"])
    doc, resume.parser_version = _parse(db, resume, source)
    if doc.is_empty() and not doc.basics.email:
        raise ExtractionError("This file does not look like a resume: no experience, education or skills were found.")
    if raw["ocr"]:
        doc.confidence = {k: min(v, 0.6) for k, v in doc.confidence.items()}
    resume.set_document(doc)
    db.commit()
    return payload


@_step("embed")
def embed_step(db, resume, payload):
    if resume.stage != "completed":
        _stage(db, resume, "embedding")
    doc = resume.get_document() or ResumeDocument()
    vector = embeddings.embed_one(doc.text()) if not doc.is_empty() else None
    if vector:
        service.set_embedding(db, resume, vector, embeddings.MODEL)
        resume.warning = None
    else:
        resume.warning = None if doc.is_empty() else NO_MATCHING
    db.commit()
    return payload


@_step("score")
def score_step(db, resume, payload):
    if resume.stage != "completed":
        _stage(db, resume, "scoring")
    doc = resume.get_document() or ResumeDocument()
    resume.ats_score = None if doc.is_empty() else ats_score(doc)["score"]
    if payload.get("upload"):
        resume.processing_ms = int(1000 * (time.time() - payload["t0"]))
        service.add_version(db, resume, "Parsed from file")
    _stage(db, resume, "completed")
    if payload.get("upload"):
        low = sum(v < 0.6 for v in (resume.get_document() or ResumeDocument()).confidence.values())
        notify(db, resume.user_id, "Resume ready", f"“{resume.title}” was processed." + (f" Please check {low} field(s)." if low else ""),
               "success", f"/app/resumes/{resume.id}/review")
        _ready_email(db, resume)
    return None


def _ready_email(db, resume) -> None:
    prefs = db.query(UserSettings).filter(UserSettings.user_id == resume.user_id).first()
    if prefs is None or prefs.email_notifications:
        from app.workers.email import send_email
        user = db.get(User, resume.user_id)
        send_email.delay(user.email, "resume_ready", {"name": user.full_name or "", "title": resume.title, "resume_id": resume.id})


def _local_file(key: str):
    """Path of the stored file; downloaded to a temporary file when storage is remote."""
    provider = storage.provider
    if hasattr(provider, "_get_file_path"):
        path = provider._get_file_path(key)
        if not os.path.isfile(path):
            raise ExtractionError("The uploaded file is no longer available. Please upload it again.")
        return path, False
    import tempfile
    fd, path = tempfile.mkstemp(suffix=os.path.splitext(key)[1])
    with os.fdopen(fd, "wb") as fh:
        fh.write(storage.download_file(key))
    return path, True


def start_upload(resume_id: int) -> None:
    chain(extract_step.s({"id": resume_id, "upload": True, "t0": time.time()}), parse_step.s(), embed_step.s(), score_step.s()).apply_async()


def start_refresh(resume_id: int) -> None:
    """After an edit: recompute the vector and the score."""
    chain(embed_step.s({"id": resume_id}), score_step.s()).apply_async()


@celery.task(name="resumes.sweep_stuck")
def sweep_stuck():
    """Every async status ends: a run whose worker died is marked failed so the UI can offer Retry."""
    with SessionLocal() as db:
        stuck = db.query(Resume.id).filter(Resume.stage.notin_(service.TERMINAL), Resume.updated_at < datetime.utcnow() - STUCK_AFTER).all()
    for (resume_id,) in stuck:
        _fail(resume_id, "Processing did not finish in time. Please retry.")
    return len(stuck)


if settings.ENVIRONMENT.lower() != "testing":
    from celery.signals import worker_process_init, worker_ready

    def _warm(**_):
        try:
            embeddings.load()
        except embeddings.EmbeddingUnavailable:
            pass      # already logged; runs complete with a warning

    worker_process_init.connect(_warm, weak=False)   # prefork
    worker_ready.connect(_warm, weak=False)          # solo (Windows)
