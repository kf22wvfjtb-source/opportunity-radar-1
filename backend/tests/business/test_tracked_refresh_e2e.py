"""
E2E test: TrackedRefresher against real PostgreSQL + pgvector.

Creates isolated test data, runs the full refresh flow, verifies actual DB state.
Only the EmbeddingProvider is mocked (to avoid external API calls).

Prerequisites:
  - PostgreSQL running with opportunity_radar database
  - Alembic migrations applied (pgvector extension + all tables)

Run:
  cd backend
  TEST_E2E=1 python -m pytest tests/business/test_tracked_refresh_e2e.py -v -s
"""
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock

import numpy as np
import pytest
import pytest_asyncio
from sqlalchemy import text

from app.models.database import async_session, engine
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo
from app.services.tracked_refresher import TrackedRefresher

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_E2E") != "1",
    reason="E2E test — set TEST_E2E=1 to run",
)

# ── Test vectors (1024-dim, but we use a sparse pattern for clarity) ─────

DIM = 1024


def _vec(seed_values: list[float]) -> np.ndarray:
    """Create a 1024-dim vector from a few seed values, rest zeros."""
    v = np.zeros(DIM, dtype=np.float32)
    for i, val in enumerate(seed_values):
        v[i] = val
    # Normalize
    norm = np.linalg.norm(v)
    if norm > 0:
        v = v / norm
    return v


# Opportunity vector: [1, 0, 0, ...]
OPP_VECTOR = _vec([1.0, 0.0, 0.0])
# Similar post: [0.9, 0.1, 0.0, ...] → cosine ~ 0.994
SIMILAR_POST_VECTOR = _vec([0.9, 0.1, 0.0])
# Dissimilar post: [0.0, 0.0, 1.0, ...] → cosine ~ 0.0
DISSIMILAR_POST_VECTOR = _vec([0.0, 0.0, 1.0])

# ── Test IDs ─────────────────────────────────────────────────────────────

TEST_USER_ID = uuid.uuid4()
TEST_RUN_ID = uuid.uuid4()       # Today's pipeline run
TEST_OLD_RUN_ID = uuid.uuid4()   # Yesterday's pipeline run (for seed snapshot)
TEST_OPP_ID = uuid.uuid4()
TEST_POST_SIMILAR = f"e2e_test_similar_{uuid.uuid4().hex[:8]}"
TEST_POST_DISSIMILAR = f"e2e_test_dissimilar_{uuid.uuid4().hex[:8]}"
TEST_POST_EXISTING = f"e2e_test_existing_{uuid.uuid4().hex[:8]}"


# ── Fixtures ─────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def seed_db():
    """Seed test data into real database, yield, then clean up."""
    async with async_session() as session:
        now = datetime.now(timezone.utc)
        yesterday = (now - timedelta(days=1)).date()

        # 1. Test user
        await session.execute(text("""
            INSERT INTO users (id, email, password_hash, display_name, language, is_active, created_at, updated_at)
            VALUES (:id, :email, 'not-a-real-hash', 'E2E Test User', 'en', true, now(), now())
        """), {"id": TEST_USER_ID, "email": f"e2e-test-{uuid.uuid4().hex[:8]}@test.local"})

        # 2a. Yesterday's pipeline run (for seed snapshot)
        await session.execute(text("""
            INSERT INTO pipeline_runs (id, status, started_at, completed_at, posts_collected, posts_filtered, clusters_formed)
            VALUES (:id, 'completed', :started, :completed, 80, 40, 8)
        """), {"id": TEST_OLD_RUN_ID, "started": now - timedelta(days=1), "completed": now - timedelta(days=1)})

        # 2b. Completed pipeline run (today in UTC)
        await session.execute(text("""
            INSERT INTO pipeline_runs (id, status, started_at, completed_at, posts_collected, posts_filtered, clusters_formed)
            VALUES (:id, 'completed', :started, :completed, 100, 50, 10)
        """), {"id": TEST_RUN_ID, "started": now, "completed": now})

        # 3. Raw posts: 1 existing (already in opp), 1 similar (should be discovered), 1 dissimilar (should not)
        for source_id, title, source, score, comments in [
            (TEST_POST_EXISTING, "Existing post about fitness tracking", "reddit", 30, 10),
            (TEST_POST_SIMILAR, "New fitness app with habit tracking features", "producthunt", 50, 15),
            (TEST_POST_DISSIMILAR, "Kubernetes cluster autoscaling tutorial", "hn", 100, 40),
        ]:
            await session.execute(text("""
                INSERT INTO raw_posts (id, source, source_id, community, language, title, content, score, num_comments,
                                       posted_at, collected_at, stage1_run_id, stage1_passed, stage1_score)
                VALUES (:id, :source, :sid, 'test', 'en', :title, :title, :score, :comments,
                        now(), now(), :run_id, true, 3)
            """), {
                "id": uuid.uuid4(), "source": source, "sid": source_id,
                "title": title, "score": score, "comments": comments, "run_id": TEST_RUN_ID,
            })

        # 4. Starred opportunity
        await session.execute(text("""
            INSERT INTO opportunities (
                id, user_id, run_id, title, one_liner, status, category,
                source_posts, data_signals, source_platforms,
                occurrence_count, trend_direction, cross_platform_count,
                overall_score, pain_score, market_score, feasibility_score,
                competition_score, timing_score, monetization_score,
                preference_match_score,
                first_seen_at, last_seen_at, created_at
            ) VALUES (
                :id, :uid, :rid, :title, :liner, 'starred', 'health',
                :posts, :signals, :platforms,
                2, 'stable', 1,
                85.0, 0.0, 0.0, 0.0,
                0.0, 0.0, 0.0,
                0.0,
                :first, :last, now()
            )
        """), {
            "id": TEST_OPP_ID, "uid": TEST_USER_ID, "rid": TEST_RUN_ID,
            "title": "Minimalist Fitness Coach Platform",
            "liner": "Habit + strength training for busy users",
            "posts": f'["{TEST_POST_EXISTING}"]',
            "signals": '{"post_count": 1, "total_upvotes": 30, "total_comments": 10, "platform_count": 1, "platforms": {"reddit": 1}}',
            "platforms": '{"reddit": 1}',
            "first": now - timedelta(days=5),
            "last": now - timedelta(days=1),
        })

        # 5. Opportunity embedding (pgvector)
        await session.execute(text("""
            INSERT INTO opportunity_embeddings (id, opportunity_id, embedding, model_name, source_text_hash, created_at)
            VALUES (:id, :oid, :emb, 'text-embedding-v4', :hash, now())
        """), {
            "id": uuid.uuid4(), "oid": TEST_OPP_ID,
            "emb": OPP_VECTOR.tolist().__str__(),  # pgvector accepts '[0.1, 0.2, ...]'
            "hash": uuid.uuid4().hex,
        })

        # 6. Yesterday's snapshot (to test that a new one is created, not carry-forward)
        await session.execute(text("""
            INSERT INTO opportunity_snapshots (id, opportunity_id, run_id, snapshot_date, overall_score, post_count, total_upvotes, total_comments, platform_count, created_at)
            VALUES (:id, :oid, :rid, :snap_date, 85.0, 1, 30, 10, 1, now())
        """), {
            "id": uuid.uuid4(), "oid": TEST_OPP_ID, "rid": TEST_OLD_RUN_ID,
            "snap_date": yesterday,
        })

        await session.commit()

    yield  # Run the test

    # ── Cleanup ──────────────────────────────────────────────────────
    async with async_session() as session:
        await session.execute(text("DELETE FROM opportunity_snapshots WHERE opportunity_id = :oid"), {"oid": TEST_OPP_ID})
        await session.execute(text("DELETE FROM opportunity_embeddings WHERE opportunity_id = :oid"), {"oid": TEST_OPP_ID})
        await session.execute(text("DELETE FROM opportunities WHERE id = :oid"), {"oid": TEST_OPP_ID})
        await session.execute(text("DELETE FROM raw_posts WHERE source_id IN (:s1, :s2, :s3)"),
                              {"s1": TEST_POST_SIMILAR, "s2": TEST_POST_DISSIMILAR, "s3": TEST_POST_EXISTING})
        await session.execute(text("DELETE FROM pipeline_runs WHERE id IN (:rid1, :rid2)"), {"rid1": TEST_RUN_ID, "rid2": TEST_OLD_RUN_ID})
        await session.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": TEST_USER_ID})
        await session.commit()

    await engine.dispose()


# ── Tests ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_full_refresh_discovers_new_post(seed_db):
    """
    Verifies the complete TrackedRefresher flow against real PostgreSQL:
    - Finds completed pipeline run
    - Discovers new similar post via embedding similarity
    - Updates opportunity source_posts, data_signals, trend fields
    - Creates today's snapshot
    """
    # Mock EmbeddingProvider to return controlled vectors
    mock_embedding_provider = AsyncMock()

    # embed() is called with [title + content] for each stage1 post
    # Return: similar vector for the fitness post, dissimilar for k8s, similar for existing
    async def mock_embed(texts: list[str]) -> np.ndarray:
        vectors = []
        for t in texts:
            if "fitness" in t.lower() or "habit" in t.lower():
                vectors.append(SIMILAR_POST_VECTOR)
            else:
                vectors.append(DISSIMILAR_POST_VECTOR)
        return np.array(vectors, dtype=np.float32)

    mock_embedding_provider.embed = mock_embed

    # Run with real DB — session_factory creates real sessions per phase
    refresher = TrackedRefresher(
        session_factory=async_session,
        embedding_provider=mock_embedding_provider,
        similarity_threshold=0.75,
    )

    result = await refresher.run()

    # ── Assertions ───────────────────────────────────────────────
    assert result["status"] == "completed"
    assert result["users"] >= 1  # May include real users from DB
    assert result["new_posts_found"] >= 1  # At least the similar fitness post
    assert result["snapshots_created"] >= 1

    # Verify DB state
    async with async_session() as session:
        # Check opportunity was updated
        opp_repo = OpportunityRepo(session)
        opp = await opp_repo.get_by_id(TEST_OPP_ID)

        # New post should be in source_posts
        assert TEST_POST_SIMILAR in opp.source_posts, \
            f"Similar post not found in source_posts: {opp.source_posts}"
        # Existing post should still be there
        assert TEST_POST_EXISTING in opp.source_posts
        # Dissimilar post should NOT be there
        assert TEST_POST_DISSIMILAR not in opp.source_posts

        # data_signals should reflect 2 posts now
        assert opp.data_signals["post_count"] == 2
        assert opp.data_signals["total_upvotes"] == 80  # 30 + 50
        assert opp.data_signals["total_comments"] == 25  # 10 + 15
        assert opp.data_signals["platform_count"] == 2   # reddit + producthunt

        # Trend fields updated
        assert opp.occurrence_count == 3  # was 2, +1 for new posts
        assert opp.trend_direction == "stable"  # 3 < 4, still stable
        assert opp.cross_platform_count == 2

        # Check snapshot was created for today
        snap_repo = OpportunitySnapshotRepo(session)
        latest_snap = await snap_repo.get_latest(TEST_OPP_ID)
        assert latest_snap is not None
        assert latest_snap.snapshot_date == date.today()
        assert latest_snap.post_count == 2
        assert latest_snap.total_upvotes == 80

        # Should have 2 snapshots total (yesterday + today)
        all_snaps = await snap_repo.list_by_opportunity(TEST_OPP_ID, days=7)
        assert len(all_snaps) == 2


@pytest.mark.asyncio
async def test_carry_forward_when_no_match(seed_db):
    """
    When no stage1 posts match the opportunity embedding,
    a carry-forward snapshot should still be created.
    """
    # Mock: all post embeddings are dissimilar
    mock_embedding_provider = AsyncMock()
    mock_embedding_provider.embed = AsyncMock(
        return_value=np.tile(DISSIMILAR_POST_VECTOR, (3, 1))  # All 3 posts dissimilar
    )

    refresher = TrackedRefresher(
        session_factory=async_session,
        embedding_provider=mock_embedding_provider,
        similarity_threshold=0.75,
    )

    result = await refresher.run()

    assert result["status"] == "completed"
    # new_posts_found may be > 0 if real users' opps match test posts
    assert result["snapshots_created"] >= 1  # At least carry-forward for our test opp

    # Verify carry-forward snapshot
    async with async_session() as session:
        snap_repo = OpportunitySnapshotRepo(session)
        latest = await snap_repo.get_latest(TEST_OPP_ID)
        assert latest.snapshot_date == date.today()
        # Values should match yesterday's snapshot (carried forward)
        assert latest.post_count == 1
        assert latest.total_upvotes == 30
        assert latest.overall_score == 85.0

        # Opportunity should NOT be modified
        opp_repo = OpportunityRepo(session)
        opp = await opp_repo.get_by_id(TEST_OPP_ID)
        assert opp.occurrence_count == 2  # Unchanged
        assert len(opp.source_posts) == 1  # Still just the existing post
