"""Jobs, saved jobs and the application tracker."""
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy import JSON, Boolean, Computed, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database.session import Base


class Job(Base):
    """A listing from a public job board. Never created from invented data."""
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_countries", "countries", postgresql_using="gin"),)

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False, index=True)
    company = Column(String, nullable=False, index=True)
    location = Column(String, nullable=True)
    job_type = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    skills_required = Column(JSON, nullable=True)      # canonical skills found in the description
    salary_range = Column(String, nullable=True)
    remote = Column(Boolean, default=False)
    countries = Column(ARRAY(String(2)), nullable=True)   # ISO codes from the location; ["*"] = remote, anyone (Q7.3)
    job_link = Column(String, nullable=True, unique=True, index=True)
    dedupe_key = Column(String, nullable=True, index=True)
    posted_date = Column(String, nullable=True)
    source = Column(String, nullable=True)
    is_active = Column(Boolean, default=True, server_default="true", nullable=False, index=True)
    last_seen_at = Column(DateTime, nullable=True, index=True)
    vector = Column(Vector(384), nullable=True)
    # full-text search document, kept by PostgreSQL (J3.3)
    search = Column(TSVECTOR, Computed("to_tsvector('english', coalesce(title,'') || ' ' || coalesce(company,'') || ' ' || coalesce(description,''))", persisted=True))
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    applications = relationship("JobApplication", back_populates="job")
    saved_by = relationship("SavedJob", back_populates="job", cascade="all, delete-orphan")


class JobSourceRun(Base):
    """Result of one ingestion of one source, so failures are visible to admins."""
    __tablename__ = "job_source_runs"

    id = Column(Integer, primary_key=True)
    source = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False)            # ok | failed
    error = Column(Text, nullable=True)
    found = Column(Integer, default=0)
    added = Column(Integer, default=0)
    finished_at = Column(DateTime, default=datetime.utcnow, index=True)


class JobApplication(Base):
    __tablename__ = "job_applications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=True)
    resume_id = Column(Integer, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    job_title = Column(String, nullable=True)
    company = Column(String, nullable=True)
    status = Column(String, default="applied")          # applied, interview, offer, rejected
    applied_date = Column(String, nullable=True)
    follow_up_date = Column(String, nullable=True)
    notes = Column(Text, nullable=True)
    next_step = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="applications")
    job = relationship("Job", back_populates="applications")
    resume = relationship("Resume")


class SavedJob(Base):
    __tablename__ = "saved_jobs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=True)
    job_title = Column(String, nullable=True)
    company = Column(String, nullable=True)
    job_description = Column(Text, nullable=True)
    match_score = Column(Float, nullable=True)
    saved_date = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="saved_jobs")
    job = relationship("Job", back_populates="saved_by")
