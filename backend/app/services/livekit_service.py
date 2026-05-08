"""LiveKit token + egress + webhook helpers."""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse, urlunparse

from livekit import api as lk_api
from nanoid import generate as nanoid_generate

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)

_EGRESS_STATUS_MAP = {
    0: "starting",
    1: "running",
    2: "complete",
    3: "failed",
    4: "aborted",
    5: "limit_reached",
}


@dataclass(slots=True)
class EgressInfo:
    egress_id: str
    file_path: str
    mime_type: str = "video/mp4"


def _to_http_url(ws_url: str) -> str:
    p = urlparse(ws_url)
    scheme = {"wss": "https", "ws": "http"}.get(p.scheme, p.scheme)
    return urlunparse((scheme, p.netloc, p.path or "/", "", "", ""))


def create_participant_token(*, identity: str, name: str, room_name: str,
                             metadata: str = "", ttl_seconds: int = 7200) -> str:
    s = get_settings()
    if not s.livekit_api_key or not s.livekit_api_secret:
        raise RuntimeError("LIVEKIT_API_KEY/LIVEKIT_API_SECRET not configured")

    token = (
        lk_api.AccessToken(s.livekit_api_key, s.livekit_api_secret)
        .with_identity(identity)
        .with_name(name)
        .with_metadata(metadata)
        .with_ttl(_seconds_to_timedelta(ttl_seconds))
        .with_grants(
            lk_api.VideoGrants(
                room=room_name,
                room_join=True,
                can_publish=True,
                can_publish_data=True,
                can_subscribe=True,
            )
        )
    )
    return token.to_jwt()


def _seconds_to_timedelta(secs: int):
    from datetime import timedelta
    return timedelta(seconds=secs)


async def start_room_composite_egress(*, room_name: str, interview_id: str,
                                      output_dir: str) -> EgressInfo | None:
    """Best-effort egress start. Returns None on failure (recording is non-critical)."""
    s = get_settings()
    if not (s.livekit_api_key and s.livekit_api_secret and s.livekit_url and output_dir):
        return None

    file_path = f"{output_dir.rstrip('/')}/{interview_id}_{nanoid_generate(size=6)}.mp4"
    host = _to_http_url(s.livekit_url)

    try:
        async with lk_api.LiveKitAPI(host, s.livekit_api_key, s.livekit_api_secret) as client:
            request = lk_api.RoomCompositeEgressRequest(
                room_name=room_name,
                file_outputs=[
                    lk_api.EncodedFileOutput(
                        file_type=lk_api.EncodedFileType.MP4,
                        filepath=file_path,
                    )
                ],
            )
            info = await client.egress.start_room_composite_egress(request)
            return EgressInfo(egress_id=info.egress_id, file_path=file_path)
    except Exception as exc:  # noqa: BLE001
        log.warning("egress.start_failed", room=room_name, error=str(exc))
        return None


def parse_webhook(body: bytes, auth_header: str | None) -> dict | None:
    """Verify a LiveKit webhook and return the event dict, or None on bad auth."""
    s = get_settings()
    if not (s.livekit_api_key and s.livekit_api_secret):
        return None
    receiver = lk_api.WebhookReceiver(
        lk_api.TokenVerifier(s.livekit_api_key, s.livekit_api_secret)
    )
    try:
        event = receiver.receive(body.decode("utf-8"), auth_header or "")
    except Exception as exc:  # noqa: BLE001
        log.warning("webhook.invalid", error=str(exc))
        return None
    # LiveKit Python SDK returns a typed object; coerce to dict.
    if hasattr(event, "to_dict"):
        return event.to_dict()
    return event  # type: ignore[return-value]


def egress_status_label(status_code: int | None) -> str:
    return _EGRESS_STATUS_MAP.get(status_code or -1, "unknown")
