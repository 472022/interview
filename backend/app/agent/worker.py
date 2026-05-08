"""LiveKit agent worker entrypoint.

Replaces dora-main/agent.py. Key differences:
- Properly typed InterviewSession class (no more list-hacks).
- Config can be loaded from Postgres by interview_id when DataPacket is late or absent.
- Live transcript persistence (TranscriptBuffer flushes every 500 ms).
- Errors in fire-and-forget tasks are captured via task callbacks.
- Prompt-injection sanitization via bleach + unicodedata, not regex alone.
"""
from __future__ import annotations

import asyncio
import contextlib

from dotenv import load_dotenv
from livekit import agents, rtc

from app.agent import transport
from app.agent.session import InterviewSession
from app.core.config import get_settings
from app.core.db import session_scope
from app.core.logging import configure_logging, get_logger
from app.schemas.common import Language
from app.services import interview_service
from app.services.transcript_service import TranscriptBuffer

load_dotenv()
configure_logging()
log = get_logger(__name__)


async def _resolve_config(
    ctx: agents.JobContext,
    timeout: float,
) -> tuple[str | None, Language, str | None, str]:
    """Resolve interview config from DataPacket (preferred) or DB by metadata.

    Returns (interview_id, language, role_title, job_description).
    """
    loop = asyncio.get_running_loop()
    fut: asyncio.Future = loop.create_future()

    @ctx.room.on("data_received")
    def _on_data(packet: rtc.DataPacket):
        if getattr(packet, "topic", None) != transport.CONFIG_TOPIC:
            return
        parsed = transport.parse_config(packet.data)
        if parsed and parsed.type == "INTERVIEW_CONFIG" and not fut.done():
            log.info(
                "agent.config_received",
                interview_id=parsed.interview_id,
                language=parsed.language,
                role=parsed.role_title,
            )
            loop.call_soon_threadsafe(fut.set_result, parsed)

    interview_id: str | None = None
    try:
        packet = await asyncio.wait_for(asyncio.shield(fut), timeout=timeout)
        interview_id = packet.interview_id
        if interview_id and (not packet.job_description or not packet.role_title):
            # DataPacket arrived but is sparse — backfill from DB.
            row = await _load_from_db(interview_id)
            if row:
                return (
                    interview_id,
                    Language.coerce(packet.language or row[1]),
                    packet.role_title or row[2],
                    packet.job_description or row[3],
                )
        return (
            interview_id,
            packet.language_enum,
            packet.role_title,
            packet.job_description or "",
        )
    except asyncio.TimeoutError:
        log.warning("agent.config_timeout — attempting DB fallback via room metadata")
        # The frontend can pass interviewId in the LiveKit participant metadata
        # (see livekit_service.create_participant_token) — try that as fallback.
        for participant in ctx.room.remote_participants.values():
            md = (participant.metadata or "").strip()
            if md:
                row = await _load_from_db(md)
                if row:
                    return md, Language.coerce(row[1]), row[2], row[3]
        # Defaults — match dora-main behavior.
        return (
            None,
            Language.ENGLISH,
            "General Position",
            "This is a general interview to assess the candidate's skills and experience.",
        )


async def _load_from_db(interview_id: str) -> tuple[str, str, str | None, str] | None:
    try:
        async with session_scope() as db:
            iv = await interview_service.get_by_id(db, interview_id)
            if iv:
                return iv.id, iv.language, iv.role_title, iv.job_description
    except Exception as exc:  # noqa: BLE001
        log.warning("agent.db_lookup_failed", interview_id=interview_id, error=str(exc))
    return None


async def entrypoint(ctx: agents.JobContext) -> None:
    settings = get_settings()
    await ctx.connect()
    log.info("agent.connected", room=ctx.room.name)

    interview_id, language, role_title, jd = await _resolve_config(
        ctx, timeout=settings.interview_config_timeout_seconds
    )

    transcript = TranscriptBuffer(interview_id=interview_id or "unknown")
    if interview_id:
        transcript.start()

    iv_session = InterviewSession(
        interview_id=interview_id or "unknown",
        language=language,
        role_title=role_title,
        job_description=jd,
        transcript=transcript,
    )

    iv_session.attach_camera_handlers(ctx.room)
    iv_session.attach_transcript_capture()

    try:
        await iv_session.start(ctx.room)
    finally:
        with contextlib.suppress(Exception):
            await iv_session.shutdown()


def main() -> None:
    settings = get_settings()
    options = agents.WorkerOptions(entrypoint_fnc=entrypoint)
    if settings.agent_name:
        options = agents.WorkerOptions(entrypoint_fnc=entrypoint, agent_name=settings.agent_name)
    agents.cli.run_app(options)


if __name__ == "__main__":
    main()
