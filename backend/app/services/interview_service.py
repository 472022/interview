"""Interview CRUD + state transitions."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Sequence

from nanoid import generate as nanoid_generate
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.models.interview import Interview, InterviewArtifact, InterviewMessage, InterviewStatus
from app.schemas.interview import InterviewCreate

log = get_logger(__name__)


def _new_room_name() -> str:
    return f"interview_{nanoid_generate(size=10)}"


async def create_interview(db: AsyncSession, *, user_id: str, payload: InterviewCreate) -> Interview:
    iv = Interview(
        user_id=user_id,
        language=payload.language.value,
        role_title=payload.role_title,
        job_description=payload.job_description,
        room_name=_new_room_name(),
        status=InterviewStatus.DRAFT.value,
    )
    db.add(iv)
    # Tolerate the (astronomically unlikely) room_name collision.
    for _ in range(3):
        try:
            await db.flush()
            return iv
        except IntegrityError:
            await db.rollback()
            iv.room_name = _new_room_name()
            db.add(iv)
    raise RuntimeError("failed to allocate unique room_name")


async def list_for_user(db: AsyncSession, user_id: str, *, limit: int = 50) -> Sequence[Interview]:
    stmt = (
        select(Interview)
        .where(Interview.user_id == user_id)
        .order_by(Interview.created_at.desc())
        .limit(limit)
    )
    return (await db.scalars(stmt)).all()


async def get_for_user(db: AsyncSession, user_id: str, interview_id: str) -> Interview | None:
    stmt = (
        select(Interview)
        .where(Interview.id == interview_id, Interview.user_id == user_id)
        .options(selectinload(Interview.messages), selectinload(Interview.artifacts))
    )
    return (await db.scalars(stmt)).first()


async def get_by_id(db: AsyncSession, interview_id: str) -> Interview | None:
    stmt = select(Interview).where(Interview.id == interview_id)
    return (await db.scalars(stmt)).first()


async def mark_in_progress(db: AsyncSession, iv: Interview) -> None:
    if iv.status == InterviewStatus.DRAFT.value:
        iv.status = InterviewStatus.IN_PROGRESS.value
        iv.started_at = iv.started_at or datetime.now(timezone.utc)
        await db.flush()


async def mark_completed(db: AsyncSession, iv: Interview) -> None:
    iv.status = InterviewStatus.COMPLETED.value
    iv.ended_at = datetime.now(timezone.utc)
    await db.flush()


async def mark_analyzing(db: AsyncSession, iv: Interview) -> None:
    iv.status = InterviewStatus.ANALYZING.value
    await db.flush()


async def store_analysis(
    db: AsyncSession,
    iv: Interview,
    *,
    overall_score: int,
    scores: dict,
    feedback_summary: str,
    feedback: dict,
    error: str | None = None,
) -> None:
    iv.overall_score = overall_score
    iv.scores = scores
    iv.feedback_summary = feedback_summary
    iv.feedback = feedback
    iv.analysis_error = error
    iv.status = InterviewStatus.COMPLETED.value
    await db.flush()


async def upsert_messages(
    db: AsyncSession,
    interview_id: str,
    messages: list[dict],
) -> int:
    """Insert messages; rows duplicating (interview_id, external_id) are skipped.

    Uses a SAVEPOINT per row so a duplicate doesn't poison the parent transaction.
    """
    inserted = 0
    for m in messages:
        try:
            async with db.begin_nested():
                msg = InterviewMessage(
                    interview_id=interview_id,
                    external_id=m["external_id"],
                    timestamp=m["timestamp"],
                    role=m["role"],
                    text=m["text"],
                )
                db.add(msg)
                await db.flush()
            inserted += 1
        except IntegrityError:
            continue
    return inserted


async def add_artifact(
    db: AsyncSession,
    *,
    interview_id: str,
    type_: str,
    source: str,
    status: str,
    file_path: str,
    mime_type: str,
    egress_id: str,
    duration_seconds: int | None = None,
) -> InterviewArtifact:
    art = InterviewArtifact(
        interview_id=interview_id,
        type=type_,
        source=source,
        status=status,
        file_path=file_path,
        mime_type=mime_type,
        egress_id=egress_id,
        duration_seconds=duration_seconds,
    )
    db.add(art)
    await db.flush()
    return art


async def update_artifact_by_egress(
    db: AsyncSession,
    egress_id: str,
    *,
    status: str | None = None,
    duration_seconds: int | None = None,
) -> None:
    stmt = select(InterviewArtifact).where(InterviewArtifact.egress_id == egress_id)
    art = (await db.scalars(stmt)).first()
    if not art:
        return
    if status is not None:
        art.status = status
    if duration_seconds is not None:
        art.duration_seconds = duration_seconds
    await db.flush()


async def transcript_for_analysis(
    db: AsyncSession, interview_id: str
) -> list[dict[str, str]]:
    stmt = (
        select(InterviewMessage)
        .where(InterviewMessage.interview_id == interview_id)
        .order_by(InterviewMessage.timestamp.asc())
    )
    rows = (await db.scalars(stmt)).all()
    return [{"role": r.role, "text": r.text} for r in rows]
