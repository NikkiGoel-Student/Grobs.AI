"""Interview practice: sessions, the questions drawn for them, and every attempt at an answer."""
from datetime import datetime

from sqlalchemy import JSON, Column, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database.session import Base


def _now() -> str:
    return datetime.now().isoformat()


class InterviewSession(Base):
    __tablename__ = "interview_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    resume_id = Column(Integer, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    job_title = Column(String, nullable=True)
    company = Column(String, nullable=True)
    job_description = Column(Text, nullable=True)
    difficulty = Column(String, default="medium")
    status = Column(String, default="in_progress")       # in_progress, completed
    question_count = Column(Integer, default=5)
    interview_type = Column(String, default="mixed")     # behavioral, technical, hr, mixed
    overall_score = Column(Float, nullable=True)         # AI feedback only (Phase AI); never set by self-review
    feedback_summary = Column(Text, nullable=True)
    started_at = Column(String, default=_now)
    completed_at = Column(String, nullable=True)
    created_at = Column(String, default=_now)
    updated_at = Column(String, default=_now)

    user = relationship("User", back_populates="interview_sessions")
    questions = relationship("InterviewQuestion", back_populates="session", cascade="all, delete-orphan", order_by="InterviewQuestion.order_index")
    answers = relationship("InterviewAnswer", back_populates="session", cascade="all, delete-orphan")


class InterviewQuestion(Base):
    __tablename__ = "interview_questions"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("interview_sessions.id"), nullable=False)
    question_text = Column(Text, nullable=False)
    question_type = Column(String, nullable=False)
    category = Column(String, nullable=True)
    order_index = Column(Integer, default=0)
    tips = Column(Text, nullable=True)
    outline = Column(JSON, nullable=True)                # key points a good answer covers
    bank_id = Column(String, nullable=True)
    why = Column(String, nullable=True)                  # why this question was chosen
    created_at = Column(String, default=_now)

    session = relationship("InterviewSession", back_populates="questions")
    answers = relationship("InterviewAnswer", back_populates="question", cascade="all, delete-orphan", order_by="InterviewAnswer.id")


class InterviewAnswer(Base):
    """One attempt. `review` is the user's own checklist; score/feedback are only ever real AI output."""
    __tablename__ = "interview_answers"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("interview_sessions.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("interview_questions.id"), nullable=False)
    answer_text = Column(Text, nullable=True)
    coverage = Column(JSON, nullable=True)
    review = Column(JSON, nullable=True)
    score = Column(Float, nullable=True)
    feedback = Column(Text, nullable=True)
    strengths = Column(JSON, nullable=True)
    improvements = Column(JSON, nullable=True)
    time_taken_seconds = Column(Integer, nullable=True)
    created_at = Column(String, default=_now)

    session = relationship("InterviewSession", back_populates="answers")
    question = relationship("InterviewQuestion", back_populates="answers")
