"""Resume upload + analysis (delegates to Kimi K2)."""
from __future__ import annotations

import re
from io import BytesIO

import httpx
from fastapi import APIRouter, File, HTTPException, UploadFile

from app.api.deps import CurrentUserId
from app.core.config import get_settings

router = APIRouter()

_MAX_RESUME_BYTES = 5 * 1024 * 1024
_ALLOWED_EXT = {".pdf", ".docx", ".doc", ".txt"}


def _extract_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith(".txt"):
        return data.decode("utf-8", errors="ignore")
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader  # type: ignore
        except ImportError as exc:  # noqa: BLE001
            raise HTTPException(503, "PDF parser not installed") from exc
        reader = PdfReader(BytesIO(data))
        return "\n".join(p.extract_text() or "" for p in reader.pages)
    if name.endswith(".docx"):
        try:
            import docx  # type: ignore
        except ImportError as exc:  # noqa: BLE001
            raise HTTPException(503, "DOCX parser not installed") from exc
        doc = docx.Document(BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs)
    raise HTTPException(415, "Unsupported resume format")


@router.post("")
async def analyse_resume(
    user_id: CurrentUserId,  # noqa: ARG001 — auth required
    resume: UploadFile = File(...),
):
    s = get_settings()
    if not s.nvidia_api_key:
        raise HTTPException(503, "NVIDIA_API_KEY not configured")
    if not resume.filename:
        raise HTTPException(400, "Missing filename")
    ext = "." + resume.filename.rsplit(".", 1)[-1].lower()
    if ext not in _ALLOWED_EXT:
        raise HTTPException(415, "Unsupported file type")

    data = await resume.read()
    if len(data) > _MAX_RESUME_BYTES:
        raise HTTPException(413, "Resume too large")

    text = _extract_text(resume.filename, data)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        raise HTTPException(422, "Could not extract text from resume")

    prompt = (
        "Analyze this resume and return JSON with: summary, strengths (array), "
        "improvements (array), suggestedRoles (array). Resume:\n\n" + text[:30_000]
    )
    headers = {"Authorization": f"Bearer {s.nvidia_api_key}"}
    payload = {
        "model": s.nvidia_model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 4096,
        "temperature": 0.4,
    }
    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(str(s.nvidia_endpoint), headers=headers, json=payload)
    if resp.status_code >= 400:
        raise HTTPException(502, f"NVIDIA upstream error: {resp.text[:200]}")
    return {"analysis": resp.json(), "fileName": resume.filename}
