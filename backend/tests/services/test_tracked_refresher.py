"""Tests for TrackedRefresher service."""
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from app.services.tracked_refresher import TrackedRefresher


def _mock_session_factory(session=None):
    """Create a session factory that yields a mock session."""
    mock_session = session or AsyncMock()

    @asynccontextmanager
    async def factory():
        yield mock_session

    return factory


def _mock_snapshot_repo():
    """Create a snapshot_repo mock with session.begin_nested() as async context manager."""
    repo = AsyncMock()
    repo.session = MagicMock()

    @asynccontextmanager
    async def _begin_nested():
        yield

    repo.session.begin_nested = _begin_nested
    return repo


def _make_post(source_id: str, title: str = "Test post", source: str = "reddit",
               score: int = 10, num_comments: int = 5):
    post = MagicMock()
    post.source_id = source_id
    post.title = title
    post.content = "Some content"
    post.source = source
    post.score = score
    post.num_comments = num_comments
    return post


def _make_opportunity(opp_id=None, source_posts=None, occurrence_count=1,
                      overall_score=75.0, last_seen_at=None):
    opp = MagicMock()
    opp.id = opp_id or uuid.uuid4()
    opp.source_posts = source_posts or []
    opp.occurrence_count = occurrence_count
    opp.overall_score = overall_score
    opp.last_seen_at = last_seen_at or datetime.now(timezone.utc)
    return opp


def _make_refresher(**overrides):
    defaults = dict(
        session_factory=_mock_session_factory(),
        embedding_provider=AsyncMock(),
    )
    defaults.update(overrides)
    return TrackedRefresher(**defaults)


# ── run() tests ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_run_skips_when_no_completed_pipeline():
    mock_pipeline_repo = AsyncMock()
    mock_pipeline_repo.get_latest_completed_today = AsyncMock(return_value=None)

    with patch("app.services.tracked_refresher.PipelineRunRepo", return_value=mock_pipeline_repo):
        refresher = _make_refresher()
        result = await refresher.run()

    assert result["status"] == "skipped"
    assert "no_pipeline_run" in result["reason"]


@pytest.mark.asyncio
async def test_run_skips_when_no_starred_opportunities():
    mock_run = MagicMock()
    mock_run.id = uuid.uuid4()

    mock_pipeline_repo = AsyncMock()
    mock_pipeline_repo.get_latest_completed_today = AsyncMock(return_value=mock_run)

    mock_opp_repo = AsyncMock()
    mock_opp_repo.get_users_with_starred = AsyncMock(return_value=[])

    with patch("app.services.tracked_refresher.PipelineRunRepo", return_value=mock_pipeline_repo), \
         patch("app.services.tracked_refresher.OpportunityRepo", return_value=mock_opp_repo):
        refresher = _make_refresher()
        result = await refresher.run()

    assert result["status"] == "skipped"
    assert "no_starred" in result["reason"]


# ── Pure function tests ──────────────────────────────────────────


def test_find_new_posts_by_similarity():
    opp = _make_opportunity(source_posts=["existing_1"])
    opp_emb = np.array([1.0, 0.0, 0.0], dtype=np.float32)

    similar_post = _make_post("new_similar", source="hn")
    dissimilar_post = _make_post("new_dissimilar", source="reddit")

    post_embeddings = {
        "new_similar": np.array([0.9, 0.1, 0.0], dtype=np.float32),
        "new_dissimilar": np.array([0.0, 0.0, 1.0], dtype=np.float32),
    }

    refresher = _make_refresher(similarity_threshold=0.75)

    new_posts = refresher._find_new_posts(
        opp=opp, opp_embedding=opp_emb,
        stage1_posts=[similar_post, dissimilar_post],
        post_embeddings=post_embeddings,
    )

    assert len(new_posts) == 1
    assert new_posts[0].source_id == "new_similar"


def test_find_new_posts_excludes_existing():
    opp = _make_opportunity(source_posts=["already_there"])
    opp_emb = np.array([1.0, 0.0, 0.0], dtype=np.float32)

    post = _make_post("already_there")
    post_embeddings = {"already_there": np.array([0.95, 0.05, 0.0], dtype=np.float32)}

    refresher = _make_refresher()
    new_posts = refresher._find_new_posts(
        opp=opp, opp_embedding=opp_emb,
        stage1_posts=[post], post_embeddings=post_embeddings,
    )
    assert len(new_posts) == 0


def test_compute_data_signals():
    posts = [
        _make_post("p1", source="reddit", score=50, num_comments=10),
        _make_post("p2", source="hn", score=100, num_comments=20),
        _make_post("p3", source="reddit", score=30, num_comments=5),
    ]

    signals = TrackedRefresher._compute_data_signals(posts)

    assert signals["post_count"] == 3
    assert signals["total_upvotes"] == 180
    assert signals["total_comments"] == 35
    assert signals["platform_count"] == 2
    assert signals["platforms"] == {"reddit": 2, "hn": 1}


def test_compute_trend_direction():
    assert TrackedRefresher._compute_trend_direction(1) == "new"
    assert TrackedRefresher._compute_trend_direction(2) == "stable"
    assert TrackedRefresher._compute_trend_direction(3) == "stable"
    assert TrackedRefresher._compute_trend_direction(4) == "rising"
    assert TrackedRefresher._compute_trend_direction(10) == "rising"


# ── _ensure_snapshot tests ───────────────────────────────────────


@pytest.mark.asyncio
async def test_ensure_snapshot_carry_forward():
    last_snap = MagicMock()
    last_snap.snapshot_date = date(2026, 3, 9)
    last_snap.overall_score = 75.0
    last_snap.post_count = 5
    last_snap.total_upvotes = 100
    last_snap.total_comments = 20
    last_snap.platform_count = 2

    snapshot_repo = _mock_snapshot_repo()
    snapshot_repo.get_latest = AsyncMock(return_value=last_snap)
    snapshot_repo.create = AsyncMock()

    refresher = _make_refresher()

    created = await refresher._ensure_snapshot(
        uuid.uuid4(), uuid.uuid4(), None, 75.0, snapshot_repo,
    )

    assert created is True
    snapshot_repo.create.assert_called_once()
    snap = snapshot_repo.create.call_args[0][0]
    assert snap.snapshot_date == date.today()
    assert snap.post_count == 5


@pytest.mark.asyncio
async def test_ensure_snapshot_skips_if_today_exists():
    last_snap = MagicMock()
    last_snap.snapshot_date = date.today()

    snapshot_repo = _mock_snapshot_repo()
    snapshot_repo.get_latest = AsyncMock(return_value=last_snap)

    refresher = _make_refresher()

    created = await refresher._ensure_snapshot(
        uuid.uuid4(), uuid.uuid4(), None, 75.0, snapshot_repo,
    )

    assert created is False
    snapshot_repo.create.assert_not_called()


@pytest.mark.asyncio
async def test_ensure_snapshot_with_new_data():
    snapshot_repo = _mock_snapshot_repo()
    snapshot_repo.get_latest = AsyncMock(return_value=None)
    snapshot_repo.create = AsyncMock()

    refresher = _make_refresher()

    data_signals = {"post_count": 10, "total_upvotes": 200, "total_comments": 50, "platform_count": 3}
    created = await refresher._ensure_snapshot(
        uuid.uuid4(), uuid.uuid4(), data_signals, 80.0, snapshot_repo,
    )

    assert created is True
    snap = snapshot_repo.create.call_args[0][0]
    assert snap.post_count == 10
    assert snap.overall_score == 80.0


@pytest.mark.asyncio
async def test_ensure_snapshot_returns_false_when_no_data_and_no_history():
    snapshot_repo = _mock_snapshot_repo()
    snapshot_repo.get_latest = AsyncMock(return_value=None)

    refresher = _make_refresher()

    created = await refresher._ensure_snapshot(
        uuid.uuid4(), uuid.uuid4(), None, 75.0, snapshot_repo,
    )

    assert created is False
    snapshot_repo.create.assert_not_called()


# ── _refresh_user error handling ─────────────────────────────────


@pytest.mark.asyncio
async def test_refresh_user_continues_after_single_opp_failure():
    """If _find_new_posts raises for one opportunity, others still complete."""
    opp_ok = _make_opportunity(source_posts=["ok_1"])
    opp_bad = _make_opportunity(source_posts=["bad_1"])

    opp_emb = MagicMock()
    opp_emb.embedding = [1.0, 0.0, 0.0]

    # Mock repos
    mock_opp_repo = AsyncMock()
    mock_opp_repo.list_starred = AsyncMock(return_value=[opp_bad, opp_ok])

    mock_embedding_repo = AsyncMock()
    mock_embedding_repo.get_by_opportunity_id = AsyncMock(return_value=opp_emb)

    mock_snapshot_repo = _mock_snapshot_repo()
    mock_snapshot_repo.get_latest = AsyncMock(return_value=None)

    mock_raw_post_repo = AsyncMock()
    mock_raw_post_repo.get_by_source_ids = AsyncMock(return_value=[])

    mock_session = AsyncMock()

    with patch("app.services.tracked_refresher.OpportunityRepo", return_value=mock_opp_repo), \
         patch("app.services.tracked_refresher.OpportunitySnapshotRepo", return_value=mock_snapshot_repo), \
         patch("app.services.tracked_refresher.RawPostRepo", return_value=mock_raw_post_repo), \
         patch("app.services.tracked_refresher.OpportunityEmbeddingRepo", return_value=mock_embedding_repo):

        refresher = _make_refresher(session_factory=_mock_session_factory(mock_session))

        # Patch _find_new_posts to raise on the bad opp, return [] on the ok opp
        call_count = 0

        def _patched_find(opp, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if opp is opp_bad:
                raise RuntimeError("Simulated failure for this opportunity")
            return []

        refresher._find_new_posts = _patched_find

        stage1_posts = [_make_post("stage1_post")]
        post_embeddings = {"stage1_post": np.array([0.5, 0.5, 0.0], dtype=np.float32)}

        user_stats = await refresher._refresh_user(uuid.uuid4(), uuid.uuid4(), stage1_posts, post_embeddings)

    # opp_bad failed but opp_ok should still have been processed
    assert user_stats["opps"] == 1  # only the successful one counted
    assert call_count == 2  # both were attempted
