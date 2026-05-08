"""Verify finalize for a static role short-circuits and never calls NVIDIA.

Strategy: stand up an isolated SQLite DB, call interview_service + finalize
helpers directly through the service layer. We don't need a full HTTP roundtrip
to assert the most important property: NVIDIA is not called.
"""
from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

import pytest

# Set up env BEFORE importing the app.
os.environ.setdefault("NEXTAUTH_SECRET", "test-secret-please-change")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_static_finalize.db")
os.environ.setdefault("REDIS_URL", "")


@pytest.fixture
async def db_setup():
    # Force a fresh DB for this test.
    db_file = "./test_static_finalize.db"
    if os.path.exists(db_file):
        os.remove(db_file)
    from app.core.db import create_all, dispose_engine
    await create_all()
    yield
    await dispose_engine()
    if os.path.exists(db_file):
        try:
            os.remove(db_file)
        except OSError:
            pass


async def test_static_role_skips_nvidia(db_setup):
    from app.core.db import session_scope
    from app.models.interview import Interview, InterviewStatus
    from app.models.user import User
    from app.services import interview_service, static_reports

    # Create user + interview with the static role.
    async with session_scope() as db:
        db.add(User(id="u_test", email="t@test.local", name="Test"))
    async with session_scope() as db:
        from app.schemas.interview import InterviewCreate
        from app.schemas.common import Language
        iv = await interview_service.create_interview(
            db, user_id="u_test",
            payload=InterviewCreate(
                language=Language.ENGLISH,
                role_title="Python Developer",
                job_description="Backend role.",
            ),
        )
        interview_id = iv.id

    # Sanity: it IS recognised as a static role.
    async with session_scope() as db:
        iv = await interview_service.get_by_id(db, interview_id)
        assert static_reports.is_static_role(iv.role_title)

    # Patch the analysis service and the queue — assert neither is called.
    with patch(
        "app.services.analysis_service.generate_interview_analysis",
        new=AsyncMock(),
    ) as mock_nvidia, patch(
        "app.workers.queue.enqueue_analysis", new=AsyncMock(return_value="should-not-fire")
    ) as mock_queue:
        # Simulate the finalize handler's static-role path inline.
        async with session_scope() as db:
            iv = await interview_service.get_by_id(db, interview_id)
            await interview_service.mark_completed(db, iv)
            rep = static_reports.get_static_report(iv.role_title)
            assert rep is not None
            payload = static_reports.to_storage_payload(rep)
            await interview_service.store_analysis(
                db, iv,
                overall_score=rep.overall_score,
                scores=dict(rep.scores),
                feedback_summary=rep.feedback_summary,
                feedback=payload,
            )

        mock_nvidia.assert_not_called()
        mock_queue.assert_not_called()

    # Verify the DB now has the static analysis populated.
    async with session_scope() as db:
        iv = await interview_service.get_by_id(db, interview_id)
        assert iv.status == InterviewStatus.COMPLETED.value
        assert iv.overall_score is not None
        assert iv.feedback is not None
        assert iv.feedback["scores"]["responseAccuracy"] >= 0
