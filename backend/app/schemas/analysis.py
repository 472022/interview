from __future__ import annotations

from pydantic import BaseModel, Field, conint


class ScoreBreakdown(BaseModel):
    communication: conint(ge=0, le=100)  # type: ignore[valid-type]
    technical: conint(ge=0, le=100)  # type: ignore[valid-type]
    confidence: conint(ge=0, le=100)  # type: ignore[valid-type]
    coding: conint(ge=0, le=100)  # type: ignore[valid-type]
    response_accuracy: conint(ge=0, le=100) = Field(  # type: ignore[valid-type]
        alias="responseAccuracy"
    )

    model_config = {"populate_by_name": True}


class QAReviewItem(BaseModel):
    question: str = Field(..., min_length=1, max_length=2_000)
    answer: str = Field(..., min_length=1, max_length=10_000)
    improved_answer: str = Field(..., min_length=1, max_length=10_000, alias="improvedAnswer")
    score: conint(ge=0, le=100)  # type: ignore[valid-type]

    model_config = {"populate_by_name": True}


class InterviewAnalysis(BaseModel):
    overall_score: conint(ge=0, le=100) = Field(alias="overallScore")  # type: ignore[valid-type]
    scores: ScoreBreakdown
    feedback_summary: str = Field(..., min_length=1, max_length=800, alias="feedbackSummary")
    strengths: list[str] = Field(default_factory=list, max_length=20)
    weaknesses: list[str] = Field(default_factory=list, max_length=20)
    suggestions: list[str] = Field(default_factory=list, max_length=30)
    qa_review: list[QAReviewItem] = Field(default_factory=list, max_length=100, alias="qaReview")

    model_config = {"populate_by_name": True}
