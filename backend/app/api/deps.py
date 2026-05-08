"""Common FastAPI dependencies."""
from __future__ import annotations

from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy import select

from app.core.db import get_db, session_scope
from app.models.user import User
from app.services.nextauth_jwt import InvalidTokenError, NextAuthClaims, verify_nextauth_token

# NextAuth v4 default cookie names.
_SESSION_COOKIE_NAMES = (
    "next-auth.session-token",
    "__Secure-next-auth.session-token",
)


async def _extract_session_token(
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    next_auth_session_token: Annotated[
        str | None, Cookie(alias="next-auth.session-token")
    ] = None,
    secure_next_auth_session_token: Annotated[
        str | None, Cookie(alias="__Secure-next-auth.session-token")
    ] = None,
) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    for tok in (next_auth_session_token, secure_next_auth_session_token):
        if tok:
            return tok
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing session token",
    )


async def get_current_claims(
    token: Annotated[str, Depends(_extract_session_token)],
) -> NextAuthClaims:
    try:
        return await verify_nextauth_token(token)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {exc}"
        ) from exc


async def get_current_user_id(
    claims: Annotated[NextAuthClaims, Depends(get_current_claims)],
) -> str:
    """Return the user id, upserting a thin User row if none exists yet.

    Next.js NextAuth owns user creation on its own DB. In zero-infra dev mode
    the FastAPI service has its own SQLite, so we mirror the user lazily on
    first authenticated request to keep FK invariants on `interviews.user_id`.
    """
    async with session_scope() as db:
        existing = (
            await db.scalars(select(User).where(User.id == claims.user_id))
        ).first()
        if existing is None:
            db.add(
                User(
                    id=claims.user_id,
                    email=claims.email or f"{claims.user_id}@unknown.local",
                    name=claims.name,
                )
            )
    return claims.user_id


DBSession = Annotated[AsyncSession, Depends(get_db)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]
CurrentClaims = Annotated[NextAuthClaims, Depends(get_current_claims)]
