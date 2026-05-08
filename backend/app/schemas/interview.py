from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Language


class InterviewCreate(BaseModel):
    language: Language
    role_title: str | None = Field(default=None, max_length=200, alias="roleTitle")
    job_description: str = Field(..., min_length=1, max_length=20_000, alias="jobDescription")

    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)


class InterviewListItem(BaseModel):
    id: str
    language: str
    role_title: str | None = Field(default=None, alias="roleTitle")
    status: str
    created_at: datetime = Field(alias="createdAt")
    started_at: datetime | None = Field(default=None, alias="startedAt")
    ended_at: datetime | None = Field(default=None, alias="endedAt")
    overall_score: int | None = Field(default=None, alias="overallScore")
    feedback_summary: str | None = Field(default=None, alias="feedbackSummary")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class InterviewMessageRead(BaseModel):
    id: str
    external_id: str = Field(alias="externalId")
    timestamp: datetime
    role: str
    text: str

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class InterviewArtifactRead(BaseModel):
    id: str
    type: str
    source: str
    status: str
    mime_type: str = Field(alias="mimeType")
    duration_seconds: int | None = Field(default=None, alias="durationSeconds")
    created_at: datetime = Field(alias="createdAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class InterviewRead(BaseModel):
    id: str
    user_id: str = Field(alias="userId")
    language: str
    role_title: str | None = Field(default=None, alias="roleTitle")
    job_description: str = Field(alias="jobDescription")
    room_name: str = Field(alias="roomName")
    status: str
    created_at: datetime = Field(alias="createdAt")
    started_at: datetime | None = Field(default=None, alias="startedAt")
    ended_at: datetime | None = Field(default=None, alias="endedAt")
    overall_score: int | None = Field(default=None, alias="overallScore")
    scores: dict[str, Any] | None = None
    feedback_summary: str | None = Field(default=None, alias="feedbackSummary")
    feedback: dict[str, Any] | None = None
    messages: list[InterviewMessageRead] = []
    artifacts: list[InterviewArtifactRead] = []

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class InterviewMessageIn(BaseModel):
    external_id: str = Field(..., min_length=1, max_length=200, alias="externalId")
    timestamp: float
    role: Literal["user", "assistant"]
    text: str = Field(..., min_length=1, max_length=50_000)

    model_config = ConfigDict(populate_by_name=True)


class InterviewMessagesIn(BaseModel):
    messages: list[InterviewMessageIn] = Field(..., min_length=1, max_length=2_000)


class ConnectionDetailsRequest(BaseModel):
    interview_id: str = Field(..., min_length=1, alias="interviewId")
    model_config = ConfigDict(populate_by_name=True)


class ConnectionDetailsResponse(BaseModel):
    server_url: str = Field(alias="serverUrl")
    room_name: str = Field(alias="roomName")
    participant_name: str = Field(alias="participantName")
    participant_token: str = Field(alias="participantToken")
    interview_id: str = Field(alias="interviewId")

    model_config = ConfigDict(populate_by_name=True)
