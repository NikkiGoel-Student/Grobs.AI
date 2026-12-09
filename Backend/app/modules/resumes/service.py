"""Resume storage: create, read, update, versions, delete. The router and the worker share it."""
import json
from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.integrations.cloud_storage import cloud_storage_service as storage
from app.models import Resume, ResumeCorrection, ResumeEmbedding, ResumeVersion, User
from app.modules.resumes.schema import ResumeDocument
from app.modules.resumes.score import ats_score
from app.utils.encryption import encrypt

logger = get_logger(__name__)

TERMINAL = ("completed", "failed")
MAX_VERSIONS = 50


def get(db: Session, user_id: int, resume_id: int) -> Optional[Resume]:
    return db.query(Resume).filter(Resume.id == resume_id, Resume.user_id == user_id).first()


def list_for(db: Session, user_id: int) -> List[Resume]:
    return db.query(Resume).filter(Resume.user_id == user_id).order_by(Resume.updated_at.desc()).all()


def create_from_upload(db: Session, user: User, content: bytes, filename: str, content_type: str,
                       title: Optional[str], target_role: Optional[str]) -> Resume:
    stored = storage.upload_resume(user.id, content, filename, content_type)
    resume = Resume(user_id=user.id, title=(title or filename)[:200], target_role=target_role, filename=filename,
                    file_path=stored.key, stage="queued")
    db.add(resume)
    db.commit()
    return resume


def create_from_document(db: Session, user: User, doc: ResumeDocument, title: Optional[str], target_role: Optional[str],
                         template: str = "classic", label: str = "Created") -> Resume:
    resume = Resume(user_id=user.id, title=(title or doc.basics.headline or doc.basics.name or "Untitled resume")[:200],
                    target_role=target_role, template_name=template, stage="queued", confirmed_at=datetime.utcnow())
    resume.set_document(doc)
    resume.ats_score = None if doc.is_empty() else ats_score(doc)["score"]
    db.add(resume)
    db.flush()
    add_version(db, resume, label)
    db.commit()
    return resume


def add_version(db: Session, resume: Resume, label: str) -> ResumeVersion:
    last = db.query(ResumeVersion).filter(ResumeVersion.resume_id == resume.id).order_by(ResumeVersion.version_number.desc()).first()
    version = ResumeVersion(resume_id=resume.id, version_number=(last.version_number if last else 0) + 1, version_label=label[:120],
                            document=resume.document, ats_score=resume.ats_score)
    db.add(version)
    old = db.query(ResumeVersion.id).filter(ResumeVersion.resume_id == resume.id).order_by(ResumeVersion.version_number.desc()).offset(MAX_VERSIONS).all()
    if old:
        db.query(ResumeVersion).filter(ResumeVersion.id.in_([i for i, in old])).delete(synchronize_session=False)
    return version


def save_document(db: Session, resume: Resume, doc: ResumeDocument, label: str = "Edited") -> Resume:
    """Store the user's document, score it, keep a version. Text matching is refreshed by the caller's task."""
    resume.set_document(doc)
    resume.ats_score = None if doc.is_empty() else ats_score(doc)["score"]
    resume.updated_at = datetime.utcnow()
    add_version(db, resume, label)
    db.commit()
    return resume


def confirm(db: Session, resume: Resume, doc: ResumeDocument, share: bool) -> Resume:
    """The user finished the review screen: every remaining field counts as confirmed."""
    parsed = resume.get_document() or ResumeDocument()
    doc.confidence = {}
    if parsed.model_dump(exclude={"confidence"}) != doc.model_dump(exclude={"confidence"}):
        db.add(ResumeCorrection(resume_id=resume.id, parsed=encrypt(parsed.model_dump_json()), confirmed=encrypt(doc.model_dump_json()),
                                share_consent=share))
    resume.confirmed_at = datetime.utcnow()
    return save_document(db, resume, doc, "Reviewed and confirmed")


def set_embedding(db: Session, resume: Resume, vector, model: str) -> None:
    row = db.query(ResumeEmbedding).filter(ResumeEmbedding.resume_id == resume.id).first() or ResumeEmbedding(resume_id=resume.id)
    row.vector, row.model_name = vector, model
    db.add(row)


def delete(db: Session, resume: Resume) -> None:
    path = resume.file_path
    db.delete(resume)
    db.commit()
    if path:
        # A copy made by "Tailor" has no file; an original file belongs to exactly one resume
        if not db.query(Resume.id).filter(Resume.file_path == path).first():
            try:
                storage.delete_file(path)
            except Exception as exc:
                logger.error(f"Stored file of a deleted resume could not be removed: {type(exc).__name__}")


def summary(resume: Resume) -> dict:
    return {
        "id": resume.id, "title": resume.title, "target_role": resume.target_role, "template_name": resume.template_name or "classic",
        "filename": resume.filename, "has_file": bool(resume.file_path), "stage": resume.stage, "stage_error": resume.stage_error,
        "warning": resume.warning, "ats_score": resume.ats_score, "confirmed": bool(resume.confirmed_at), "processing_ms": resume.processing_ms,
        "created_at": resume.created_at.isoformat() + "Z", "updated_at": resume.updated_at.isoformat() + "Z",
    }


def detail(resume: Resume) -> dict:
    doc = resume.get_document()
    return {**summary(resume), "document": json.loads(doc.model_dump_json()) if doc else None}
