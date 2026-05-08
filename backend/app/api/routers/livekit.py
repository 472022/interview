"""LiveKit token + egress + webhook routes."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.api.deps import CurrentUserId, DBSession
from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.interview import ConnectionDetailsRequest, ConnectionDetailsResponse
from app.services import interview_service, livekit_service

router = APIRouter()
log = get_logger(__name__)


@router.post("/connection-details", response_model=ConnectionDetailsResponse)
async def connection_details(
    body: ConnectionDetailsRequest,
    user_id: CurrentUserId,
    db: DBSession,
):
    settings = get_settings()
    if not settings.livekit_url:
        raise HTTPException(500, "LIVEKIT_URL not configured")

    iv = await interview_service.get_for_user(db, user_id, body.interview_id)
    if not iv:
        raise HTTPException(404, "Not found")

    participant_name = "user"
    identity = f"{user_id}:{iv.id}"

    token = livekit_service.create_participant_token(
        identity=identity, name=participant_name,
        room_name=iv.room_name, metadata=iv.id,
    )

    if iv.status == "draft":
        await interview_service.mark_in_progress(db, iv)
        # Best-effort recording start (non-critical).
        egress = await livekit_service.start_room_composite_egress(
            room_name=iv.room_name,
            interview_id=iv.id,
            output_dir=settings.egress_output_dir,
        )
        if egress:
            await interview_service.add_artifact(
                db,
                interview_id=iv.id,
                type_="room_composite",
                source="egress",
                status="running",
                file_path=egress.file_path,
                mime_type=egress.mime_type,
                egress_id=egress.egress_id,
            )

    return ConnectionDetailsResponse(
        server_url=settings.livekit_url,
        room_name=iv.room_name,
        participant_name=participant_name,
        participant_token=token,
        interview_id=iv.id,
    )


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def livekit_webhook(request: Request, db: DBSession):
    body = await request.body()
    auth = request.headers.get("authorization")
    event = livekit_service.parse_webhook(body, auth)
    if event is None:
        raise HTTPException(401, "Invalid webhook")

    egress_info = (event.get("egress_info") or event.get("egressInfo")) or {}
    egress_id = egress_info.get("egress_id") or egress_info.get("egressId")
    if not (isinstance(egress_id, str) and egress_id):
        return {"ok": True}

    status_code = egress_info.get("status")
    duration_ns = egress_info.get("duration")
    duration_seconds = (
        int(duration_ns) // 1_000_000_000 if isinstance(duration_ns, (int, float)) else None
    )
    label = livekit_service.egress_status_label(
        int(status_code) if isinstance(status_code, (int, float)) else None
    )
    await interview_service.update_artifact_by_egress(
        db, egress_id, status=label, duration_seconds=duration_seconds
    )
    return {"ok": True}
