"""InterviewSession encapsulates per-room state.

Replaces the brittle `session_holder = [None]` / `camera_warned = [False]`
list-as-mutable-state pattern in dora-main/agent.py.
"""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from livekit import rtc
from livekit.agents import Agent, AgentSession, RoomInputOptions
from livekit.plugins import google, noise_cancellation

from app.agent import prompts
from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.common import Language
from app.services.transcript_service import TranscriptBuffer

log = get_logger(__name__)


class InterviewAgent(Agent):
    """LiveKit Agent wired to Google Realtime LLM."""

    def __init__(self, instructions: str) -> None:
        super().__init__(
            instructions=instructions,
            llm=google.beta.realtime.RealtimeModel(voice="Charon", temperature=0.7),
            tools=[],
        )


@dataclass
class InterviewSession:
    interview_id: str
    language: Language
    role_title: str | None
    job_description: str
    transcript: TranscriptBuffer
    session: AgentSession = field(default_factory=AgentSession)
    camera_warned: bool = False

    def _spawn(self, coro, name: str) -> None:
        """Fire-and-forget with logged exceptions (replaces ensure_future foot-gun)."""
        task = asyncio.create_task(coro, name=name)

        def _on_done(t: asyncio.Task) -> None:
            if t.cancelled():
                return
            exc = t.exception()
            if exc is not None:
                log.error("agent.task_failed", task=name, error=str(exc), exc_info=exc)

        task.add_done_callback(_on_done)

    def attach_camera_handlers(self, room: rtc.Room) -> None:
        @room.on("track_muted")
        def _on_muted(publication: rtc.RemoteTrackPublication, participant: rtc.RemoteParticipant):  # noqa: ARG001
            if (
                publication.source == rtc.TrackSource.SOURCE_CAMERA
                and not self.camera_warned
            ):
                self.camera_warned = True
                log.info("agent.camera_off", interview_id=self.interview_id)
                self._spawn(
                    self.session.generate_reply(instructions=prompts.camera_off_instruction()),
                    name="camera-off-reply",
                )

        @room.on("track_unmuted")
        def _on_unmuted(publication: rtc.RemoteTrackPublication, participant: rtc.RemoteParticipant):  # noqa: ARG001
            if (
                publication.source == rtc.TrackSource.SOURCE_CAMERA
                and self.camera_warned
            ):
                self.camera_warned = False
                log.info("agent.camera_on", interview_id=self.interview_id)
                self._spawn(
                    self.session.generate_reply(instructions=prompts.camera_on_instruction()),
                    name="camera-on-reply",
                )

    def attach_transcript_capture(self) -> None:
        """Persist conversation items as the LLM emits them.

        The frontend's `useSessionMessages` hook is the primary transcript
        source (it captures both sides of the call). This is a defence-in-depth
        capture from the agent's own LLM stream — if the frontend fails to POST
        /messages, the worker can still analyse what the agent saw.
        """

        @self.session.on("conversation_item_added")
        def _on_item(event):
            try:
                item = getattr(event, "item", None) or event
                role = (getattr(item, "role", None) or "").lower() or "assistant"
                text = (
                    getattr(item, "text_content", None)
                    or getattr(item, "content", None)
                    or getattr(item, "transcript", None)
                    or ""
                )
                if not isinstance(text, str) or not text.strip():
                    return
                external_id = (
                    getattr(item, "id", None) or f"agent-{uuid.uuid4()}"
                )
                # Normalise to the two roles the frontend expects. LiveKit
                # historical SDK variants used "input"/"output" — treat input
                # as the candidate ("user") and everything else as assistant.
                normalised_role = "user" if role in ("user", "input") else "assistant"
                self._spawn(
                    self.transcript.append(
                        external_id=external_id,
                        role=normalised_role,
                        text=text,
                        timestamp=datetime.now(timezone.utc),
                    ),
                    name="transcript-append",
                )
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "agent.transcript_capture_failed",
                    interview_id=self.interview_id,
                    error=str(exc),
                )

    async def start(self, room: rtc.Room) -> None:
        instructions = prompts.build_interview_instruction(
            self.language, self.role_title, self.job_description
        )
        agent = InterviewAgent(instructions=instructions)

        await self.session.start(
            room=room,
            agent=agent,
            room_input_options=RoomInputOptions(
                video_enabled=True,
                noise_cancellation=noise_cancellation.BVC(),
            ),
        )

        opening = prompts.build_opening_statement(self.language, self.role_title)
        await self.session.generate_reply(instructions=opening)

    async def shutdown(self) -> None:
        await self.transcript.stop()
