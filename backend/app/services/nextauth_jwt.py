"""Verify NextAuth.js v4 session JWTs (encrypted JWE) issued by the Next.js frontend.

NextAuth v4 emits a `dir` JWE; content encryption is `A256GCM` (key length 32) on
recent versions and `A256CBC-HS512` (key length 64) on older 4.x. We auto-detect
from the JWE header and derive the key with HKDF-SHA256.

We DO NOT issue these tokens — the frontend continues to own NextAuth.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from jose import jwe
from jose.exceptions import JWEError

from app.core.cache import cache_get, cache_set
from app.core.config import get_settings

_HKDF_INFO_LEGACY = b"NextAuth.js Generated Encryption Key"
_HKDF_INFO_V4 = b"NextAuth.js Generated Encryption Key (cookieName=)"


def _derive_key(secret: str, length: int, info: bytes) -> bytes:
    return HKDF(algorithm=SHA256(), length=length, salt=b"", info=info).derive(
        secret.encode("utf-8")
    )


@dataclass(slots=True, frozen=True)
class NextAuthClaims:
    user_id: str
    email: str | None
    name: str | None
    raw: dict


class InvalidTokenError(Exception):
    pass


def _decode_header(token: str) -> dict:
    import base64

    try:
        header_b64 = token.split(".", 1)[0]
        padded = header_b64 + "=" * (-len(header_b64) % 4)
        return json.loads(base64.urlsafe_b64decode(padded))
    except Exception as exc:  # noqa: BLE001
        raise InvalidTokenError(f"unparseable JWE header: {exc}") from exc


def _try_decrypt(token: str, secret: str) -> bytes:
    """Try every (key-length × HKDF-info) combination NextAuth has used."""
    header = _decode_header(token)
    enc = header.get("enc")
    key_length = {"A256GCM": 32, "A256CBC-HS512": 64}.get(enc, 32)

    last_err: Exception | None = None
    for info in (_HKDF_INFO_LEGACY, _HKDF_INFO_V4):
        try:
            key = _derive_key(secret, key_length, info)
            return jwe.decrypt(token, key)
        except (JWEError, ValueError) as exc:
            last_err = exc
            continue
    raise InvalidTokenError(f"JWE decryption failed: {last_err}")


async def verify_nextauth_token(token: str) -> NextAuthClaims:
    """Decrypt + validate a NextAuth JWE. Cached for 60 s by token hash."""
    if not token:
        raise InvalidTokenError("empty token")
    settings = get_settings()
    if not settings.nextauth_secret:
        raise InvalidTokenError("NEXTAUTH_SECRET not configured")

    cache_key = f"nxt:jwt:{hash(token) & 0xFFFFFFFFFFFFFFFF:016x}"
    cached = await cache_get(cache_key)
    if cached:
        payload = json.loads(cached)
    else:
        plaintext = _try_decrypt(token, settings.nextauth_secret)
        try:
            payload = json.loads(plaintext)
        except json.JSONDecodeError as exc:
            raise InvalidTokenError(f"token plaintext is not JSON: {exc}") from exc
        ttl = 60
        if isinstance(payload.get("exp"), (int, float)):
            ttl = max(1, min(ttl, int(payload["exp"]) - int(time.time())))
        await cache_set(cache_key, json.dumps(payload), ttl=ttl)

    if isinstance(payload.get("exp"), (int, float)) and payload["exp"] < time.time():
        raise InvalidTokenError("token expired")

    uid = payload.get("uid") or payload.get("sub")
    if not isinstance(uid, str) or not uid:
        raise InvalidTokenError("missing uid claim")

    return NextAuthClaims(
        user_id=uid,
        email=payload.get("email") if isinstance(payload.get("email"), str) else None,
        name=payload.get("name") if isinstance(payload.get("name"), str) else None,
        raw=payload,
    )
