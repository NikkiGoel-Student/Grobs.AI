"""
Resume models. The resume itself is one encrypted ResumeDocument (D-003); everything else here is
pipeline state or derived data.
"""
from datetime import datetime
from typing import Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database.session import Base
from app.modules.resumes.schema import ResumeDocument
from app.utils.encryption import decrypt, encrypt


class _HasDocument:
    """Encrypted JSON column exposed as a ResumeDocument."""

    def get_document(self) -> Optional[ResumeDocument]:
        return ResumeDocument.model_validate_json(decrypt(self.document)) if self.document else None

    def set_document(self, doc: ResumeDocument) -> None:
        self.document = encrypt(doc.model_dump_json())


class Resume(Base, _HasDocument):
    __tablename__ = "resumes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String, nullable=True)
    target_role = Column(String, nullable=True)
    template_name = Column(String, default="classic")

    filename = Column(String, nullable=True)
    file_path = Column(String, nullable=True)

    document = Column(Text, nullable=True)
    # queued -> extracting -> parsing -> embedding -> scoring -> completed | failed
    stage = Column(String, default="completed", server_default="completed", nullable=False, index=True)
    stage_error = Column(Text, nullable=True)
    warning = Column(Text, nullable=True)          # a step that is degraded, not failed (e.g. no text matching)
    parser_version = Column(String, nullable=True)
    processing_ms = Column(Integer, nullable=True)
    confirmed_at = Column(DateTime, nullable=True)  # the user finished the review screen
    ats_score = Column(Integer, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="resumes")
    versions = relationship("ResumeVersion", back_populates="resume", cascade="all, delete-orphan", order_by="ResumeVersion.version_number")
    embedding = relationship("ResumeEmbedding", back_populates="resume", uselist=False, cascade="all, delete-orphan")
    corrections = relationship("ResumeCorrection", cascade="all, delete-orphan")


class ResumeVersion(Base, _HasDocument):
    """Snapshot taken before and after user-visible changes."""
    __tablename__ = "resume_versions"

    id = Column(Integer, primary_key=True, index=True)
    resume_id = Column(Integer, ForeignKey("resumes.id"), nullable=False)
    version_number = Column(Integer, default=1)
    version_label = Column(String, nullable=True)
    document = Column(Text, nullable=True)
    ats_score = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    resume = relationship("Resume", back_populates="versions")


class ResumeEmbedding(Base):
    __tablename__ = "resume_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    resume_id = Column(Integer, ForeignKey("resumes.id"), nullable=False, unique=True)
    vector = Column(Vector(384), nullable=True)
    model_name = Column(String)

    resume = relationship("Resume", back_populates="embedding")


class ResumeCorrection(Base):
    """What the parser produced and what the user confirmed. Used for the golden set only with consent."""
    __tablename__ = "resume_corrections"

    id = Column(Integer, primary_key=True)
    resume_id = Column(Integer, ForeignKey("resumes.id"), nullable=False, index=True)
    parsed = Column(Text, nullable=False)           # encrypted JSON
    confirmed = Column(Text, nullable=False)        # encrypted JSON
    share_consent = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
