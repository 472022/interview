"""Pydantic schemas for DataPacket payloads exchanged with the frontend."""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.core.logging import get_logger
from app.schemas.common import Language

CONFIG_TOPIC = "interview.config"
CONTROL_TOPIC = "interview.control"

log = get_logger(__name__)


class InterviewConfigPacket(BaseModel):
    type: Literal["INTERVIEW_CONFIG"]
    interview_id: str | None = Field(default=None, alias="interviewId")
    language: str | None = None
    role_title: str | None = Field(default=None, alias="roleTitle")
    job_description: str | None = Field(default=None, alias="jobDescription")

    model_config = {"populate_by_name": True}

    @property
    def language_enum(self) -> Language:
        return Language.coerce(self.language)


class CameraStatusPacket(BaseModel):
    type: Literal["CAMERA_STATUS"]
    enabled: bool


def parse_config(raw: bytes) -> InterviewConfigPacket | None:
    try:
        payload = json.loads(raw.decode("utf-8"))
        return InterviewConfigPacket.model_validate(payload)
    except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
        log.debug("transport.config.parse_failed", error=str(exc))
        return None


def parse_control(raw: bytes) -> CameraStatusPacket | None:
    try:
        payload = json.loads(raw.decode("utf-8"))
        return CameraStatusPacket.model_validate(payload)
    except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
        log.debug("transport.control.parse_failed", error=str(exc))
        return None
