"""Tests for the nightly pipeline orchestration (run_nightly_pipeline).

These are unit tests that mock all dependencies — no database or real LLM calls.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.pipeline import SharedPipelineResult


def _make_shared_result(run_id=None, clusters=None):
    """Helper to create a SharedPipelineResult for testing."""
    return SharedPipelineResult(
        filtered_posts=[{"id": "p1"}, {"id": "p2"}],
        clusters=clusters or [{"id": "c1"}, {"id": "c2"}],
        total_scanned=100,
        source_breakdown={"hn": 50, "reddit": 50},
        run_id=run_id or uuid.uuid4(),
        evidence_results=[],
        research_results=[],
    )


def _make_user(user_id=None, email="test@example.com"):
    """Helper to create a mock User object."""
    user = MagicMock()
    user.id = user_id or uuid.uuid4()
    user.email = email
    user.is_active = True
    return user


# ── Shared stages ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_nightly_pipeline_no_sources():
    """If run_shared_stages returns None, pipeline returns no_sources."""
    from app.services.pipeline_factory import run_nightly_pipeline

    mock_pipeline = AsyncMock()
    mock_pipeline.run_shared_stages = AsyncMock(return_value=None)

    with patch("app.services.pipeline_factory.create_pipeline", new_callable=AsyncMock, return_value=mock_pipeline):
        result = await run_nightly_pipeline.__wrapped__()

    assert result["status"] == "no_sources"


@pytest.mark.asyncio
async def test_nightly_pipeline_no_eligible_users():
    """If no eligible users, pipeline returns no_users."""
    from app.services.pipeline_factory import run_nightly_pipeline

    run_id = uuid.uuid4()
    shared = _make_shared_result(run_id=run_id)

    mock_pipeline = AsyncMock()
    mock_pipeline.run_shared_stages = AsyncMock(return_value=shared)

    mock_user_repo = AsyncMock()
    mock_user_repo.list_eligible_for_nightly = AsyncMock(return_value=[])

    with patch("app.services.pipeline_factory.create_pipeline", new_callable=AsyncMock, return_value=mock_pipeline):
        with patch("app.services.pipeline_factory.async_session") as mock_session_factory:
            mock_session = AsyncMock()
            mock_session_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
            mock_session_factory.return_value.__aexit__ = AsyncMock(return_value=False)
            with patch("app.services.pipeline_factory.UserRepo", return_value=mock_user_repo):
                result = await run_nightly_pipeline.__wrapped__()

    assert result["status"] == "no_users"
    assert str(run_id) == result["run_id"]


# ── Fan-out per-user stages ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_nightly_pipeline_fan_out_calls_run_for_user():
    """Nightly pipeline calls run_for_user for each eligible user."""
    from app.services.pipeline_factory import run_nightly_pipeline

    run_id = uuid.uuid4()
    shared = _make_shared_result(run_id=run_id)

    user1 = _make_user(email="user1@test.com")
    user2 = _make_user(email="user2@test.com")

    mock_pipeline = AsyncMock()
    mock_pipeline.run_shared_stages = AsyncMock(return_value=shared)

    # Per-user pipelines
    mock_user_pipeline = AsyncMock()
    mock_user_pipeline.run_for_user = AsyncMock(return_value={
        "report_id": str(uuid.uuid4()),
        "report_date": "2026-03-07",
        "opportunities": 5,
    })

    mock_user_repo = AsyncMock()
    mock_user_repo.list_eligible_for_nightly = AsyncMock(return_value=[user1, user2])

    # Mock the PipelineRunRepo to not skip any users
    mock_run_repo = AsyncMock()
    mock_run_repo.get_user_run_by_run_and_user = AsyncMock(return_value=None)

    # Mock the DB execute for conflict check to return no conflicts
    mock_db_result = MagicMock()
    mock_db_result.scalars.return_value.first.return_value = None

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_db_result)

    call_count = 0

    def make_session_context():
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=mock_session)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    with patch("app.services.pipeline_factory.create_pipeline", new_callable=AsyncMock) as mock_create:
        # First call returns shared pipeline, subsequent calls return user pipelines
        mock_create.side_effect = [mock_pipeline, mock_user_pipeline, mock_user_pipeline]
        with patch("app.services.pipeline_factory.async_session", side_effect=make_session_context):
            with patch("app.services.pipeline_factory.UserRepo", return_value=mock_user_repo):
                with patch("app.services.pipeline_factory.PipelineRunRepo", return_value=mock_run_repo):
                    with patch("app.services.pipeline_factory.NotificationService") as mock_notifier_cls:
                        mock_notifier = AsyncMock()
                        mock_notifier_cls.return_value = mock_notifier
                        # Mock the high_priority_ids query
                        with patch("app.services.pipeline_factory.select"):
                            result = await run_nightly_pipeline.__wrapped__()

    assert result["status"] == "completed"
    assert result["users_processed"] == 2
    assert result["users_failed"] == 0
    # run_for_user should be called for each user
    assert mock_user_pipeline.run_for_user.call_count == 2


@pytest.mark.asyncio
async def test_nightly_pipeline_skips_completed_users_on_retry():
    """Users already completed in the current run are skipped on retry."""
    from app.services.pipeline_factory import run_nightly_pipeline

    run_id = uuid.uuid4()
    shared = _make_shared_result(run_id=run_id)

    user1 = _make_user(email="completed@test.com")
    user2 = _make_user(email="pending@test.com")

    mock_pipeline = AsyncMock()
    mock_pipeline.run_shared_stages = AsyncMock(return_value=shared)

    mock_user_pipeline = AsyncMock()
    mock_user_pipeline.run_for_user = AsyncMock(return_value={
        "report_id": str(uuid.uuid4()),
        "report_date": "2026-03-07",
        "opportunities": 3,
    })

    mock_user_repo = AsyncMock()
    mock_user_repo.list_eligible_for_nightly = AsyncMock(return_value=[user1, user2])

    # user1 already completed, user2 not
    completed_ur = MagicMock()
    completed_ur.status = "completed"

    mock_run_repo = AsyncMock()

    async def mock_get_user_run(rid, uid):
        if uid == user1.id:
            return completed_ur
        return None

    mock_run_repo.get_user_run_by_run_and_user = AsyncMock(side_effect=mock_get_user_run)

    # No conflict check results
    mock_db_result = MagicMock()
    mock_db_result.scalars.return_value.first.return_value = None
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_db_result)

    def make_session_context():
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=mock_session)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    with patch("app.services.pipeline_factory.create_pipeline", new_callable=AsyncMock) as mock_create:
        mock_create.side_effect = [mock_pipeline, mock_user_pipeline]
        with patch("app.services.pipeline_factory.async_session", side_effect=make_session_context):
            with patch("app.services.pipeline_factory.UserRepo", return_value=mock_user_repo):
                with patch("app.services.pipeline_factory.PipelineRunRepo", return_value=mock_run_repo):
                    with patch("app.services.pipeline_factory.NotificationService") as mock_notifier_cls:
                        mock_notifier = AsyncMock()
                        mock_notifier_cls.return_value = mock_notifier
                        with patch("app.services.pipeline_factory.select"):
                            result = await run_nightly_pipeline.__wrapped__()

    assert result["status"] == "completed"
    assert result["users_processed"] == 1
    assert result["users_skipped"] == 1
    # Only user2 should have been processed
    assert mock_user_pipeline.run_for_user.call_count == 1
    call_args = mock_user_pipeline.run_for_user.call_args
    assert call_args[0][0] == user2.id


@pytest.mark.asyncio
async def test_nightly_pipeline_raises_when_all_users_fail():
    """If all user runs fail, RuntimeError is raised for scheduler retry."""
    from app.services.pipeline_factory import run_nightly_pipeline

    run_id = uuid.uuid4()
    shared = _make_shared_result(run_id=run_id)

    user1 = _make_user(email="user1@test.com")

    mock_pipeline = AsyncMock()
    mock_pipeline.run_shared_stages = AsyncMock(return_value=shared)

    # Per-user pipeline that always fails
    mock_user_pipeline = AsyncMock()
    mock_user_pipeline.run_for_user = AsyncMock(side_effect=Exception("analysis failed"))

    mock_user_repo = AsyncMock()
    mock_user_repo.list_eligible_for_nightly = AsyncMock(return_value=[user1])

    mock_run_repo = AsyncMock()
    mock_run_repo.get_user_run_by_run_and_user = AsyncMock(return_value=None)

    mock_db_result = MagicMock()
    mock_db_result.scalars.return_value.first.return_value = None
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_db_result)

    def make_session_context():
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=mock_session)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    with patch("app.services.pipeline_factory.create_pipeline", new_callable=AsyncMock) as mock_create:
        mock_create.side_effect = [mock_pipeline, mock_user_pipeline]
        with patch("app.services.pipeline_factory.async_session", side_effect=make_session_context):
            with patch("app.services.pipeline_factory.UserRepo", return_value=mock_user_repo):
                with patch("app.services.pipeline_factory.PipelineRunRepo", return_value=mock_run_repo):
                    with patch("app.services.pipeline_factory.NotificationService") as mock_notifier_cls:
                        mock_notifier = AsyncMock()
                        mock_notifier_cls.return_value = mock_notifier
                        with pytest.raises(RuntimeError, match="all .* users failed"):
                            await run_nightly_pipeline.__wrapped__()


@pytest.mark.asyncio
async def test_nightly_pipeline_partial_failure_still_completes():
    """If some users fail but others succeed, pipeline completes (no raise)."""
    from app.services.pipeline_factory import run_nightly_pipeline

    run_id = uuid.uuid4()
    shared = _make_shared_result(run_id=run_id)

    user_ok = _make_user(email="ok@test.com")
    user_fail = _make_user(email="fail@test.com")

    mock_pipeline = AsyncMock()
    mock_pipeline.run_shared_stages = AsyncMock(return_value=shared)

    # user_ok succeeds, user_fail fails
    ok_pipeline = AsyncMock()
    ok_pipeline.run_for_user = AsyncMock(return_value={
        "report_id": str(uuid.uuid4()),
        "report_date": "2026-03-07",
        "opportunities": 3,
    })

    fail_pipeline = AsyncMock()
    fail_pipeline.run_for_user = AsyncMock(side_effect=Exception("user-specific error"))

    mock_user_repo = AsyncMock()
    mock_user_repo.list_eligible_for_nightly = AsyncMock(return_value=[user_ok, user_fail])

    mock_run_repo = AsyncMock()
    mock_run_repo.get_user_run_by_run_and_user = AsyncMock(return_value=None)

    mock_db_result = MagicMock()
    mock_db_result.scalars.return_value.first.return_value = None
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_db_result)

    def make_session_context():
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=mock_session)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    with patch("app.services.pipeline_factory.create_pipeline", new_callable=AsyncMock) as mock_create:
        mock_create.side_effect = [mock_pipeline, ok_pipeline, fail_pipeline]
        with patch("app.services.pipeline_factory.async_session", side_effect=make_session_context):
            with patch("app.services.pipeline_factory.UserRepo", return_value=mock_user_repo):
                with patch("app.services.pipeline_factory.PipelineRunRepo", return_value=mock_run_repo):
                    with patch("app.services.pipeline_factory.NotificationService") as mock_notifier_cls:
                        mock_notifier = AsyncMock()
                        mock_notifier_cls.return_value = mock_notifier
                        with patch("app.services.pipeline_factory.select"):
                            result = await run_nightly_pipeline.__wrapped__()

    assert result["status"] == "completed"
    assert result["users_processed"] == 1
    assert result["users_failed"] == 1
    assert result["errors"] is not None
    assert len(result["errors"]) == 1


@pytest.mark.asyncio
async def test_nightly_pipeline_sends_notifications():
    """Successful user runs trigger report_ready notifications."""
    from app.services.pipeline_factory import run_nightly_pipeline

    run_id = uuid.uuid4()
    report_id = str(uuid.uuid4())
    shared = _make_shared_result(run_id=run_id)

    user1 = _make_user(email="user1@test.com")

    mock_pipeline = AsyncMock()
    mock_pipeline.run_shared_stages = AsyncMock(return_value=shared)

    mock_user_pipeline = AsyncMock()
    mock_user_pipeline.run_for_user = AsyncMock(return_value={
        "report_id": report_id,
        "report_date": "2026-03-07",
        "opportunities": 5,
    })

    mock_user_repo = AsyncMock()
    mock_user_repo.list_eligible_for_nightly = AsyncMock(return_value=[user1])

    mock_run_repo = AsyncMock()
    mock_run_repo.get_user_run_by_run_and_user = AsyncMock(return_value=None)

    mock_db_result = MagicMock()
    mock_db_result.scalars.return_value.first.return_value = None
    # For the high_priority_ids query
    mock_hp_result = MagicMock()
    mock_hp_result.scalar_one_or_none.return_value = ["opp1", "opp2"]
    mock_session = AsyncMock()

    call_idx = [0]

    async def mock_execute(stmt):
        call_idx[0] += 1
        # The first execute in each context is for conflict check or high_priority
        return mock_db_result

    mock_session.execute = AsyncMock(side_effect=mock_execute)

    def make_session_context():
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=mock_session)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    with patch("app.services.pipeline_factory.create_pipeline", new_callable=AsyncMock) as mock_create:
        mock_create.side_effect = [mock_pipeline, mock_user_pipeline]
        with patch("app.services.pipeline_factory.async_session", side_effect=make_session_context):
            with patch("app.services.pipeline_factory.UserRepo", return_value=mock_user_repo):
                with patch("app.services.pipeline_factory.PipelineRunRepo", return_value=mock_run_repo):
                    with patch("app.services.pipeline_factory.NotificationService") as mock_notifier_cls:
                        mock_notifier = AsyncMock()
                        mock_notifier_cls.return_value = mock_notifier
                        with patch("app.services.pipeline_factory.select"):
                            result = await run_nightly_pipeline.__wrapped__()

    assert result["status"] == "completed"
    # notify_report_ready should be called for the successful user
    mock_notifier.notify_report_ready.assert_called_once()
    call_kwargs = mock_notifier.notify_report_ready.call_args.kwargs
    assert call_kwargs["user_id"] == user1.id
    assert call_kwargs["opportunities_count"] == 5


@pytest.mark.asyncio
async def test_nightly_pipeline_all_skipped():
    """If all users are skipped, returns all_skipped status."""
    from app.services.pipeline_factory import run_nightly_pipeline

    run_id = uuid.uuid4()
    shared = _make_shared_result(run_id=run_id)

    user1 = _make_user(email="already-done@test.com")

    mock_pipeline = AsyncMock()
    mock_pipeline.run_shared_stages = AsyncMock(return_value=shared)

    mock_user_repo = AsyncMock()
    mock_user_repo.list_eligible_for_nightly = AsyncMock(return_value=[user1])

    # User already completed
    completed_ur = MagicMock()
    completed_ur.status = "completed"

    mock_run_repo = AsyncMock()
    mock_run_repo.get_user_run_by_run_and_user = AsyncMock(return_value=completed_ur)

    mock_session = AsyncMock()

    def make_session_context():
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=mock_session)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    with patch("app.services.pipeline_factory.create_pipeline", new_callable=AsyncMock, return_value=mock_pipeline):
        with patch("app.services.pipeline_factory.async_session", side_effect=make_session_context):
            with patch("app.services.pipeline_factory.UserRepo", return_value=mock_user_repo):
                with patch("app.services.pipeline_factory.PipelineRunRepo", return_value=mock_run_repo):
                    result = await run_nightly_pipeline.__wrapped__()

    assert result["status"] == "all_skipped"
    assert result["users_skipped"] == 1


@pytest.mark.asyncio
async def test_nightly_pipeline_resume_run_id_forwarded():
    """resume_run_id is forwarded to run_shared_stages."""
    from app.services.pipeline_factory import run_nightly_pipeline

    resume_id = uuid.uuid4()
    shared = _make_shared_result(run_id=resume_id)

    mock_pipeline = AsyncMock()
    mock_pipeline.run_shared_stages = AsyncMock(return_value=shared)

    mock_user_repo = AsyncMock()
    mock_user_repo.list_eligible_for_nightly = AsyncMock(return_value=[])

    with patch("app.services.pipeline_factory.create_pipeline", new_callable=AsyncMock, return_value=mock_pipeline):
        with patch("app.services.pipeline_factory.async_session") as mock_session_factory:
            mock_session = AsyncMock()
            mock_session_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
            mock_session_factory.return_value.__aexit__ = AsyncMock(return_value=False)
            with patch("app.services.pipeline_factory.UserRepo", return_value=mock_user_repo):
                result = await run_nightly_pipeline.__wrapped__(resume_run_id=resume_id)

    # Verify resume_run_id was passed to run_shared_stages
    mock_pipeline.run_shared_stages.assert_called_once_with(resume_run_id=resume_id)
    assert result["status"] == "no_users"
