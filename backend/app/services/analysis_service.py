"""NVIDIA Kimi K2 interview analysis client."""
from __future__ import annotations

import json
from dataclasses import dataclass

import httpx
from pydantic import ValidationError
from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.analysis import InterviewAnalysis

log = get_logger(__name__)


_SCHEMA_EXAMPLE = {
    "overallScore": 0,
    "scores": {
        "communication": 0,
        "technical": 0,
        "confidence": 0,
        "coding": 0,
        "responseAccuracy": 0,
    },
    "feedbackSummary": "",
    "strengths": [""],
    "weaknesses": [""],
    "suggestions": [""],
    "qaReview": [{"question": "", "answer": "", "improvedAnswer": "", "score": 0}],
}

_SCORE_DIMENSIONS_GUIDE = (
    "Score each of the five dimensions on a 0-100 scale based ONLY on the transcript:\n"
    "- communication: clarity, structure, vocabulary, listening behaviour\n"
    "- technical: depth and correctness of technical concepts relative to the role/JD\n"
    "- confidence: assertiveness, willingness to commit to answers, recovery from uncertainty\n"
    "- coding: code-level reasoning, complexity awareness, edge-case thinking\n"
    "- responseAccuracy: factual correctness and how directly each answer addresses the question"
)


@dataclass(slots=True)
class AnalysisResult:
    ok: bool
    analysis: InterviewAnalysis | None = None
    error: str | None = None


def _build_prompt(language: str, role_title: str | None, job_description: str,
                  transcript: list[dict[str, str]]) -> str:
    transcript_text = "\n".join(f"{m['role'].upper()}: {m['text']}" for m in transcript)
    parts = [
        "You are an expert interview coach and evaluator.",
        f"Interview language: {language}",
        f"Target role: {role_title}" if role_title else "",
        "Job description:",
        job_description,
        "",
        _SCORE_DIMENSIONS_GUIDE,
        "",
        "Transcript:",
        transcript_text or "(no transcript provided)",
        "",
        "Analyze the interview and return ONLY valid JSON (no markdown, no explanation) "
        "matching this exact schema (all five score dimensions are required):",
        json.dumps(_SCHEMA_EXAMPLE, indent=2),
    ]
    return "\n".join(p for p in parts if p)


def _extract_first_json_object(text: str) -> str:
    cleaned = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        json.loads(cleaned)
        return cleaned
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    if start < 0:
        raise ValueError("no JSON object found")
    depth = 0
    for i in range(start, len(cleaned)):
        c = cleaned[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return cleaned[start : i + 1]
    raise ValueError("unbalanced JSON braces")


async def generate_interview_analysis(
    *,
    language: str,
    role_title: str | None,
    job_description: str,
    transcript: list[dict[str, str]],
    timeout_seconds: float = 45.0,
) -> AnalysisResult:
    settings = get_settings()
    if not settings.nvidia_api_key:
        return AnalysisResult(ok=False, error="NVIDIA_API_KEY not configured")

    prompt = _build_prompt(language, role_title, job_description, transcript)
    headers = {
        "Authorization": f"Bearer {settings.nvidia_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.nvidia_model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 16384,
        "temperature": 0.4,
        "top_p": 1.0,
        "stream": False,
        "chat_template_kwargs": {"thinking": False},
    }

    try:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=8),
            retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
            reraise=True,
        ):
            with attempt:
                async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                    resp = await client.post(
                        str(settings.nvidia_endpoint), headers=headers, json=payload
                    )
                resp.raise_for_status()
                data = resp.json()
                break
    except RetryError as exc:
        return AnalysisResult(ok=False, error=f"upstream retries exhausted: {exc}")
    except httpx.HTTPStatusError as exc:
        body = exc.response.text[:200] if exc.response is not None else ""
        return AnalysisResult(
            ok=False,
            error=f"NVIDIA API {exc.response.status_code}: {body}",
        )
    except httpx.HTTPError as exc:
        return AnalysisResult(ok=False, error=f"network error: {exc}")

    text = (
        (((data or {}).get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    )
    if not text.strip():
        return AnalysisResult(ok=False, error="empty model output")

    try:
        json_str = _extract_first_json_object(text)
        analysis = InterviewAnalysis.model_validate_json(json_str)
    except (ValueError, ValidationError) as exc:
        log.warning("analysis.parse_failed", error=str(exc), preview=text[:200])
        return AnalysisResult(ok=False, error=f"schema mismatch: {exc}")

    return AnalysisResult(ok=True, analysis=analysis)
