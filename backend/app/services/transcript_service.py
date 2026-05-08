"""Buffered live-transcript persistence for the agent worker.

The agent emits messages as they arrive; this service batches inserts so we
don't pay one round trip per LLM token block.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.core.db import session_scope
from app.core.logging import get_logger
from app.services import interview_service

log = get_logger(__name__)


@dataclass(slots=True)
class _Pending:
    external_id: str
    timestamp: datetime
    role: str
    text: str


@dataclass(slots=True)
class TranscriptBuffer:
    interview_id: str
    flush_interval: float = 0.5
    _queue: list[_Pending] = field(default_factory=list)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    _task: asyncio.Task | None = None
    _stopped: bool = False

    async def append(self, *, external_id: str, role: str, text: str,
                     timestamp: datetime | None = None) -> None:
        ts = timestamp or datetime.now(timezone.utc)
        async with self._lock:
            self._queue.append(_Pending(external_id, ts, role, text))

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name=f"transcript-{self.interview_id}")

    async def stop(self) -> None:
        self._stopped = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        await self._flush_now()

    async def _run(self) -> None:
        try:
            while not self._stopped:
                await asyncio.sleep(self.flush_interval)
                await self._flush_now()
        except asyncio.CancelledError:
            pass

    async def _flush_now(self) -> None:
        async with self._lock:
            batch = self._queue
            self._queue = []
        if not batch:
            return
        rows = [
            {
                "external_id": m.external_id,
                "timestamp": m.timestamp,
                "role": m.role,
                "text": m.text,
            }
            for m in batch
        ]
        try:
            async with session_scope() as db:
                await interview_service.upsert_messages(db, self.interview_id, rows)
        except Exception as exc:  # noqa: BLE001
            log.error("transcript.flush_failed", interview_id=self.interview_id, error=str(exc))
