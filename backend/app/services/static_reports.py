"""Canned demo analysis for selected role titles.

Mirror of the role keys in [agent-starter-react/lib/static-reports.ts]. The full
demo content (Q&A text, strengths, etc.) lives on the frontend — that's the
rendering source of truth. The backend only needs:
  * the same role-key normalisation, so finalize knows when to skip the LLM
  * a minimal payload to drop into the DB so the report page renders
    consistently (overall score + score breakdown + feedback summary). The
    detailed Q&A still comes from the frontend constant at render time.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(slots=True, frozen=True)
class StaticReport:
    overall_score: int
    scores: dict[str, int]
    feedback_summary: str
    strengths: list[str]
    weaknesses: list[str]
    suggestions: list[str]
    qa_review: list[dict[str, object]]


_PYTHON_DEVELOPER = StaticReport(
    overall_score=84,
    scores={
        "communication": 86,
        "technical": 88,
        "confidence": 79,
        "coding": 82,
        "responseAccuracy": 85,
    },
    feedback_summary=(
        "Strong overall performance for a Python developer role. The candidate "
        "demonstrated solid command of core language semantics, async/concurrency "
        "trade-offs, and pragmatic library choices. Communication was clear and "
        "structured; the main areas to grow are deeper systems-level reasoning "
        "and more rigour around testing strategy."
    ),
    strengths=[
        "Clear explanation of the GIL and when to reach for multiprocessing vs threads vs asyncio.",
        "Pragmatic tooling choices (FastAPI, Pydantic, SQLAlchemy) with justified trade-offs.",
        "Comfortable narrating thought process while writing code; explained complexity unprompted.",
    ],
    weaknesses=[
        "Profiling answers stayed high level — no concrete mention of cProfile / py-spy.",
        "Testing focused on unit tests; little detail on integration tests or property-based testing.",
        "Sometimes hedged on architectural trade-offs when a clear opinion would have landed better.",
    ],
    suggestions=[
        "Practice profiling a real workload end-to-end (cProfile → snakeviz → fix → re-measure).",
        "Read pytest fixtures + parametrize patterns; try Hypothesis on a small library.",
        "When asked 'X or Y?', state your pick first and qualify after.",
    ],
    qa_review=[],  # Frontend keeps the long-form Q&A; not duplicated here.
)


_FRONTEND_DEVELOPER = StaticReport(
    overall_score=81,
    scores={
        "communication": 84,
        "technical": 80,
        "confidence": 76,
        "coding": 83,
        "responseAccuracy": 82,
    },
    feedback_summary=(
        "A capable frontend developer with strong React fundamentals and a healthy "
        "product mindset. The candidate explained rendering and state-management "
        "concepts clearly, and reasoned well about accessibility and performance. "
        "Areas to grow: deeper browser-internals knowledge and a more structured "
        "approach to state architecture decisions."
    ),
    strengths=[
        "Strong grasp of React reconciliation; explained why stable keys matter.",
        "Good accessibility instincts: semantic HTML, focus management, ARIA only when needed.",
        "Pragmatic about CSS and framework choices — talks about trade-offs without religion.",
    ],
    weaknesses=[
        "Browser internals (event loop, microtasks vs tasks, paint vs composite) stayed surface-level.",
        "State-management decisions felt ad hoc; no clear heuristic for context vs Zustand/Redux.",
        "Performance answers focused on bundle size more than runtime perf (long tasks, INP).",
    ],
    suggestions=[
        "Read Jake Archibald's 'In the Loop' talk to round out the browser-internals story.",
        "Adopt a written rule of thumb for context vs store and have a story for why.",
        "Profile a real Next.js page with React DevTools + Lighthouse; talk about INP and LCP.",
    ],
    qa_review=[],
)


# Normalisation: lowercase + collapse internal whitespace. Matches the
# `.trim().toLowerCase().replace(/\s+/g, ' ')` used on the frontend.
_STATIC_REPORTS: Final[dict[str, StaticReport]] = {
    "python developer": _PYTHON_DEVELOPER,
    "frontend developer": _FRONTEND_DEVELOPER,
}

STATIC_REPORT_ROLES: Final[tuple[str, ...]] = tuple(_STATIC_REPORTS.keys())


def _normalise(role_title: str | None) -> str | None:
    if not role_title:
        return None
    return " ".join(role_title.split()).strip().lower() or None


def is_static_role(role_title: str | None) -> bool:
    key = _normalise(role_title)
    return key is not None and key in _STATIC_REPORTS


def get_static_report(role_title: str | None) -> StaticReport | None:
    key = _normalise(role_title)
    if key is None:
        return None
    return _STATIC_REPORTS.get(key)


def to_storage_payload(report: StaticReport) -> dict:
    """Shape matches what `interview_service.store_analysis` writes to the DB.

    Mirrors the `InterviewAnalysis.model_dump(by_alias=True)` shape so the
    frontend's existing render path (which reads `feedback.qaReview`,
    `feedback.strengths`, etc.) works identically for static and live cases.
    """
    return {
        "overallScore": report.overall_score,
        "scores": dict(report.scores),
        "feedbackSummary": report.feedback_summary,
        "strengths": list(report.strengths),
        "weaknesses": list(report.weaknesses),
        "suggestions": list(report.suggestions),
        "qaReview": list(report.qa_review),
    }
