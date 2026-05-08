from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ProfileRead(BaseModel):
    id: str
    email: EmailStr
    name: str | None = None
    created_at: datetime = Field(alias="createdAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    current_password: str | None = Field(default=None, min_length=8, max_length=72,
                                         alias="currentPassword")
    new_password: str | None = Field(default=None, min_length=8, max_length=72,
                                     alias="newPassword")

    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)
