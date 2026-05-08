"""Artifact upload (streaming) + download."""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.api.deps import CurrentUserId, DBSession
from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.interview import InterviewArtifact
from app.services import interview_service

router = APIRouter()
log = get_logger(__name__)

_MIME_EXT = {
    "video/webm": ".webm",
    "video/mp4": ".mp4",
    "video/x-matroska": ".mkv",
}

_SAFE_MIME_RE = re.compile(r"^[\w\.\-]+/[\w\.\-]+(;[\w\.\-=, ]+)*$")


@router.post("/{interview_id}/artifacts", status_code=201)
async def upload_recording(
    interview_id: str,
    request: Request,
    user_id: CurrentUserId,
    db: DBSession,
):
    iv = await interview_service.get_for_user(db, user_id, interview_id)
    if not iv:
        raise HTTPException(404, "Not found")

    settings = get_settings()
    raw_mime = request.headers.get("content-type") or "application/octet-stream"
    if not _SAFE_MIME_RE.match(raw_mime):
        raise HTTPException(400, "Invalid Content-Type")

    base_mime = raw_mime.split(";", 1)[0].strip().lower()
    ext = _MIME_EXT.get(base_mime, ".bin")
    duration_header = request.headers.get("x-recording-duration")
    duration: int | None = None
    if duration_header:
        try:
            duration = max(0, min(settings.artifact_max_duration_seconds, int(duration_header)))
        except ValueError:
            duration = None

    out_dir = Path(settings.egress_output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    file_path = out_dir / f"{interview_id}-{uuid.uuid4()}{ext}"

    written = 0
    cap = settings.artifact_max_bytes
    try:
        with file_path.open("wb") as fh:
            async for chunk in request.stream():
                if not chunk:
                    continue
                written += len(chunk)
                if written > cap:
                    raise HTTPException(413, "Recording too large")
                fh.write(chunk)
    except Exception:
        if file_path.exists():
            os.remove(file_path)
        raise

    art = await interview_service.add_artifact(
        db,
        interview_id=interview_id,
        type_="screen_recording",
        source="client",
        status="ready",
        file_path=str(file_path),
        mime_type=raw_mime,
        egress_id=f"client-{uuid.uuid4()}",
        duration_seconds=duration,
    )
    return {
        "artifact": {
            "id": art.id,
            "type": art.type,
            "mimeType": art.mime_type,
            "durationSeconds": art.duration_seconds,
        }
    }


@router.get("/{interview_id}/artifacts/{artifact_id}")
async def download_artifact(
    interview_id: str,
    artifact_id: str,
    user_id: CurrentUserId,
    db: DBSession,
):
    iv = await interview_service.get_for_user(db, user_id, interview_id)
    if not iv:
        raise HTTPException(404, "Not found")
    stmt = select(InterviewArtifact).where(
        InterviewArtifact.id == artifact_id,
        InterviewArtifact.interview_id == interview_id,
    )
    art = (await db.scalars(stmt)).first()
    if not art or not Path(art.file_path).is_file():
        raise HTTPException(404, "Artifact not found")
    return FileResponse(path=art.file_path, media_type=art.mime_type, filename=Path(art.file_path).name)
