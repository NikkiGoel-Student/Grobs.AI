"""Interview practice (I4). Self-review is labelled as such; AI feedback exists only when the AI gateway is available."""
from datetime import datetime
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import AIError, unavailable_payload
from app.database.session import get_db
from app.models import InterviewAnswer, InterviewQuestion, InterviewSession, Resume, User
from app.modules.interview import ai, service
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/api/interview", tags=["Interview"])
Kind = Literal["behavioral", "technical", "hr", "mixed"]


class SessionBody(BaseModel):
    job_title: str = Field("", max_length=200)
    company: str = Field("", max_length=200)
    job_description: str = Field("", max_length=30000)
    resume_id: Optional[int] = None
    interview_type: Kind = "mixed"
    level: Literal["", "junior", "mid", "senior"] = ""
    question_count: int = Field(5, ge=1, le=15)


class AnswerBody(BaseModel):
    answer_text: str = Field(min_length=1, max_length=8000)
    time_taken_seconds: int = Field(0, ge=0, le=7200)


class ReviewBody(BaseModel):
    checked: List[str] = Field(default_factory=list, max_length=20)
    note: str = Field("", max_length=2000)


def _resume(db, user, resume_id):
    if not resume_id:
        return None
    resume = db.query(Resume).filter(Resume.id == resume_id, Resume.user_id == user.id).first()
    if resume is None:
        raise HTTPException(404, "Resume not found")
    return resume


def _session(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> InterviewSession:
    s = db.query(InterviewSession).filter(InterviewSession.id == session_id, InterviewSession.user_id == user.id).first()
    if s is None:
        raise HTTPException(404, "Session not found")
    return s


def _kinds(kind: str):
    return ["behavioral", "technical", "hr"] if kind == "mixed" else [kind]


def _answer(a: InterviewAnswer) -> dict:
    return {"id": a.id, "answer_text": a.answer_text, "time_taken_seconds": a.time_taken_seconds, "coverage": a.coverage, "review": a.review, "created_at": a.created_at,
            "ai_feedback": {"score": a.score, "feedback": a.feedback, "strengths": a.strengths, "improvements": a.improvements} if a.feedback else None}


def _question(q: InterviewQuestion, answered_only_outline: bool = True) -> dict:
    attempts = [_answer(a) for a in q.answers]
    return {"id": q.id, "question": q.question_text, "type": q.question_type, "category": q.category, "tips": q.tips, "why": q.why, "order": q.order_index,
            # the outline is shown after the first attempt, so the first try is an honest one
            "outline": (q.outline or []) if attempts or not answered_only_outline else None, "checklist": [{"key": k, "label": v} for k, v in
            service.CHECKLISTS.get(q.question_type, service.CHECKLISTS["behavioral"])], "attempts": attempts}


def _summary(s: InterviewSession) -> dict:
    answered = [q for q in s.questions if q.answers]
    last = [q.answers[-1] for q in answered]
    reviewed = [a for a in last if a.review]
    cov = [a.coverage for a in last if a.coverage and a.coverage.get("total")]
    possible = sum(len(service.CHECKLISTS.get(a.question.question_type, service.CHECKLISTS["behavioral"])) for a in reviewed)
    return {"id": s.id, "job_title": s.job_title, "company": s.company, "interview_type": s.interview_type, "level": s.difficulty, "status": s.status, "started_at": s.started_at,
            "completed_at": s.completed_at, "total": len(s.questions), "answered": len(answered), "reviewed": len(reviewed),
            "points_touched": sum(c["touched"] for c in cov), "points_total": sum(c["total"] for c in cov),
            "checklist_done": sum(len(a.review.get("checked", [])) for a in reviewed), "checklist_total": possible,
            "seconds": sum(a.time_taken_seconds or 0 for a in last)}


@router.get("/questions")
def questions(role: str = Query("", max_length=200), type: Kind = "mixed", level: str = Query("", pattern="^(|junior|mid|senior)$"), resume_id: Optional[int] = None,
              count: int = Query(12, ge=1, le=40), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = _resume(db, user, resume_id)
    doc = resume.get_document() if resume else None
    role = role or (resume and resume.target_role) or (doc and (doc.basics.headline or (doc.work[0].position if doc.work else ""))) or ""
    picked = service.select(role, _kinds(type), level, service.skills_from(doc, ""), count)
    return {"source": "question_bank", "role": role, "questions": [{k: q.get(k) for k in ("id", "question", "type", "role", "tips", "outline", "why")} for q in picked]}


@router.post("/sessions", status_code=201)
def create(body: SessionBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = _resume(db, user, body.resume_id)
    doc = resume.get_document() if resume else None
    role = body.job_title or (resume and resume.target_role) or (doc and doc.basics.headline) or ""
    level = body.level or service.level_for(role, service.years_of(doc))
    used = {b for b, in db.query(InterviewQuestion.bank_id).join(InterviewSession).filter(InterviewSession.user_id == user.id).order_by(InterviewQuestion.id.desc()).limit(40) if b}
    args = (role, _kinds(body.interview_type), level, service.skills_from(doc, body.job_description), body.question_count)
    picked = service.select(*args, exclude=used)
    if len(picked) < body.question_count:
        picked += service.select(*args[:4], body.question_count - len(picked), exclude={q["id"] for q in picked})
    s = InterviewSession(user_id=user.id, resume_id=resume.id if resume else None, job_title=role or None, company=body.company or None,
                         job_description=body.job_description or None, interview_type=body.interview_type, difficulty=level, question_count=len(picked))
    s.questions = [InterviewQuestion(question_text=q["question"], question_type=q["type"], category=q.get("role"), tips=q.get("tips"), outline=q.get("outline"),
                                     bank_id=q["id"], why=q["why"], order_index=i) for i, q in enumerate(picked)]
    db.add(s)
    db.commit()
    return {**_summary(s), "questions": [_question(q) for q in s.questions]}


@router.get("/sessions")
def list_sessions(limit: int = Query(30, ge=1, le=100), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(InterviewSession).filter(InterviewSession.user_id == user.id).order_by(InterviewSession.id.desc()).limit(limit).all()
    return [_summary(s) for s in rows]


@router.get("/sessions/{session_id}")
def get_session(s: InterviewSession = Depends(_session)):
    return {**_summary(s), "questions": [_question(q) for q in s.questions]}


def _find_question(s: InterviewSession, question_id: int) -> InterviewQuestion:
    q = next((q for q in s.questions if q.id == question_id), None)
    if q is None:
        raise HTTPException(404, "Question not found")
    return q


def _find_answer(s: InterviewSession, answer_id: int) -> InterviewAnswer:
    a = next((a for q in s.questions for a in q.answers if a.id == answer_id), None)
    if a is None:
        raise HTTPException(404, "Answer not found")
    return a


@router.post("/sessions/{session_id}/questions/{question_id}/answers", status_code=201)
def answer(question_id: int, body: AnswerBody, s: InterviewSession = Depends(_session), db: Session = Depends(get_db)):
    q = _find_question(s, question_id)
    text = body.answer_text.strip()
    if not text:
        raise HTTPException(422, "Write an answer first.")
    if len(q.answers) >= 20:
        raise HTTPException(409, "You have reached 20 attempts for this question.")
    q.answers.append(InterviewAnswer(session_id=s.id, answer_text=text, coverage=service.coverage(text, q.outline or []), time_taken_seconds=body.time_taken_seconds))
    s.updated_at = datetime.now().isoformat()
    db.commit()
    return _question(q)


@router.put("/sessions/{session_id}/answers/{answer_id}/review")
def review(answer_id: int, body: ReviewBody, s: InterviewSession = Depends(_session), db: Session = Depends(get_db)):
    a = _find_answer(s, answer_id)
    allowed = {k for k, _ in service.CHECKLISTS.get(a.question.question_type, service.CHECKLISTS["behavioral"])}
    a.review = {"kind": "self_review", "checked": [c for c in dict.fromkeys(body.checked) if c in allowed], "note": body.note}
    db.commit()
    return _question(a.question)


@router.post("/sessions/{session_id}/answers/{answer_id}/ai-feedback")
async def ai_feedback(answer_id: int, s: InterviewSession = Depends(_session), db: Session = Depends(get_db)):
    from starlette.concurrency import run_in_threadpool
    a = await run_in_threadpool(_find_answer, s, answer_id)
    if not a.feedback:
        try:
            result = await ai.feedback(s.user_id, a.question.question_text, a.question.question_type, a.answer_text, s.job_title or "")
        except AIError as exc:
            return JSONResponse(status_code=503, content=unavailable_payload(exc, "interview_feedback"))
        a.score, a.feedback, a.strengths, a.improvements = result.score, result.feedback, result.strengths, result.improvements
        await run_in_threadpool(db.commit)
    return {"status": "ok", "answer": _answer(a)}


@router.post("/sessions/{session_id}/complete")
def complete(s: InterviewSession = Depends(_session), db: Session = Depends(get_db)):
    s.status, s.completed_at = "completed", s.completed_at or datetime.now().isoformat()
    db.commit()
    return _summary(s)


@router.post("/sessions/{session_id}/reopen")
def reopen(s: InterviewSession = Depends(_session), db: Session = Depends(get_db)):
    s.status, s.completed_at = "in_progress", None
    db.commit()
    return _summary(s)


@router.delete("/sessions/{session_id}")
def delete(s: InterviewSession = Depends(_session), db: Session = Depends(get_db)):
    db.delete(s)
    db.commit()
    return {"message": "Session deleted"}
