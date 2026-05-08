"""Interview CRUD, transcripts, finalize/retry."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import CurrentUserId, DBSession
from app.core.logging import get_logger
from app.schemas.interview import (
    InterviewCreate,
    InterviewListItem,
    InterviewMessagesIn,
    InterviewRead,
)
from app.services import interview_service, static_reports
from app.services.sanitization import sanitize_freeform
from app.workers.queue import enqueue_analysis

router = APIRouter()
log = get_logger(__name__)


@router.post("", response_model=InterviewRead, status_code=status.HTTP_201_CREATED)
async def create_interview(payload: InterviewCreate, user_id: CurrentUserId, db: DBSession):
    payload = payload.model_copy(update={
        "role_title": sanitize_freeform(payload.role_title, max_length=200) or None,
        "job_description": sanitize_freeform(payload.job_description, max_length=20_000),
    })
    iv = await interview_service.create_interview(db, user_id=user_id, payload=payload)
    return InterviewRead.model_validate(iv)


@router.get("", response_model=list[InterviewListItem])
async def list_interviews(user_id: CurrentUserId, db: DBSession):
    rows = await interview_service.list_for_user(db, user_id)
    return [InterviewListItem.model_validate(r) for r in rows]


@router.get("/{interview_id}", response_model=InterviewRead)
async def get_interview(interview_id: str, user_id: CurrentUserId, db: DBSession):
    iv = await interview_service.get_for_user(db, user_id, interview_id)
    if not iv:
        raise HTTPException(404, "Not found")
    return InterviewRead.model_validate(iv)


@router.get("/{interview_id}/status")
async def interview_status(interview_id: str, user_id: CurrentUserId, db: DBSession):
    """Lightweight poll target for the report page progress UI."""
    iv = await interview_service.get_for_user(db, user_id, interview_id)
    if not iv:
        raise HTTPException(404, "Not found")
    return {
        "status": iv.status,
        "overallScore": iv.overall_score,
        "hasFeedback": iv.feedback is not None,
        "isStaticRole": static_reports.is_static_role(iv.role_title),
        "messageCount": len(iv.messages),
    }


@router.post("/{interview_id}/messages")
async def ingest_messages(
    interview_id: str,
    payload: InterviewMessagesIn,
    user_id: CurrentUserId,
    db: DBSession,
):
    iv = await interview_service.get_for_user(db, user_id, interview_id)
    if not iv:
        raise HTTPException(404, "Not found")

    rows = []
    for m in payload.messages:
        ts_seconds = m.timestamp / 1000.0 if m.timestamp >= 1e11 else m.timestamp
        rows.append({
            "external_id": m.external_id,
            "timestamp": datetime.fromtimestamp(ts_seconds, tz=timezone.utc),
            "role": m.role,
            "text": m.text,
        })
    inserted = await interview_service.upsert_messages(db, interview_id, rows)
    return {"inserted": inserted}


@router.post("/{interview_id}/finalize")
async def finalize_interview(
    interview_id: str,
    user_id: CurrentUserId,
    db: DBSession,
    response: Response,
):
    iv = await interview_service.get_for_user(db, user_id, interview_id)
    if not iv:
        raise HTTPException(404, "Not found")
    await interview_service.mark_completed(db, iv)

    # Static-role short-circuit: skip the LLM, write canned analysis directly.
    static = static_reports.get_static_report(iv.role_title)
    if static is not None:
        payload = static_reports.to_storage_payload(static)
        await interview_service.store_analysis(
            db, iv,
            overall_score=static.overall_score,
            scores=dict(static.scores),
            feedback_summary=static.feedback_summary,
            feedback=payload,
        )
        log.info("finalize.static_role", interview_id=interview_id, role=iv.role_title)
        response.status_code = status.HTTP_200_OK
        return {"ok": True, "status": "completed", "static": True}

    await interview_service.mark_analyzing(db, iv)
    await db.commit()
    job_id = await enqueue_analysis(interview_id)
    response.status_code = status.HTTP_202_ACCEPTED
    response.headers["X-Job-Id"] = job_id or ""
    return {"ok": True, "status": "analyzing", "jobId": job_id, "static": False}


@router.post("/{interview_id}/retry-analysis", status_code=status.HTTP_202_ACCEPTED)
async def retry_analysis(
    interview_id: str,
    user_id: CurrentUserId,
    db: DBSession,
):
    iv = await interview_service.get_for_user(db, user_id, interview_id)
    if not iv:
        raise HTTPException(404, "Not found")
    await interview_service.mark_analyzing(db, iv)
    await db.commit()
    job_id = await enqueue_analysis(interview_id)
    return {"ok": True, "status": "analyzing", "jobId": job_id}
