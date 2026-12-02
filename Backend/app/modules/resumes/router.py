"""Resume API. Endpoints are sync functions, so FastAPI runs them in its thread pool (nothing blocks the event loop)."""
import os
import re
import zipfile
from io import BytesIO
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import embeddings
from app.core.config import settings
from app.database.session import get_db
from app.integrations.cloud_storage import cloud_storage_service as storage
from app.models import Job, Resume, ResumeVersion, User
from app.modules.billing.service import require_quota
from app.modules.resumes import render, service, tasks
from app.modules.resumes.schema import ResumeDocument
from app.modules.resumes.score import ats_score, job_match, suggestions, tailor
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/api/resumes", tags=["Resumes"])

TYPES = {
    ".pdf": (b"%PDF", "application/pdf"),
    ".docx": (b"PK\x03\x04", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
}
MAX_UNZIPPED = 60 * 1024 * 1024


class CreateBody(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    target_role: Optional[str] = Field(None, max_length=200)
    template_name: str = "classic"
    document: ResumeDocument


class UpdateBody(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    target_role: Optional[str] = Field(None, max_length=200)
    template_name: Optional[str] = None
    document: Optional[ResumeDocument] = None
    label: Optional[str] = Field(None, max_length=120)


class ConfirmBody(BaseModel):
    document: ResumeDocument
    share_consent: bool = False


class JobText(BaseModel):
    job_description: Optional[str] = Field(None, max_length=30000)
    job_id: Optional[int] = None


class TailorBody(JobText):
    confirmed_skills: List[str] = Field(default_factory=list, max_length=50)
    save: bool = False


class Ids(BaseModel):
    ids: List[int] = Field(min_length=1, max_length=100)


def owned(resume_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Resume:
    resume = service.get(db, user.id, resume_id)
    if resume is None:
        raise HTTPException(404, "Resume not found")
    return resume


def _document(resume: Resume) -> ResumeDocument:
    doc = resume.get_document()
    if doc is None:
        raise HTTPException(409, "This resume has not been processed yet." if resume.stage != "failed" else resume.stage_error or "Processing failed.")
    return doc


def _template(name: Optional[str]) -> Optional[str]:
    if name is not None and name not in render.TEMPLATES:
        raise HTTPException(422, "Unknown template")
    return name


async def _read_upload(file: UploadFile):
    filename = os.path.basename((file.filename or "").replace("\\", "/"))
    ext = os.path.splitext(filename)[1].lower()
    if ext not in TYPES:
        raise HTTPException(415, "Unsupported file type. Please upload a PDF or DOCX file.")
    limit = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, f"File is too large. Maximum size is {settings.MAX_FILE_SIZE_MB} MB.")
    if not content:
        raise HTTPException(400, "Uploaded file is empty.")
    magic, content_type = TYPES[ext]
    if not content.startswith(magic):
        raise HTTPException(415, "File content does not match its extension.")
    if ext == ".docx":
        try:
            with zipfile.ZipFile(BytesIO(content)) as z:
                if "word/document.xml" not in z.namelist():
                    raise HTTPException(415, "File content does not match its extension.")
                if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                    raise HTTPException(413, "This DOCX file is too large when unpacked.")
        except zipfile.BadZipFile:
            raise HTTPException(415, "This DOCX file is damaged.")
    return filename, content, content_type


# ---------------------------------------------------------------- list, create, upload

@router.get("")
def list_resumes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [service.summary(r) for r in service.list_for(db, user.id)]


@router.get("/templates")
def templates(user: User = Depends(get_current_user)):
    return {"templates": [{"name": k, "label": v} for k, v in render.TEMPLATES.items()], "pdf_available": bool(render.pdf_engine())}


@router.post("", status_code=201)
def create(body: CreateBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_quota(db, user, "resumes")
    body.document.source, body.document.confidence = "user", {}
    resume = service.create_from_document(db, user, body.document, body.title, body.target_role, _template(body.template_name))
    tasks.start_refresh(resume.id)
    db.refresh(resume)
    return service.detail(resume)


@router.post("/upload", status_code=202)
async def upload(file: UploadFile = File(...), title: Optional[str] = Form(None, max_length=200), target_role: Optional[str] = Form(None, max_length=200),
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from starlette.concurrency import run_in_threadpool
    filename, content, content_type = await _read_upload(file)

    def store():
        require_quota(db, user, "resumes")
        resume = service.create_from_upload(db, user, content, filename, content_type, title, target_role)
        try:
            tasks.start_upload(resume.id)
        except Exception:
            tasks._fail(resume.id, "The processing queue is not reachable. Please retry.")
        db.refresh(resume)
        return service.summary(resume)

    return await run_in_threadpool(store)


@router.post("/bulk-delete")
def bulk_delete(body: Ids, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    deleted = 0
    for resume_id in set(body.ids):
        resume = service.get(db, user.id, resume_id)
        if resume:
            service.delete(db, resume)
            deleted += 1
    return {"deleted": deleted, "failed": len(set(body.ids)) - deleted}


# ---------------------------------------------------------------- one resume

@router.get("/{resume_id}")
def get_resume(resume: Resume = Depends(owned)):
    return service.detail(resume)


@router.put("/{resume_id}")
def update(body: UpdateBody, resume: Resume = Depends(owned), db: Session = Depends(get_db)):
    if resume.stage not in service.TERMINAL:
        raise HTTPException(409, "This resume is still being processed.")
    if body.title is not None:
        resume.title = body.title or resume.title
    if body.target_role is not None:
        resume.target_role = body.target_role
    if body.template_name is not None:
        resume.template_name = _template(body.template_name)
    if body.document is not None:
        old = resume.get_document() or ResumeDocument()
        # confidence belongs to the parser: an edit can clear it but never raise or invent it
        body.document.confidence = {k: v for k, v in old.confidence.items() if body.document.confidence.get(k) == v}
        service.save_document(db, resume, body.document, body.label or "Edited")
        resume.stage, resume.stage_error = "completed", None
        db.commit()
        tasks.start_refresh(resume.id)
    db.commit()
    db.refresh(resume)
    return service.detail(resume)


@router.delete("/{resume_id}")
def delete(resume: Resume = Depends(owned), db: Session = Depends(get_db)):
    service.delete(db, resume)
    return {"message": "Resume deleted"}


@router.post("/{resume_id}/confirm")
def confirm(body: ConfirmBody, resume: Resume = Depends(owned), db: Session = Depends(get_db)):
    if resume.stage not in service.TERMINAL:
        raise HTTPException(409, "This resume is still being processed.")
    service.confirm(db, resume, body.document, body.share_consent)
    tasks.start_refresh(resume.id)
    db.refresh(resume)
    return service.detail(resume)


@router.post("/{resume_id}/retry", status_code=202)
def retry(resume: Resume = Depends(owned), db: Session = Depends(get_db)):
    if resume.stage not in service.TERMINAL:
        raise HTTPException(409, "This resume is still being processed.")
    if not resume.file_path:
        raise HTTPException(400, "This resume was not created from a file.")
    if resume.stage == "completed" and resume.confirmed_at:
        raise HTTPException(409, "You already reviewed this resume. Reprocessing would overwrite your changes.")
    resume.stage, resume.stage_error, resume.warning = "queued", None, None
    db.commit()
    tasks.start_upload(resume.id)
    db.refresh(resume)
    return service.summary(resume)


# ---------------------------------------------------------------- preview, PDF, original file

@router.get("/{resume_id}/render", response_class=HTMLResponse)
def render_html(resume: Resume = Depends(owned), template: Optional[str] = Query(None)):
    html = render.to_html(_document(resume), _template(template) or resume.template_name or "classic")
    return HTMLResponse(html, headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox", "Cache-Control": "no-store"})


@router.get("/{resume_id}/download.pdf")
def download_pdf(resume: Resume = Depends(owned), template: Optional[str] = Query(None)):
    doc = _document(resume)
    try:
        pdf = render.to_pdf(render.to_html(doc, _template(template) or resume.template_name or "classic"))
    except render.RenderUnavailable as exc:
        raise HTTPException(503, str(exc))
    name = re.sub(r"[^A-Za-z0-9 _-]+", "", doc.basics.name or resume.title or "resume").strip().replace(" ", "_") or "resume"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"', "Cache-Control": "no-store"})


@router.get("/{resume_id}/file")
def original_file(resume: Resume = Depends(owned)):
    if not resume.file_path:
        raise HTTPException(404, "This resume was not created from a file.")
    ext = os.path.splitext(resume.file_path)[1].lower()
    try:
        data = storage.download_file(resume.file_path)
    except Exception:
        raise HTTPException(404, "The uploaded file is no longer available.")
    name = re.sub(r"[^A-Za-z0-9._ -]+", "", resume.filename or f"resume{ext}")
    return Response(data, media_type=TYPES.get(ext, (b"", "application/octet-stream"))[1],
                    headers={"Content-Disposition": f'inline; filename="{name}"', "Cache-Control": "no-store"})


# ---------------------------------------------------------------- versions

@router.get("/{resume_id}/versions")
def versions(resume: Resume = Depends(owned)):
    return [{"id": v.id, "number": v.version_number, "label": v.version_label, "ats_score": v.ats_score, "created_at": v.created_at.isoformat() + "Z",
             "restorable": bool(v.document)} for v in reversed(resume.versions)]


@router.post("/{resume_id}/versions/{version_id}/restore")
def restore(version_id: int, resume: Resume = Depends(owned), db: Session = Depends(get_db)):
    version = db.query(ResumeVersion).filter(ResumeVersion.id == version_id, ResumeVersion.resume_id == resume.id).first()
    if version is None or not version.document:
        raise HTTPException(404, "Version not found")
    service.save_document(db, resume, version.get_document(), f"Restored version {version.version_number}")
    tasks.start_refresh(resume.id)
    db.refresh(resume)
    return service.detail(resume)


# ---------------------------------------------------------------- score, match, suggestions, tailor

@router.get("/{resume_id}/score")
def score(resume: Resume = Depends(owned)):
    return ats_score(_document(resume))


@router.get("/{resume_id}/suggestions")
def get_suggestions(resume: Resume = Depends(owned)):
    return {"status": "ok", "engine": "rule_based", "suggestions": suggestions(_document(resume))}


def _job_text(db: Session, body: JobText) -> str:
    if body.job_id:
        job = db.get(Job, body.job_id)
        if job is None:
            raise HTTPException(404, "Job not found")
        return f"{job.title}\n{job.description or ''}"
    text = (body.job_description or "").strip()
    if len(text) < 40:
        raise HTTPException(422, "Paste the full job description (at least a few sentences).")
    return text


@router.post("/{resume_id}/match")
def match(body: JobText, resume: Resume = Depends(owned), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc, text = _document(resume), _job_text(db, body)
    require_quota(db, user, "job_matches", use=True)
    similarity = None
    vector = resume.embedding.vector if resume.embedding is not None else None
    if vector is not None:
        job_vector = embeddings.embed_one(text)
        if job_vector:
            similarity = embeddings.cosine([float(x) for x in vector], job_vector)
    return job_match(doc, text, similarity)


@router.post("/{resume_id}/tailor")
def tailor_resume(body: TailorBody, resume: Resume = Depends(owned), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc, text = _document(resume), _job_text(db, body)
    result = tailor(doc, text, body.confirmed_skills)
    out = {"status": "ok", "engine": "rule_based", "changes": result["changes"], "added": result["added"],
           "document": result["document"].model_dump(), "before": job_match(doc, text)["score"], "after": job_match(result["document"], text)["score"]}
    if body.save:
        if not result["changes"]:
            raise HTTPException(409, "There is nothing to change for this job.")
        require_quota(db, user, "tailored", use=True)
        service.save_document(db, resume, result["document"], "Tailored to a job")
        tasks.start_refresh(resume.id)
        out["saved"] = True
    return out


class RewriteBody(BaseModel):
    bullets: List[str] = Field(min_length=1, max_length=20)


@router.post("/{resume_id}/rewrite")
async def rewrite(body: RewriteBody, resume: Resume = Depends(owned)):
    """AI rewrites of the user's own bullets, flagged when they contain anything that is not in the source (AI.3)."""
    from fastapi.responses import JSONResponse
    from app.ai import AIError, unavailable_payload
    from app.modules.resumes import ai_assist
    own = {b for row in [*_document(resume).work, *_document(resume).projects] for b in row.bullets}
    if not set(body.bullets) <= own:
        raise HTTPException(422, "Only bullets of this resume can be rewritten.")
    try:
        return {"status": "ok", "rewrites": await ai_assist.rewrite(resume.user_id, body.bullets)}
    except AIError as exc:
        return JSONResponse(status_code=503, content=unavailable_payload(exc, "bullet_rewrite"))
