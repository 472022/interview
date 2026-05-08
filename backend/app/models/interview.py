"""Interview, message, and artifact models."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

# JSONB on Postgres, plain JSON elsewhere (SQLite). Decided at table-build time.
JsonType = JSON().with_variant(JSONB(), "postgresql")

from app.models.base import Base, cuid_like, utcnow
from app.models.user import User


class InterviewStatus(str, Enum):
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ANALYZING = "analyzing"
    FAILED = "failed"


class Interview(Base):
    __tablename__ = "interviews"
    __table_args__ = (
        Index("ix_interviews_user_id_created_at", "user_id", "created_at"),
        Index("ix_interviews_status", "status"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=cuid_like)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    language: Mapped[str] = mapped_column(String(32), nullable=False)
    role_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    job_description: Mapped[str] = mapped_column(Text, nullable=False)
    room_name: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=InterviewStatus.DRAFT.value, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    overall_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scores: Mapped[dict[str, Any] | None] = mapped_column(JsonType, nullable=True)
    feedback: Mapped[dict[str, Any] | None] = mapped_column(JsonType, nullable=True)
    feedback_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    analysis_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped[User] = relationship(back_populates="interviews")
    messages: Mapped[list["InterviewMessage"]] = relationship(
        back_populates="interview", cascade="all, delete-orphan"
    )
    artifacts: Mapped[list["InterviewArtifact"]] = relationship(
        back_populates="interview", cascade="all, delete-orphan"
    )


class InterviewMessage(Base):
    __tablename__ = "interview_messages"
    __table_args__ = (
        UniqueConstraint("interview_id", "external_id"),
        Index("ix_interview_messages_interview_id_timestamp", "interview_id", "timestamp"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=cuid_like)
    interview_id: Mapped[str] = mapped_column(
        ForeignKey("interviews.id", ondelete="CASCADE"), nullable=False
    )
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    interview: Mapped[Interview] = relationship(back_populates="messages")


class InterviewArtifact(Base):
    __tablename__ = "interview_artifacts"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=cuid_like)
    interview_id: Mapped[str] = mapped_column(
        ForeignKey("interviews.id", ondelete="CASCADE"), index=True, nullable=False
    )
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    file_path: Mapped[str] = mapped_column(String, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    egress_id: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    interview: Mapped[Interview] = relationship(back_populates="artifacts")
