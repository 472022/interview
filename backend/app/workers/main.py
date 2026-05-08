"""Arq worker process: runs analysis + post-processing jobs.

Run with:
    arq app.workers.main.WorkerSettings
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.db import dispose_engine, session_scope
from app.core.logging import configure_logging, get_logger
from app.services import analysis_service, interview_service
from app.models.interview import InterviewStatus

log = get_logger(__name__)

# How long to wait for late-arriving messages from the frontend's /messages POST
# (or the agent's transcript buffer) before giving up on a transcript.
_TRANSCRIPT_WAIT_MAX_ATTEMPTS = 5
_TRANSCRIPT_WAIT_INTERVAL_SECONDS = 1.0
_TRANSCRIPT_WAIT_RECENT_WINDOW_SECONDS = 5.0


async def _load_transcript_with_retry(interview_id: str) -> tuple[
    list[dict[str, str]], str, str | None, str
]:
    """Re-query transcript a few times if it's empty AND the interview just ended."""
    for attempt in range(_TRANSCRIPT_WAIT_MAX_ATTEMPTS):
        async with session_scope() as db:
            iv = await interview_service.get_by_id(db, interview_id)
            if not iv:
                return [], "", None, ""
            transcript = await interview_service.transcript_for_analysis(db, interview_id)
            recent = (
                iv.ended_at is not None
                and (datetime.now(timezone.utc) - iv.ended_at).total_seconds()
                < _TRANSCRIPT_WAIT_RECENT_WINDOW_SECONDS
            )
            if transcript or not recent or attempt == _TRANSCRIPT_WAIT_MAX_ATTEMPTS - 1:
                return transcript, iv.language, iv.role_title, iv.job_description
        log.info(
            "analysis.transcript_wait",
            interview_id=interview_id, attempt=attempt + 1,
        )
        await asyncio.sleep(_TRANSCRIPT_WAIT_INTERVAL_SECONDS)
    return [], "", None, ""


async def run_analysis(ctx: dict, interview_id: str) -> dict:  # noqa: ARG001
    log.info("analysis.start", interview_id=interview_id)

    transcript, language, role_title, job_description = await _load_transcript_with_retry(
        interview_id
    )
    if not language:
        log.warning("analysis.interview_missing", interview_id=interview_id)
        return {"ok": False, "error": "interview_not_found"}

    result = await analysis_service.generate_interview_analysis(
        language=language,
        role_title=role_title,
        job_description=job_description,
        transcript=transcript,
    )

    async with session_scope() as db:
        iv = await interview_service.get_by_id(db, interview_id)
        if not iv:
            return {"ok": False, "error": "interview_vanished"}

        if not result.ok or result.analysis is None:
            await interview_service.store_analysis(
                db, iv,
                overall_score=0,
                scores={"communication": 0, "technical": 0, "confidence": 0, "coding": 0},
                feedback_summary=result.error or "Analysis failed",
                feedback={"error": result.error},
                error=result.error,
            )
            iv.status = InterviewStatus.FAILED.value
            log.warning("analysis.failed", interview_id=interview_id, error=result.error)
            return {"ok": False, "error": result.error}

        a = result.analysis
        await interview_service.store_analysis(
            db, iv,
            overall_score=a.overall_score,
            scores=a.scores.model_dump(),
            feedback_summary=a.feedback_summary,
            feedback=a.model_dump(by_alias=True),
        )
        log.info("analysis.complete", interview_id=interview_id, score=a.overall_score)
        return {"ok": True, "score": a.overall_score}


async def on_startup(ctx: dict) -> None:  # noqa: ARG001
    configure_logging()
    log.info("worker.start", env=get_settings().env)


async def on_shutdown(ctx: dict) -> None:  # noqa: ARG001
    await dispose_engine()
    log.info("worker.stop")


class WorkerSettings:
    functions = [run_analysis]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 8
    job_timeout = 120
    keep_result = 3600
