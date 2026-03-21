"""Tests for PipelineRun / PipelineUserRun tracking via PipelineRunRepo.

Uses mock-based testing consistent with the project pattern (AsyncMock sessions).
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models.pipeline_run import PipelineRun, PipelineUserRun
from app.repos.pipeline_run_repo import PipelineRunRepo


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mock_session():
    """Create a mock async session with standard return plumbing."""
    session = AsyncMock()
    return session


def _make_pipeline_run(**overrides) -> PipelineRun:
    defaults = {
        "id": uuid.uuid4(),
        "status": "collecting",
        "started_at": datetime.now(timezone.utc),
        "posts_collected": 0,
        "posts_filtered": 0,
        "clusters_formed": 0,
        "failed_stage": None,
        "error_message": None,
        "collection_done_at": None,
        "stage1_done_at": None,
        "stage2_done_at": None,
        "completed_at": None,
        "source_breakdown": None,
        "stage2_clusters": None,
        "shared_evidence": None,
        "shared_research": None,
        "evidence_done_at": None,
        "research_done_at": None,
    }
    defaults.update(overrides)
    run = MagicMock(spec=PipelineRun)
    for k, v in defaults.items():
        setattr(run, k, v)
    return run


def _make_pipeline_user_run(**overrides) -> PipelineUserRun:
    defaults = {
        "id": uuid.uuid4(),
        "run_id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "status": "pending",
        "failed_stage": None,
        "error_message": None,
        "started_at": datetime.now(timezone.utc),
        "stage2_5_done_at": None,
        "stage2_7_done_at": None,
        "stage3_done_at": None,
        "completed_at": None,
        "opportunities_created": 0,
        "stage2_5_historical": None,
        "stage2_7_prematch": None,
    }
    defaults.update(overrides)
    user_run = MagicMock(spec=PipelineUserRun)
    for k, v in defaults.items():
        setattr(user_run, k, v)
    return user_run


# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------

class TestPipelineRunModel:
    """Verify PipelineRun model table names, defaults, and fields."""

    def test_tablename(self):
        assert PipelineRun.__tablename__ == "pipeline_runs"

    def test_pipeline_user_run_tablename(self):
        assert PipelineUserRun.__tablename__ == "pipeline_user_runs"

    def test_status_default(self):
        col = PipelineRun.__table__.c.status
        assert col.default is not None
        assert col.default.arg == "collecting"

    def test_posts_collected_default(self):
        col = PipelineRun.__table__.c.posts_collected
        assert col.default is not None
        assert col.default.arg == 0

    def test_posts_filtered_default(self):
        col = PipelineRun.__table__.c.posts_filtered
        assert col.default is not None
        assert col.default.arg == 0

    def test_clusters_formed_default(self):
        col = PipelineRun.__table__.c.clusters_formed
        assert col.default is not None
        assert col.default.arg == 0

    def test_nullable_timestamp_fields(self):
        for col_name in [
            "collection_done_at",
            "stage1_done_at",
            "stage2_done_at",
            "completed_at",
        ]:
            col = PipelineRun.__table__.c[col_name]
            assert col.nullable is True, f"{col_name} should be nullable"

    def test_nullable_error_fields(self):
        col_fs = PipelineRun.__table__.c.failed_stage
        col_em = PipelineRun.__table__.c.error_message
        assert col_fs.nullable is True
        assert col_em.nullable is True

    def test_jsonb_columns_exist(self):
        assert "source_breakdown" in PipelineRun.__table__.c
        assert "stage2_clusters" in PipelineRun.__table__.c

    def test_shared_evidence_research_jsonb_columns_exist(self):
        assert "shared_evidence" in PipelineRun.__table__.c
        assert "shared_research" in PipelineRun.__table__.c

    def test_evidence_research_timestamp_fields_nullable(self):
        for col_name in ["evidence_done_at", "research_done_at"]:
            col = PipelineRun.__table__.c[col_name]
            assert col.nullable is True, f"{col_name} should be nullable"

    def test_id_has_default(self):
        col = PipelineRun.__table__.c.id
        assert col.default is not None

    def test_started_at_has_default(self):
        col = PipelineRun.__table__.c.started_at
        assert col.default is not None

    def test_status_indexed(self):
        col = PipelineRun.__table__.c.status
        assert col.index is True


class TestPipelineUserRunModel:
    """Verify PipelineUserRun model fields and constraints."""

    def test_status_default(self):
        col = PipelineUserRun.__table__.c.status
        assert col.default is not None
        assert col.default.arg == "pending"

    def test_opportunities_created_default(self):
        col = PipelineUserRun.__table__.c.opportunities_created
        assert col.default is not None
        assert col.default.arg == 0

    def test_run_id_indexed(self):
        col = PipelineUserRun.__table__.c.run_id
        assert col.index is True

    def test_user_id_indexed(self):
        col = PipelineUserRun.__table__.c.user_id
        assert col.index is True

    def test_run_id_has_foreign_key(self):
        col = PipelineUserRun.__table__.c.run_id
        fk_targets = [fk.target_fullname for fk in col.foreign_keys]
        assert "pipeline_runs.id" in fk_targets

    def test_user_id_has_foreign_key(self):
        col = PipelineUserRun.__table__.c.user_id
        fk_targets = [fk.target_fullname for fk in col.foreign_keys]
        assert "users.id" in fk_targets

    def test_unique_constraint_on_run_user(self):
        constraints = PipelineUserRun.__table__.constraints
        uq = [
            c
            for c in constraints
            if hasattr(c, "columns") and getattr(c, "name", None) == "uq_pipeline_user_run"
        ]
        assert len(uq) == 1
        col_names = {c.name for c in uq[0].columns}
        assert col_names == {"run_id", "user_id"}

    def test_nullable_timestamp_fields(self):
        for col_name in [
            "stage2_5_done_at",
            "stage2_7_done_at",
            "stage3_done_at",
            "completed_at",
        ]:
            col = PipelineUserRun.__table__.c[col_name]
            assert col.nullable is True, f"{col_name} should be nullable"

    def test_jsonb_columns_exist(self):
        assert "stage2_5_historical" in PipelineUserRun.__table__.c
        assert "stage2_7_prematch" in PipelineUserRun.__table__.c


# ---------------------------------------------------------------------------
# Repo instantiation and method existence
# ---------------------------------------------------------------------------

class TestPipelineRunRepoBasics:
    """Verify repo instantiates and exposes expected methods."""

    def test_instantiates(self):
        session = AsyncMock()
        repo = PipelineRunRepo(session)
        assert repo is not None
        assert repo.session is session

    def test_has_shared_stage_methods(self):
        repo = PipelineRunRepo(AsyncMock())
        assert hasattr(repo, "create_run")
        assert hasattr(repo, "get_run")
        assert hasattr(repo, "update_run")
        assert hasattr(repo, "mark_failed")
        assert hasattr(repo, "mark_stage_done")
        assert hasattr(repo, "get_latest_run")
        assert hasattr(repo, "get_latest_failed_run")

    def test_has_user_run_methods(self):
        repo = PipelineRunRepo(AsyncMock())
        assert hasattr(repo, "create_user_run")
        assert hasattr(repo, "get_user_run")
        assert hasattr(repo, "get_user_run_by_run_and_user")
        assert hasattr(repo, "update_user_run")
        assert hasattr(repo, "mark_user_failed")
        assert hasattr(repo, "mark_user_stage_done")


# ---------------------------------------------------------------------------
# PipelineRun CRUD tests (mock-based)
# ---------------------------------------------------------------------------

class TestCreateRun:
    @pytest.mark.anyio
    async def test_create_run_adds_and_commits(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)

        await repo.create_run()

        session.add.assert_called_once()
        added = session.add.call_args[0][0]
        assert isinstance(added, PipelineRun)
        session.commit.assert_awaited_once()
        session.refresh.assert_awaited_once_with(added)


class TestGetRun:
    @pytest.mark.anyio
    async def test_get_run_executes_query(self):
        run = _make_pipeline_run()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = run

        session = _mock_session()
        session.execute = AsyncMock(return_value=mock_result)
        repo = PipelineRunRepo(session)

        result = await repo.get_run(run.id)

        assert result is run
        session.execute.assert_awaited_once()

    @pytest.mark.anyio
    async def test_get_run_returns_none_for_missing(self):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None

        session = _mock_session()
        session.execute = AsyncMock(return_value=mock_result)
        repo = PipelineRunRepo(session)

        result = await repo.get_run(uuid.uuid4())

        assert result is None


class TestUpdateRun:
    @pytest.mark.anyio
    async def test_update_run_executes_and_commits(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        run_id = uuid.uuid4()

        await repo.update_run(run_id, status="filtering", posts_collected=500)

        session.execute.assert_awaited_once()
        session.commit.assert_awaited_once()


class TestMarkFailed:
    @pytest.mark.anyio
    async def test_mark_failed_sets_status_and_error(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        run_id = uuid.uuid4()

        await repo.mark_failed(run_id, stage="clustering", error="LLM timeout")

        session.execute.assert_awaited_once()
        session.commit.assert_awaited_once()

        # Inspect the UPDATE statement values
        stmt = session.execute.call_args[0][0]
        # The compiled statement should contain our values
        compiled = stmt.compile()
        params = compiled.params
        assert params["status"] == "failed"
        assert params["failed_stage"] == "clustering"
        assert params["error_message"] == "LLM timeout"

    @pytest.mark.anyio
    async def test_mark_failed_truncates_long_error(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        run_id = uuid.uuid4()

        long_error = "x" * 3000
        await repo.mark_failed(run_id, stage="filtering", error=long_error)

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert len(params["error_message"]) == 2000

    @pytest.mark.anyio
    async def test_mark_failed_handles_none_error(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        run_id = uuid.uuid4()

        await repo.mark_failed(run_id, stage="filtering", error=None)

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert params["error_message"] is None


class TestMarkStageDone:
    @pytest.mark.anyio
    async def test_mark_stage_done_sets_timestamp_and_kwargs(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        run_id = uuid.uuid4()

        await repo.mark_stage_done(
            run_id, "collection", status="filtering", posts_collected=100
        )

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert params["status"] == "filtering"
        assert params["posts_collected"] == 100
        assert "collection_done_at" in params
        assert isinstance(params["collection_done_at"], datetime)

    @pytest.mark.anyio
    async def test_mark_stage1_done(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        run_id = uuid.uuid4()

        await repo.mark_stage_done(
            run_id, "stage1", status="clustering", posts_filtered=50
        )

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert "stage1_done_at" in params
        assert params["status"] == "clustering"
        assert params["posts_filtered"] == 50

    @pytest.mark.anyio
    async def test_mark_stage2_done_with_clusters(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        run_id = uuid.uuid4()

        clusters = [
            {"title": "Cluster 1", "summary": "test", "posts": [], "post_indices": [0, 1]},
            {"title": "Cluster 2", "summary": "test2", "posts": [], "post_indices": [2]},
        ]
        await repo.mark_stage_done(
            run_id, "stage2", stage2_clusters=clusters, clusters_formed=2
        )

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert "stage2_done_at" in params
        assert params["stage2_clusters"] == clusters
        assert params["clusters_formed"] == 2

    @pytest.mark.anyio
    async def test_mark_evidence_done(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        run_id = uuid.uuid4()

        evidence_data = [{"pain_points": [{"description": "test"}]}]
        await repo.mark_stage_done(
            run_id, "evidence", shared_evidence=evidence_data
        )

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert "evidence_done_at" in params
        assert params["shared_evidence"] == evidence_data

    @pytest.mark.anyio
    async def test_mark_research_done(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        run_id = uuid.uuid4()

        research_data = [{"competitors": [{"name": "Rival"}]}]
        await repo.mark_stage_done(
            run_id, "research", shared_research=research_data
        )

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert "research_done_at" in params
        assert params["shared_research"] == research_data


class TestGetLatestRun:
    @pytest.mark.anyio
    async def test_get_latest_run_returns_most_recent(self):
        latest_run = _make_pipeline_run(status="collecting")
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = latest_run

        session = _mock_session()
        session.execute = AsyncMock(return_value=mock_result)
        repo = PipelineRunRepo(session)

        result = await repo.get_latest_run()

        assert result is latest_run
        session.execute.assert_awaited_once()

    @pytest.mark.anyio
    async def test_get_latest_run_returns_none_when_empty(self):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None

        session = _mock_session()
        session.execute = AsyncMock(return_value=mock_result)
        repo = PipelineRunRepo(session)

        result = await repo.get_latest_run()

        assert result is None


class TestGetLatestFailedRun:
    @pytest.mark.anyio
    async def test_get_latest_failed_run_returns_failed(self):
        failed_run = _make_pipeline_run(
            status="failed", failed_stage="filtering", error_message="test error"
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_run

        session = _mock_session()
        session.execute = AsyncMock(return_value=mock_result)
        repo = PipelineRunRepo(session)

        result = await repo.get_latest_failed_run()

        assert result is failed_run
        assert result.status == "failed"
        assert result.failed_stage == "filtering"

    @pytest.mark.anyio
    async def test_get_latest_failed_run_returns_none_when_no_failures(self):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None

        session = _mock_session()
        session.execute = AsyncMock(return_value=mock_result)
        repo = PipelineRunRepo(session)

        result = await repo.get_latest_failed_run()

        assert result is None


# ---------------------------------------------------------------------------
# PipelineUserRun tests (mock-based)
# ---------------------------------------------------------------------------

class TestCreateUserRun:
    @pytest.mark.anyio
    async def test_create_user_run_adds_and_commits(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        run_id = uuid.uuid4()
        user_id = uuid.uuid4()

        await repo.create_user_run(run_id, user_id)

        session.add.assert_called_once()
        added = session.add.call_args[0][0]
        assert isinstance(added, PipelineUserRun)
        assert added.run_id == run_id
        assert added.user_id == user_id
        session.commit.assert_awaited_once()
        session.refresh.assert_awaited_once_with(added)


class TestGetUserRun:
    @pytest.mark.anyio
    async def test_get_user_run_by_id(self):
        user_run = _make_pipeline_user_run()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = user_run

        session = _mock_session()
        session.execute = AsyncMock(return_value=mock_result)
        repo = PipelineRunRepo(session)

        result = await repo.get_user_run(user_run.id)

        assert result is user_run
        session.execute.assert_awaited_once()

    @pytest.mark.anyio
    async def test_get_user_run_returns_none_for_missing(self):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None

        session = _mock_session()
        session.execute = AsyncMock(return_value=mock_result)
        repo = PipelineRunRepo(session)

        result = await repo.get_user_run(uuid.uuid4())

        assert result is None


class TestGetUserRunByRunAndUser:
    @pytest.mark.anyio
    async def test_finds_existing_user_run(self):
        user_run = _make_pipeline_user_run()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = user_run

        session = _mock_session()
        session.execute = AsyncMock(return_value=mock_result)
        repo = PipelineRunRepo(session)

        result = await repo.get_user_run_by_run_and_user(
            user_run.run_id, user_run.user_id
        )

        assert result is user_run
        session.execute.assert_awaited_once()

    @pytest.mark.anyio
    async def test_returns_none_for_nonexistent_combo(self):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None

        session = _mock_session()
        session.execute = AsyncMock(return_value=mock_result)
        repo = PipelineRunRepo(session)

        result = await repo.get_user_run_by_run_and_user(
            uuid.uuid4(), uuid.uuid4()
        )

        assert result is None


class TestUpdateUserRun:
    @pytest.mark.anyio
    async def test_update_user_run_executes_and_commits(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        user_run_id = uuid.uuid4()

        await repo.update_user_run(user_run_id, status="analyzing", opportunities_created=5)

        session.execute.assert_awaited_once()
        session.commit.assert_awaited_once()


class TestMarkUserFailed:
    @pytest.mark.anyio
    async def test_mark_user_failed_sets_status_and_error(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        user_run_id = uuid.uuid4()

        await repo.mark_user_failed(user_run_id, stage="stage3", error="Analysis error")

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert params["status"] == "failed"
        assert params["failed_stage"] == "stage3"
        assert params["error_message"] == "Analysis error"

    @pytest.mark.anyio
    async def test_mark_user_failed_truncates_long_error(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        user_run_id = uuid.uuid4()

        long_error = "y" * 3000
        await repo.mark_user_failed(user_run_id, stage="reporting", error=long_error)

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert len(params["error_message"]) == 2000


class TestMarkUserStageDone:
    @pytest.mark.anyio
    async def test_mark_user_stage_done_sets_timestamp(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        user_run_id = uuid.uuid4()

        await repo.mark_user_stage_done(
            user_run_id, "stage3", status="reporting", opportunities_created=3
        )

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert "stage3_done_at" in params
        assert isinstance(params["stage3_done_at"], datetime)
        assert params["status"] == "reporting"
        assert params["opportunities_created"] == 3

    @pytest.mark.anyio
    async def test_mark_user_stage2_5_done(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        user_run_id = uuid.uuid4()

        historical_data = {"matched_clusters": 2, "boosted": [0]}
        await repo.mark_user_stage_done(
            user_run_id, "stage2_5", stage2_5_historical=historical_data
        )

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert "stage2_5_done_at" in params
        assert params["stage2_5_historical"] == historical_data

    @pytest.mark.anyio
    async def test_mark_user_stage2_7_done(self):
        session = _mock_session()
        repo = PipelineRunRepo(session)
        user_run_id = uuid.uuid4()

        prematch_data = {"match_scores": {"c0": 0.8, "c1": 0.3}}
        await repo.mark_user_stage_done(
            user_run_id, "stage2_7", stage2_7_prematch=prematch_data
        )

        stmt = session.execute.call_args[0][0]
        compiled = stmt.compile()
        params = compiled.params
        assert "stage2_7_done_at" in params
        assert params["stage2_7_prematch"] == prematch_data


# ---------------------------------------------------------------------------
# Tables registered in Base metadata
# ---------------------------------------------------------------------------

class TestTablesRegistered:
    def test_pipeline_runs_in_metadata(self):
        from app.models.database import Base

        table_names = set(Base.metadata.tables.keys())
        assert "pipeline_runs" in table_names

    def test_pipeline_user_runs_in_metadata(self):
        from app.models.database import Base

        table_names = set(Base.metadata.tables.keys())
        assert "pipeline_user_runs" in table_names
