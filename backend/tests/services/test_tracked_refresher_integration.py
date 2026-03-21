"""Integration-style test for TrackedRefresher end-to-end flow."""
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from app.services.tracked_refresher import TrackedRefresher


def _mock_session_factory(session=None):
    mock_session = session or AsyncMock()

    @asynccontextmanager
    async def factory():
        yield mock_session

    return factory


def _mock_snapshot_repo():
    repo = AsyncMock()
    repo.session = MagicMock()

    @asynccontextmanager
    async def _begin_nested():
        yield

    repo.session.begin_nested = _begin_nested
    return repo


def _make_post(source_id, title="Test", source="reddit", score=10, num_comments=5):
    p = MagicMock()
    p.source_id = source_id
    p.title = title
    p.content = "content"
    p.source = source
    p.score = score
    p.num_comments = num_comments
    return p


@pytest.mark.asyncio
async def test_full_refresh_flow():
    """End-to-end: pipeline completed, one user with one starred opp, one new post found."""
    run_id = uuid.uuid4()
    user_id = uuid.uuid4()
    opp_id = uuid.uuid4()

    # Mock pipeline run
    mock_run = MagicMock()
    mock_run.id = run_id

    # --- Phase 1 repos (shared session) ---
    mock_pipeline_repo = AsyncMock()
    mock_pipeline_repo.get_latest_completed_today = AsyncMock(return_value=mock_run)

    mock_opp_repo_phase1 = AsyncMock()
    mock_opp_repo_phase1.get_users_with_starred = AsyncMock(return_value=[user_id])

    new_post = _make_post("new_post_1", title="Relevant post", source="hn", score=50, num_comments=15)

    mock_raw_post_repo_phase1 = AsyncMock()
    mock_raw_post_repo_phase1.get_stage1_passed = AsyncMock(return_value=[new_post])

    # --- Phase 2 repos (per-user session) ---
    opp = MagicMock()
    opp.id = opp_id
    opp.source_posts = ["old_post_1"]
    opp.occurrence_count = 1
    opp.overall_score = 80.0
    opp.last_seen_at = datetime(2026, 3, 9, tzinfo=timezone.utc)

    mock_opp_repo_phase2 = AsyncMock()
    mock_opp_repo_phase2.list_starred = AsyncMock(return_value=[opp])
    mock_opp_repo_phase2.update_tracked_refresh = AsyncMock()

    old_post = _make_post("old_post_1", title="Old post", source="reddit", score=30, num_comments=10)

    mock_raw_post_repo_phase2 = AsyncMock()
    mock_raw_post_repo_phase2.get_by_source_ids = AsyncMock(return_value=[old_post, new_post])

    opp_emb = MagicMock()
    opp_emb.embedding = [1.0, 0.0, 0.0]
    mock_embedding_repo = AsyncMock()
    mock_embedding_repo.get_by_opportunity_id = AsyncMock(return_value=opp_emb)

    mock_snapshot_repo = _mock_snapshot_repo()
    mock_snapshot_repo.get_latest = AsyncMock(return_value=None)
    mock_snapshot_repo.create = AsyncMock()

    # Embedding provider returns high similarity vector
    embedding_provider = AsyncMock()
    post_vector = np.array([0.95, 0.1, 0.0], dtype=np.float32)
    embedding_provider.embed = AsyncMock(return_value=np.array([post_vector]))

    # Track which call is phase 1 vs phase 2
    call_count = {"PipelineRunRepo": 0, "OpportunityRepo": 0, "RawPostRepo": 0}

    def make_pipeline_repo(session):
        call_count["PipelineRunRepo"] += 1
        return mock_pipeline_repo

    def make_opp_repo(session):
        call_count["OpportunityRepo"] += 1
        if call_count["OpportunityRepo"] == 1:
            return mock_opp_repo_phase1
        return mock_opp_repo_phase2

    def make_raw_post_repo(session):
        call_count["RawPostRepo"] += 1
        if call_count["RawPostRepo"] == 1:
            return mock_raw_post_repo_phase1
        return mock_raw_post_repo_phase2

    with patch("app.services.tracked_refresher.PipelineRunRepo", side_effect=make_pipeline_repo), \
         patch("app.services.tracked_refresher.OpportunityRepo", side_effect=make_opp_repo), \
         patch("app.services.tracked_refresher.RawPostRepo", side_effect=make_raw_post_repo), \
         patch("app.services.tracked_refresher.OpportunitySnapshotRepo", return_value=mock_snapshot_repo), \
         patch("app.services.tracked_refresher.OpportunityEmbeddingRepo", return_value=mock_embedding_repo):

        refresher = TrackedRefresher(
            session_factory=_mock_session_factory(),
            embedding_provider=embedding_provider,
            similarity_threshold=0.75,
        )
        result = await refresher.run()

    # Assertions
    assert result["status"] == "completed"
    assert result["users"] == 1
    assert result["new_posts_found"] == 1
    assert result["snapshots_created"] == 1

    # Verify opportunity was updated with new post
    mock_opp_repo_phase2.update_tracked_refresh.assert_called_once()
    call_kwargs = mock_opp_repo_phase2.update_tracked_refresh.call_args.kwargs
    assert "new_post_1" in call_kwargs["source_posts"]
    assert "old_post_1" in call_kwargs["source_posts"]
    assert call_kwargs["occurrence_count"] == 2
    assert call_kwargs["trend_direction"] == "stable"

    # Verify snapshot was created
    mock_snapshot_repo.create.assert_called_once()
    snap = mock_snapshot_repo.create.call_args[0][0]
    assert snap.snapshot_date == date.today()
    assert snap.post_count == 2
    assert snap.total_upvotes == 80  # 30 + 50


@pytest.mark.asyncio
async def test_refresh_with_no_new_posts_carries_forward():
    """When no new posts match, carry forward the last snapshot."""
    run_id = uuid.uuid4()
    user_id = uuid.uuid4()
    opp_id = uuid.uuid4()

    mock_run = MagicMock()
    mock_run.id = run_id

    # Phase 1 repos
    mock_pipeline_repo = AsyncMock()
    mock_pipeline_repo.get_latest_completed_today = AsyncMock(return_value=mock_run)

    mock_opp_repo_phase1 = AsyncMock()
    mock_opp_repo_phase1.get_users_with_starred = AsyncMock(return_value=[user_id])

    unrelated_post = _make_post("unrelated", title="Completely different topic")

    mock_raw_post_repo_phase1 = AsyncMock()
    mock_raw_post_repo_phase1.get_stage1_passed = AsyncMock(return_value=[unrelated_post])

    # Phase 2 repos
    opp = MagicMock()
    opp.id = opp_id
    opp.source_posts = ["old_post_1"]
    opp.occurrence_count = 2
    opp.overall_score = 70.0

    mock_opp_repo_phase2 = AsyncMock()
    mock_opp_repo_phase2.list_starred = AsyncMock(return_value=[opp])

    mock_raw_post_repo_phase2 = AsyncMock()

    # Embeddings are orthogonal — no match
    opp_emb = MagicMock()
    opp_emb.embedding = [1.0, 0.0, 0.0]
    mock_embedding_repo = AsyncMock()
    mock_embedding_repo.get_by_opportunity_id = AsyncMock(return_value=opp_emb)

    embedding_provider = AsyncMock()
    post_vector = np.array([0.0, 0.0, 1.0], dtype=np.float32)  # 0 similarity
    embedding_provider.embed = AsyncMock(return_value=np.array([post_vector]))

    # Last snapshot from yesterday
    last_snap = MagicMock()
    last_snap.snapshot_date = date(2026, 3, 9)
    last_snap.overall_score = 70.0
    last_snap.post_count = 3
    last_snap.total_upvotes = 50
    last_snap.total_comments = 10
    last_snap.platform_count = 1

    mock_snapshot_repo = _mock_snapshot_repo()
    mock_snapshot_repo.get_latest = AsyncMock(return_value=last_snap)
    mock_snapshot_repo.create = AsyncMock()

    call_count = {"OpportunityRepo": 0, "RawPostRepo": 0}

    def make_opp_repo(session):
        call_count["OpportunityRepo"] += 1
        if call_count["OpportunityRepo"] == 1:
            return mock_opp_repo_phase1
        return mock_opp_repo_phase2

    def make_raw_post_repo(session):
        call_count["RawPostRepo"] += 1
        if call_count["RawPostRepo"] == 1:
            return mock_raw_post_repo_phase1
        return mock_raw_post_repo_phase2

    with patch("app.services.tracked_refresher.PipelineRunRepo", return_value=mock_pipeline_repo), \
         patch("app.services.tracked_refresher.OpportunityRepo", side_effect=make_opp_repo), \
         patch("app.services.tracked_refresher.RawPostRepo", side_effect=make_raw_post_repo), \
         patch("app.services.tracked_refresher.OpportunitySnapshotRepo", return_value=mock_snapshot_repo), \
         patch("app.services.tracked_refresher.OpportunityEmbeddingRepo", return_value=mock_embedding_repo):

        refresher = TrackedRefresher(
            session_factory=_mock_session_factory(),
            embedding_provider=embedding_provider,
            similarity_threshold=0.75,
        )
        result = await refresher.run()

    assert result["status"] == "completed"
    assert result["new_posts_found"] == 0
    assert result["snapshots_created"] == 1  # Carry-forward

    # No update_tracked_refresh call (no new posts)
    mock_opp_repo_phase2.update_tracked_refresh.assert_not_called()

    # Snapshot carries forward yesterday's values
    snap = mock_snapshot_repo.create.call_args[0][0]
    assert snap.snapshot_date == date.today()
    assert snap.post_count == 3  # Carried from last_snap
    assert snap.total_upvotes == 50
