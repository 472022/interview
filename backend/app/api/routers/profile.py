"""Profile read/update."""
from __future__ import annotations

import bcrypt
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import CurrentUserId, DBSession
from app.models.user import User
from app.schemas.profile import ProfileRead, ProfileUpdate

router = APIRouter()


@router.get("", response_model=ProfileRead)
async def get_profile(user_id: CurrentUserId, db: DBSession):
    user = (await db.scalars(select(User).where(User.id == user_id))).first()
    if not user:
        raise HTTPException(404, "Not found")
    return ProfileRead.model_validate(user)


@router.patch("", response_model=ProfileRead)
async def update_profile(payload: ProfileUpdate, user_id: CurrentUserId, db: DBSession):
    user = (await db.scalars(select(User).where(User.id == user_id))).first()
    if not user:
        raise HTTPException(404, "Not found")

    if payload.name is not None:
        user.name = payload.name or None

    if payload.new_password:
        if not user.password_hash or not payload.current_password:
            raise HTTPException(400, "Current password required")
        if not bcrypt.checkpw(
            payload.current_password.encode(), user.password_hash.encode()
        ):
            raise HTTPException(400, "Current password is incorrect")
        user.password_hash = bcrypt.hashpw(
            payload.new_password.encode(), bcrypt.gensalt()
        ).decode()

    await db.flush()
    return ProfileRead.model_validate(user)
