from __future__ import annotations

from enum import Enum


class Language(str, Enum):
    ENGLISH = "English"
    HINDI = "Hindi"
    MARATHI = "Marathi"

    @classmethod
    def coerce(cls, value: str | None) -> "Language":
        if not value:
            return cls.ENGLISH
        try:
            return cls(value.strip())
        except ValueError:
            return cls.ENGLISH
