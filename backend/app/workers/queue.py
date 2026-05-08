"""Job enqueue helper. Uses Arq when Redis is configured; falls back to inline
fire-and-forget asyncio.create_task when not (zero-infra dev mode).
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)

_pool: Any | None = None


async def _get_pool() -> Any | None:
    global _pool
    if _pool is not None:
        return _pool
    s = get_settings()
    if not s.redis_enabled:
        return None
    try:
        from arq import create_pool  # noqa: PLC0415
        from arq.connections import RedisSettings  # noqa: PLC0415

        _pool = await create_pool(RedisSettings.from_dsn(s.redis_url))
        return _pool
    except Exception as exc:  # noqa: BLE001
        log.warning("queue.pool_unavailable", error=str(exc))
        return None


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        try:
            await _pool.close()
        except Exception:  # noqa: BLE001
            pass
    _pool = None


def _run_inline(interview_id: str) -> None:
    """Spawn analysis in-process; log exceptions but never raise."""
    from app.workers.main import run_analysis  # noqa: PLC0415 — avoid import cycle

    async def _runner() -> None:
        try:
            await run_analysis({}, interview_id)
        except Exception as exc:  # noqa: BLE001
            log.error("inline_analysis.failed", interview_id=interview_id, error=str(exc))

    task = asyncio.create_task(_runner(), name=f"inline-analysis-{interview_id}")
    task.add_done_callback(lambda t: t.exception())  # silence un-awaited warning


async def enqueue_analysis(interview_id: str) -> str | None:
    pool = await _get_pool()
    if pool is None:
        _run_inline(interview_id)
        return f"inline:{interview_id}"
    try:
        job = await pool.enqueue_job("run_analysis", interview_id)
        return job.job_id if job else None
    except Exception as exc:  # noqa: BLE001
        log.error("queue.enqueue_failed", error=str(exc))
        _run_inline(interview_id)
        return f"inline:{interview_id}"
