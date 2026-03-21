import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.repos.pipeline_run_repo import PipelineRunRepo
from app.models.pipeline_run import PipelineRun, PipelineUserRun


def test_pipeline_run_repo_instantiates():
    session = AsyncMock()
    repo = PipelineRunRepo(session)
    assert repo is not None
    assert repo.session is session


def test_pipeline_run_repo_has_required_methods():
    repo = PipelineRunRepo(AsyncMock())
    assert hasattr(repo, "list_runs")
    assert hasattr(repo, "count_runs")
    assert hasattr(repo, "get_user_runs_for_run")
    assert hasattr(repo, "get_today_running_run")
    assert hasattr(repo, "mark_running_as_failed")
    assert hasattr(repo, "get_run_error_class")


@pytest.mark.anyio
async def test_list_runs_returns_ordered_results():
    runs = [MagicMock(spec=PipelineRun), MagicMock(spec=PipelineRun)]
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = runs

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = PipelineRunRepo(session)

    result = await repo.list_runs()

    assert result == runs
    assert len(result) == 2
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_list_runs_with_pagination():
    runs = [MagicMock(spec=PipelineRun)]
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = runs

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = PipelineRunRepo(session)

    result = await repo.list_runs(offset=10, limit=5)

    assert result == runs
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_list_runs_returns_empty_list():
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = PipelineRunRepo(session)

    result = await repo.list_runs()

    assert result == []
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_count_runs_returns_count():
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalar=MagicMock(return_value=42))
    )
    repo = PipelineRunRepo(session)

    count = await repo.count_runs()

    assert count == 42
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_count_runs_returns_zero_when_none():
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalar=MagicMock(return_value=None))
    )
    repo = PipelineRunRepo(session)

    count = await repo.count_runs()

    assert count == 0


@pytest.mark.anyio
async def test_get_user_runs_for_run_returns_results():
    user_runs = [
        MagicMock(spec=PipelineUserRun),
        MagicMock(spec=PipelineUserRun),
    ]
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = user_runs

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = PipelineRunRepo(session)

    run_id = uuid.uuid4()
    result = await repo.get_user_runs_for_run(run_id)

    assert result == user_runs
    assert len(result) == 2
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_get_user_runs_for_run_returns_empty_list():
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = PipelineRunRepo(session)

    run_id = uuid.uuid4()
    result = await repo.get_user_runs_for_run(run_id)

    assert result == []
    session.execute.assert_awaited_once()


# ── mark_failed tests ──────────────────────────────────────────────


@pytest.mark.anyio
async def test_mark_failed_with_explicit_error_class():
    """mark_failed should pass error_class='permanent' to update_run."""
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    run_id = uuid.uuid4()
    with patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update:
        await repo.mark_failed(run_id, "filtering", "LLM key invalid", error_class="permanent")

        mock_update.assert_awaited_once_with(
            run_id,
            status="failed",
            failed_stage="filtering",
            error_message="LLM key invalid",
            error_class="permanent",
        )


@pytest.mark.anyio
async def test_mark_failed_with_default_error_class():
    """mark_failed should default error_class to 'transient'."""
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    run_id = uuid.uuid4()
    with patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update:
        await repo.mark_failed(run_id, "collecting", "Connection timeout")

        mock_update.assert_awaited_once_with(
            run_id,
            status="failed",
            failed_stage="collecting",
            error_message="Connection timeout",
            error_class="transient",
        )


@pytest.mark.anyio
async def test_mark_failed_truncates_long_error():
    """mark_failed should truncate error_message to 2000 chars."""
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    run_id = uuid.uuid4()
    long_error = "x" * 5000
    with patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update:
        await repo.mark_failed(run_id, "collecting", long_error)

        call_kwargs = mock_update.call_args[1]
        assert len(call_kwargs["error_message"]) == 2000


@pytest.mark.anyio
async def test_mark_failed_handles_none_error():
    """mark_failed should set error_message to None when error is empty."""
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    run_id = uuid.uuid4()
    with patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update:
        await repo.mark_failed(run_id, "collecting", "")

        call_kwargs = mock_update.call_args[1]
        assert call_kwargs["error_message"] is None


# ── get_today_running_run tests ────────────────────────────────────


@pytest.mark.anyio
async def test_get_today_running_run_finds_running_run():
    """Should return a PipelineRun when one is running today."""
    mock_run = MagicMock(spec=PipelineRun)
    mock_run.status = "collecting"

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_run

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = PipelineRunRepo(session)

    result = await repo.get_today_running_run()

    assert result == mock_run
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_get_today_running_run_returns_none_when_all_completed():
    """Should return None when no non-terminal runs exist today."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = PipelineRunRepo(session)

    result = await repo.get_today_running_run()

    assert result is None
    session.execute.assert_awaited_once()


# ── mark_running_as_failed tests ───────────────────────────────────


def _make_mock_run(**kwargs):
    """Helper to create a mock PipelineRun with configurable stage timestamps."""
    run = MagicMock(spec=PipelineRun)
    run.id = uuid.uuid4()
    run.status = kwargs.get("status", "collecting")
    run.collection_done_at = kwargs.get("collection_done_at", None)
    run.stage1_done_at = kwargs.get("stage1_done_at", None)
    run.stage2_done_at = kwargs.get("stage2_done_at", None)
    run.evidence_done_at = kwargs.get("evidence_done_at", None)
    run.research_done_at = kwargs.get("research_done_at", None)
    return run


@pytest.mark.anyio
async def test_mark_running_as_failed_no_running_run():
    """Should return None when no running run is found today."""
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    with patch.object(repo, "get_today_running_run", new_callable=AsyncMock, return_value=None):
        result = await repo.mark_running_as_failed("Some error")

    assert result is None


@pytest.mark.anyio
async def test_mark_running_as_failed_infers_collecting():
    """No timestamps set -> failed_stage should be 'collecting'."""
    mock_run = _make_mock_run()
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    with (
        patch.object(repo, "get_today_running_run", new_callable=AsyncMock, return_value=mock_run),
        patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update,
    ):
        result = await repo.mark_running_as_failed("Crash during collection")

    assert result == mock_run.id
    call_kwargs = mock_update.call_args[1]
    assert call_kwargs["failed_stage"] == "collecting"
    assert call_kwargs["error_class"] == "transient"


@pytest.mark.anyio
async def test_mark_running_as_failed_infers_filtering():
    """collection_done_at set -> failed_stage should be 'filtering'."""
    now = datetime.now(timezone.utc)
    mock_run = _make_mock_run(collection_done_at=now)
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    with (
        patch.object(repo, "get_today_running_run", new_callable=AsyncMock, return_value=mock_run),
        patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update,
    ):
        result = await repo.mark_running_as_failed("LLM error")

    assert result == mock_run.id
    call_kwargs = mock_update.call_args[1]
    assert call_kwargs["failed_stage"] == "filtering"


@pytest.mark.anyio
async def test_mark_running_as_failed_infers_clustering():
    """stage1_done_at set -> failed_stage should be 'clustering'."""
    now = datetime.now(timezone.utc)
    mock_run = _make_mock_run(collection_done_at=now, stage1_done_at=now)
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    with (
        patch.object(repo, "get_today_running_run", new_callable=AsyncMock, return_value=mock_run),
        patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update,
    ):
        result = await repo.mark_running_as_failed("Cluster error")

    call_kwargs = mock_update.call_args[1]
    assert call_kwargs["failed_stage"] == "clustering"


@pytest.mark.anyio
async def test_mark_running_as_failed_infers_researching_from_stage2():
    """stage2_done_at set -> failed_stage should be 'researching'."""
    now = datetime.now(timezone.utc)
    mock_run = _make_mock_run(
        collection_done_at=now, stage1_done_at=now, stage2_done_at=now,
    )
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    with (
        patch.object(repo, "get_today_running_run", new_callable=AsyncMock, return_value=mock_run),
        patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update,
    ):
        result = await repo.mark_running_as_failed("Research crash")

    call_kwargs = mock_update.call_args[1]
    assert call_kwargs["failed_stage"] == "researching"


@pytest.mark.anyio
async def test_mark_running_as_failed_infers_researching_from_evidence():
    """evidence_done_at set -> failed_stage should be 'researching'."""
    now = datetime.now(timezone.utc)
    mock_run = _make_mock_run(
        collection_done_at=now, stage1_done_at=now,
        stage2_done_at=now, evidence_done_at=now,
    )
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    with (
        patch.object(repo, "get_today_running_run", new_callable=AsyncMock, return_value=mock_run),
        patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update,
    ):
        result = await repo.mark_running_as_failed("Research timeout")

    call_kwargs = mock_update.call_args[1]
    assert call_kwargs["failed_stage"] == "researching"


@pytest.mark.anyio
async def test_mark_running_as_failed_infers_analyzing():
    """research_done_at set -> failed_stage should be 'analyzing'."""
    now = datetime.now(timezone.utc)
    mock_run = _make_mock_run(
        collection_done_at=now, stage1_done_at=now,
        stage2_done_at=now, evidence_done_at=now, research_done_at=now,
    )
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    with (
        patch.object(repo, "get_today_running_run", new_callable=AsyncMock, return_value=mock_run),
        patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update,
    ):
        result = await repo.mark_running_as_failed("Analysis OOM")

    call_kwargs = mock_update.call_args[1]
    assert call_kwargs["failed_stage"] == "analyzing"


@pytest.mark.anyio
async def test_mark_running_as_failed_with_permanent_error_class():
    """Should pass through the explicit error_class."""
    mock_run = _make_mock_run()
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    with (
        patch.object(repo, "get_today_running_run", new_callable=AsyncMock, return_value=mock_run),
        patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update,
    ):
        await repo.mark_running_as_failed("Bad config", error_class="permanent")

    call_kwargs = mock_update.call_args[1]
    assert call_kwargs["error_class"] == "permanent"


@pytest.mark.anyio
async def test_mark_running_as_failed_sets_completed_at():
    """Should set completed_at timestamp when marking as failed."""
    mock_run = _make_mock_run()
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    with (
        patch.object(repo, "get_today_running_run", new_callable=AsyncMock, return_value=mock_run),
        patch.object(repo, "update_run", new_callable=AsyncMock) as mock_update,
    ):
        await repo.mark_running_as_failed("Crash")

    call_kwargs = mock_update.call_args[1]
    assert call_kwargs["completed_at"] is not None
    assert isinstance(call_kwargs["completed_at"], datetime)


# ── get_run_error_class tests ──────────────────────────────────────


@pytest.mark.anyio
async def test_get_run_error_class_returns_class():
    """Should return the error_class value for a given run."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = "permanent"

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = PipelineRunRepo(session)

    run_id = uuid.uuid4()
    result = await repo.get_run_error_class(run_id)

    assert result == "permanent"
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_get_run_error_class_returns_none_for_missing_run():
    """Should return None when run_id doesn't exist."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = PipelineRunRepo(session)

    run_id = uuid.uuid4()
    result = await repo.get_run_error_class(run_id)

    assert result is None
    session.execute.assert_awaited_once()
