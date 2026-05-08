"""Hardened input sanitization for prompt-injection-prone fields."""
from __future__ import annotations

import re
import unicodedata

import bleach

# Strip control chars except newline and tab; covers RTL overrides, zero-width joiners, etc.
_CONTROL_CHAR_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f"
    r"​-‏‪-‮⁦-⁩﻿]"
)
_MARKDOWN_HEADER_RE = re.compile(r"(?m)^#{1,6}[ \t]")
_BLANK_LINE_RUN_RE = re.compile(r"\n{3,}")


def sanitize_freeform(value: str | None, *, max_length: int) -> str:
    """Defense-in-depth string scrub for prompt-injection-prone fields.

    Steps:
    1. NFC unicode normalization
    2. Strip HTML/markdown tags via bleach
    3. Remove control chars and bidirectional override marks
    4. Demote markdown headers (would otherwise inject new prompt sections)
    5. Collapse runs of blank lines (visual structure injection)
    6. Cap to max_length
    """
    if not value:
        return ""
    text = unicodedata.normalize("NFC", str(value))
    text = bleach.clean(text, tags=[], attributes={}, strip=True)
    text = _CONTROL_CHAR_RE.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _MARKDOWN_HEADER_RE.sub("", text)
    text = _BLANK_LINE_RUN_RE.sub("\n\n", text)
    return text.strip()[:max_length]
