# Tracked Opportunity Refresh — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Independent async job that refreshes trend data for starred opportunities after nightly pipeline — new post discovery via embedding similarity, data_signals recalculation, and daily snapshot continuity.

**Architecture:** Two-phase job: Phase 1 computes post embeddings shared across all users (once), Phase 2 does per-user concurrent refresh (Semaphore=10). No LLM calls — pure embedding similarity. Runs as a separate APScheduler CronTrigger job ~1.5h after nightly pipeline.

**Tech Stack:** APScheduler, SQLAlchemy async, numpy (cosine similarity), EmbeddingProvider (DashScope text-embedding-v4)

**Design doc:** `docs/plans/2026-03-10-tracked-opportunity-refresh-design.md`

---

### Task 1: Config Fields

**Files:**
- Modify: `backend/src/app/config.py` (around line 106, after `nightly_email_hour`)

**Step 1: Add config fields**

Add after the existing `nightly_email_hour` field (line 106):

```python
# Tracked opportunity refresh
tracked_refresh_hour: int = 4
tracked_refresh_minute: int = 30
tracked_refresh_concurrency: int = 10
tracked_refresh_similarity_threshold: float = 0.75
```

**Step 2: Commit**

```bash
git add backend/src/app/config.py
git commit -m "feat(config): add tracked opportunity refresh settings"
```

---

### Task 2: OpportunityRepo — New Query/Update Methods

**Files:**
- Modify: `backend/src/app/repos/opportunity_repo.py`
- Test: `backend/tests/repos/test_opportunity_repo_refresh.py`

**Step 1: Write failing tests**

Create `backend/tests/repos/test_opportunity_repo_refresh.py`:

```python
"""Tests for OpportunityRepo methods used by tracked refresh."""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select

from app.models.opportunity import Opportunity
from app.repos.opportunity_repo import OpportunityRepo


@pytest.mark.asyncio
async def test_get_users_with_starred_returns_distinct_user_ids():
    session = AsyncMock()
    repo = OpportunityRepo(session)

    uid1, uid2 = uuid.uuid4(), uuid.uuid4()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [uid1, uid2]
    session.execute.return_value = mock_result

    result = await repo.get_users_with_starred()
    assert result == [uid1, uid2]
    session.execute.assert_called_once()


@pytest.mark.asyncio
async def test_get_users_with_starred_empty():
    session = AsyncMock()
    repo = OpportunityRepo(session)

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    session.execute.return_value = mock_result

    result = await repo.get_users_with_starred()
    assert result == []


@pytest.mark.asyncio
async def test_update_tracked_refresh_fields():
    session = AsyncMock()
    repo = OpportunityRepo(session)

    opp_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    await repo.update_tracked_refresh(
        opp_id=opp_id,
        source_posts=["post_1", "post_2", "post_3"],
        data_signals={"post_count": 3, "total_upvotes": 100},
        source_platforms={"reddit": 2, "hn": 1},
        occurrence_count=3,
        trend_direction="stable",
        cross_platform_count=2,
        last_seen_at=now,
    )

    session.execute.assert_called_once()
    session.flush.assert_called_once()
```

**Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/repos/test_opportunity_repo_refresh.py -v
```

Expected: FAIL — `get_users_with_starred` and `update_tracked_refresh` not defined.

**Step 3: Implement the methods**

Add to `backend/src/app/repos/opportunity_repo.py` at the end of the class (before the final method or at the bottom):

```python
    # ── Tracked refresh methods ──────────────────────────────────────

    async def get_users_with_starred(self) -> list[uuid.UUID]:
        """Get distinct user IDs that have at least one starred/interested opportunity."""
        stmt = (
            select(Opportunity.user_id)
            .where(
                Opportunity.status.in_(("starred", "interested")),
                Opportunity.user_id.is_not(None),
            )
            .distinct()
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_tracked_refresh(
        self,
        opp_id: uuid.UUID,
        source_posts: list[str],
        data_signals: dict,
        source_platforms: dict,
        occurrence_count: int,
        trend_direction: str,
        cross_platform_count: int,
        last_seen_at: datetime,
    ) -> None:
        """Bulk-update trend-related fields on a tracked opportunity."""
        stmt = (
            update(Opportunity)
            .where(Opportunity.id == opp_id)
            .values(
                source_posts=source_posts,
                data_signals=data_signals,
                source_platforms=source_platforms,
                occurrence_count=occurrence_count,
                trend_direction=trend_direction,
                cross_platform_count=cross_platform_count,
                last_seen_at=last_seen_at,
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()
```

Ensure `update` is in the imports at top of file (line 3 — already imported: `from sqlalchemy import select, func, update, delete`).

**Step 4: Run tests to verify they pass**

```bash
cd backend && python -m pytest tests/repos/test_opportunity_repo_refresh.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/repos/opportunity_repo.py backend/tests/repos/test_opportunity_repo_refresh.py
git commit -m "feat(repo): add tracked refresh query/update methods to OpportunityRepo"
```

---

### Task 3: OpportunitySnapshotRepo — `get_latest` and `create` Methods

**Files:**
- Modify: `backend/src/app/repos/opportunity_snapshot_repo.py`
- Test: `backend/tests/repos/test_snapshot_repo_refresh.py`

**Step 1: Write failing tests**

Create `backend/tests/repos/test_snapshot_repo_refresh.py`:

```python
"""Tests for OpportunitySnapshotRepo methods used by tracked refresh."""
import uuid
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.opportunity_snapshot import OpportunitySnapshot
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo


@pytest.mark.asyncio
async def test_get_latest_returns_most_recent():
    session = AsyncMock()
    repo = OpportunitySnapshotRepo(session)

    opp_id = uuid.uuid4()
    snap = OpportunitySnapshot(
        opportunity_id=opp_id,
        run_id=uuid.uuid4(),
        snapshot_date=date(2026, 3, 9),
        post_count=5,
    )
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = snap
    session.execute.return_value = mock_result

    result = await repo.get_latest(opp_id)
    assert result is snap
    session.execute.assert_called_once()


@pytest.mark.asyncio
async def test_get_latest_returns_none_when_empty():
    session = AsyncMock()
    repo = OpportunitySnapshotRepo(session)

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    session.execute.return_value = mock_result

    result = await repo.get_latest(uuid.uuid4())
    assert result is None


@pytest.mark.asyncio
async def test_create_single_snapshot():
    session = AsyncMock()
    repo = OpportunitySnapshotRepo(session)

    snap = OpportunitySnapshot(
        opportunity_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        snapshot_date=date.today(),
        post_count=10,
    )

    await repo.create(snap)
    session.add.assert_called_once_with(snap)
    session.flush.assert_called_once()
```

**Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/repos/test_snapshot_repo_refresh.py -v
```

Expected: FAIL — `get_latest` and `create` not defined.

**Step 3: Implement the methods**

Add to `backend/src/app/repos/opportunity_snapshot_repo.py` at the end of the class:

```python
    async def get_latest(self, opportunity_id: uuid.UUID) -> OpportunitySnapshot | None:
        """Get the most recent snapshot for an opportunity."""
        stmt = (
            select(OpportunitySnapshot)
            .where(OpportunitySnapshot.opportunity_id == opportunity_id)
            .order_by(OpportunitySnapshot.snapshot_date.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, snapshot: OpportunitySnapshot) -> None:
        """Create a single snapshot."""
        self.session.add(snapshot)
        await self.session.flush()
```

**Step 4: Run tests to verify they pass**

```bash
cd backend && python -m pytest tests/repos/test_snapshot_repo_refresh.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/repos/opportunity_snapshot_repo.py backend/tests/repos/test_snapshot_repo_refresh.py
git commit -m "feat(repo): add get_latest and create methods to OpportunitySnapshotRepo"
```

---

### Task 4: PipelineRunRepo — `get_latest_completed_today`

**Files:**
- Modify: `backend/src/app/repos/pipeline_run_repo.py`
- Test: `backend/tests/repos/test_pipeline_run_repo_refresh.py`

**Step 1: Write failing test**

Create `backend/tests/repos/test_pipeline_run_repo_refresh.py`:

```python
"""Tests for PipelineRunRepo method used by tracked refresh."""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repos.pipeline_run_repo import PipelineRunRepo


@pytest.mark.asyncio
async def test_get_latest_completed_today_returns_run():
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    mock_run = MagicMock()
    mock_run.id = uuid.uuid4()
    mock_run.status = "completed"

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_run
    session.execute.return_value = mock_result

    result = await repo.get_latest_completed_today()
    assert result is mock_run


@pytest.mark.asyncio
async def test_get_latest_completed_today_returns_none():
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    session.execute.return_value = mock_result

    result = await repo.get_latest_completed_today()
    assert result is None
```

**Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/repos/test_pipeline_run_repo_refresh.py -v
```

Expected: FAIL — `get_latest_completed_today` not defined.

**Step 3: Implement the method**

Add to `backend/src/app/repos/pipeline_run_repo.py`, in the "Singleton / error queries" section (after `get_today_running_run`):

```python
    async def get_latest_completed_today(self) -> PipelineRun | None:
        """Get today's most recent completed pipeline run."""
        today_start = datetime.combine(
            datetime.now(timezone.utc).date(), datetime.min.time()
        ).replace(tzinfo=timezone.utc)
        stmt = (
            select(PipelineRun)
            .where(
                PipelineRun.status == "completed",
                PipelineRun.started_at >= today_start,
            )
            .order_by(PipelineRun.started_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
```

**Step 4: Run tests to verify they pass**

```bash
cd backend && python -m pytest tests/repos/test_pipeline_run_repo_refresh.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/repos/pipeline_run_repo.py backend/tests/repos/test_pipeline_run_repo_refresh.py
git commit -m "feat(repo): add get_latest_completed_today to PipelineRunRepo"
```

---

### Task 5: TrackedRefresher Service — Core Logic

This is the main service. It has two public methods: `run()` (entry point) and internal phases.

**Files:**
- Create: `backend/src/app/services/tracked_refresher.py`
- Test: `backend/tests/services/test_tracked_refresher.py`

**Step 1: Write failing tests for Phase 1 (shared preparation)**

Create `backend/tests/services/test_tracked_refresher.py`:

```python
"""Tests for TrackedRefresher service."""
import uuid
from collections import Counter
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from app.services.tracked_refresher import TrackedRefresher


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


def _make_embedding(opp_id, vector):
    emb = MagicMock()
    emb.opportunity_id = opp_id
    emb.embedding = vector
    return emb


@pytest.mark.asyncio
async def test_run_skips_when_no_completed_pipeline():
    """Refresh should skip gracefully if no pipeline ran today."""
    refresher = TrackedRefresher(
        pipeline_run_repo=AsyncMock(),
        opportunity_repo=AsyncMock(),
        snapshot_repo=AsyncMock(),
        raw_post_repo=AsyncMock(),
        embedding_provider=AsyncMock(),
        embedding_repo=AsyncMock(),
    )
    refresher._pipeline_run_repo.get_latest_completed_today = AsyncMock(return_value=None)

    result = await refresher.run()

    assert result["status"] == "skipped"
    assert "no_pipeline_run" in result["reason"]


@pytest.mark.asyncio
async def test_run_skips_when_no_starred_opportunities():
    """Refresh should skip if no users have starred opportunities."""
    refresher = TrackedRefresher(
        pipeline_run_repo=AsyncMock(),
        opportunity_repo=AsyncMock(),
        snapshot_repo=AsyncMock(),
        raw_post_repo=AsyncMock(),
        embedding_provider=AsyncMock(),
        embedding_repo=AsyncMock(),
    )
    mock_run = MagicMock()
    mock_run.id = uuid.uuid4()
    refresher._pipeline_run_repo.get_latest_completed_today = AsyncMock(return_value=mock_run)
    refresher._opportunity_repo.get_users_with_starred = AsyncMock(return_value=[])

    result = await refresher.run()

    assert result["status"] == "skipped"
    assert "no_starred" in result["reason"]


@pytest.mark.asyncio
async def test_discover_new_posts_by_similarity():
    """Should find new posts above similarity threshold."""
    opp_id = uuid.uuid4()
    opp = _make_opportunity(opp_id=opp_id, source_posts=["existing_1"])

    # Opportunity embedding: unit vector [1, 0, 0]
    opp_emb = np.array([1.0, 0.0, 0.0], dtype=np.float32)

    # Post embeddings: one similar, one dissimilar
    similar_post = _make_post("new_similar", source="hn")
    dissimilar_post = _make_post("new_dissimilar", source="reddit")

    post_embeddings = {
        "new_similar": np.array([0.9, 0.1, 0.0], dtype=np.float32),      # ~0.99 similarity
        "new_dissimilar": np.array([0.0, 0.0, 1.0], dtype=np.float32),   # 0.0 similarity
    }

    refresher = TrackedRefresher(
        pipeline_run_repo=AsyncMock(),
        opportunity_repo=AsyncMock(),
        snapshot_repo=AsyncMock(),
        raw_post_repo=AsyncMock(),
        embedding_provider=AsyncMock(),
        embedding_repo=AsyncMock(),
        similarity_threshold=0.75,
    )

    new_posts = refresher._find_new_posts(
        opp=opp,
        opp_embedding=opp_emb,
        stage1_posts=[similar_post, dissimilar_post],
        post_embeddings=post_embeddings,
    )

    assert len(new_posts) == 1
    assert new_posts[0].source_id == "new_similar"


@pytest.mark.asyncio
async def test_discover_new_posts_excludes_existing():
    """Should not include posts already in source_posts."""
    opp_id = uuid.uuid4()
    opp = _make_opportunity(opp_id=opp_id, source_posts=["already_there"])

    opp_emb = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    post = _make_post("already_there", source="reddit")
    post_embeddings = {
        "already_there": np.array([0.95, 0.05, 0.0], dtype=np.float32),
    }

    refresher = TrackedRefresher(
        pipeline_run_repo=AsyncMock(),
        opportunity_repo=AsyncMock(),
        snapshot_repo=AsyncMock(),
        raw_post_repo=AsyncMock(),
        embedding_provider=AsyncMock(),
        embedding_repo=AsyncMock(),
    )

    new_posts = refresher._find_new_posts(
        opp=opp, opp_embedding=opp_emb,
        stage1_posts=[post], post_embeddings=post_embeddings,
    )

    assert len(new_posts) == 0


@pytest.mark.asyncio
async def test_compute_data_signals():
    """Should aggregate metrics from all posts."""
    posts = [
        _make_post("p1", source="reddit", score=50, num_comments=10),
        _make_post("p2", source="hn", score=100, num_comments=20),
        _make_post("p3", source="reddit", score=30, num_comments=5),
    ]

    refresher = TrackedRefresher(
        pipeline_run_repo=AsyncMock(),
        opportunity_repo=AsyncMock(),
        snapshot_repo=AsyncMock(),
        raw_post_repo=AsyncMock(),
        embedding_provider=AsyncMock(),
        embedding_repo=AsyncMock(),
    )

    signals = refresher._compute_data_signals(posts)

    assert signals["post_count"] == 3
    assert signals["total_upvotes"] == 180
    assert signals["total_comments"] == 35
    assert signals["platform_count"] == 2
    assert signals["platforms"] == {"reddit": 2, "hn": 1}


@pytest.mark.asyncio
async def test_compute_trend_direction():
    """Should derive trend_direction from occurrence_count."""
    refresher = TrackedRefresher(
        pipeline_run_repo=AsyncMock(),
        opportunity_repo=AsyncMock(),
        snapshot_repo=AsyncMock(),
        raw_post_repo=AsyncMock(),
        embedding_provider=AsyncMock(),
        embedding_repo=AsyncMock(),
    )

    assert refresher._compute_trend_direction(1) == "new"
    assert refresher._compute_trend_direction(2) == "stable"
    assert refresher._compute_trend_direction(3) == "stable"
    assert refresher._compute_trend_direction(4) == "rising"
    assert refresher._compute_trend_direction(10) == "rising"


@pytest.mark.asyncio
async def test_carry_forward_snapshot_when_no_new_posts():
    """Should copy last snapshot with today's date if no new posts found."""
    opp_id = uuid.uuid4()
    run_id = uuid.uuid4()

    last_snap = MagicMock()
    last_snap.snapshot_date = date(2026, 3, 9)
    last_snap.overall_score = 75.0
    last_snap.post_count = 5
    last_snap.total_upvotes = 100
    last_snap.total_comments = 20
    last_snap.platform_count = 2

    snapshot_repo = AsyncMock()
    snapshot_repo.get_latest = AsyncMock(return_value=last_snap)
    snapshot_repo.create = AsyncMock()

    refresher = TrackedRefresher(
        pipeline_run_repo=AsyncMock(),
        opportunity_repo=AsyncMock(),
        snapshot_repo=snapshot_repo,
        raw_post_repo=AsyncMock(),
        embedding_provider=AsyncMock(),
        embedding_repo=AsyncMock(),
    )

    await refresher._ensure_snapshot(opp_id, run_id, None, 75.0)

    snapshot_repo.create.assert_called_once()
    created_snap = snapshot_repo.create.call_args[0][0]
    assert created_snap.snapshot_date == date.today()
    assert created_snap.post_count == 5  # Carried forward


@pytest.mark.asyncio
async def test_no_duplicate_snapshot_if_already_exists_today():
    """Should not create snapshot if one already exists for today."""
    last_snap = MagicMock()
    last_snap.snapshot_date = date.today()  # Already exists for today

    snapshot_repo = AsyncMock()
    snapshot_repo.get_latest = AsyncMock(return_value=last_snap)

    refresher = TrackedRefresher(
        pipeline_run_repo=AsyncMock(),
        opportunity_repo=AsyncMock(),
        snapshot_repo=snapshot_repo,
        raw_post_repo=AsyncMock(),
        embedding_provider=AsyncMock(),
        embedding_repo=AsyncMock(),
    )

    await refresher._ensure_snapshot(uuid.uuid4(), uuid.uuid4(), None, 75.0)

    snapshot_repo.create.assert_not_called()
```

**Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/services/test_tracked_refresher.py -v
```

Expected: FAIL — `TrackedRefresher` module does not exist.

**Step 3: Implement TrackedRefresher**

Create `backend/src/app/services/tracked_refresher.py`:

```python
"""Tracked Opportunity Refresh — independent async job.

Runs after nightly pipeline to refresh trend data for starred opportunities:
- Discovers new related posts via embedding similarity
- Recalculates data_signals
- Writes daily snapshots (carry-forward if no new data)
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from collections import Counter
from datetime import date, datetime, timezone

import numpy as np
from langfuse.decorators import observe

from app.models.opportunity_snapshot import OpportunitySnapshot
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo
from app.repos.pipeline_run_repo import PipelineRunRepo
from app.repos.raw_post_repo import RawPostRepo
from app.repos.opportunity_embedding_repo import OpportunityEmbeddingRepo
from app.llm.embedding_provider import EmbeddingProvider

logger = logging.getLogger(__name__)


class TrackedRefresher:
    def __init__(
        self,
        pipeline_run_repo: PipelineRunRepo,
        opportunity_repo: OpportunityRepo,
        snapshot_repo: OpportunitySnapshotRepo,
        raw_post_repo: RawPostRepo,
        embedding_provider: EmbeddingProvider,
        embedding_repo: OpportunityEmbeddingRepo,
        concurrency: int = 10,
        similarity_threshold: float = 0.75,
    ):
        self._pipeline_run_repo = pipeline_run_repo
        self._opportunity_repo = opportunity_repo
        self._snapshot_repo = snapshot_repo
        self._raw_post_repo = raw_post_repo
        self._embedding_provider = embedding_provider
        self._embedding_repo = embedding_repo
        self._concurrency = concurrency
        self._similarity_threshold = similarity_threshold

    @observe(name="tracked_refresh")
    async def run(self) -> dict:
        """Entry point. Returns summary dict."""
        # ── Pre-check ────────────────────────────────────────────
        run = await self._pipeline_run_repo.get_latest_completed_today()
        if not run:
            logger.info("Tracked refresh: no completed pipeline run today, skipping")
            return {"status": "skipped", "reason": "no_pipeline_run"}

        user_ids = await self._opportunity_repo.get_users_with_starred()
        if not user_ids:
            logger.info("Tracked refresh: no users with starred opportunities, skipping")
            return {"status": "skipped", "reason": "no_starred"}

        # ── Phase 1: Shared preparation ──────────────────────────
        stage1_posts = await self._raw_post_repo.get_stage1_passed(run.id)
        if not stage1_posts:
            logger.info("Tracked refresh: no stage1 posts, writing carry-forward snapshots only")

        post_embeddings = await self._compute_post_embeddings(stage1_posts)

        logger.info(
            "Tracked refresh Phase 1 done: %d posts, %d embeddings, %d users",
            len(stage1_posts), len(post_embeddings), len(user_ids),
        )

        # ── Phase 2: Per-user concurrent refresh ─────────────────
        sem = asyncio.Semaphore(self._concurrency)
        stats = {"users": 0, "opps_refreshed": 0, "new_posts_found": 0, "snapshots_created": 0}

        async def _process_user(uid: uuid.UUID):
            async with sem:
                try:
                    user_stats = await self._refresh_user(uid, run.id, stage1_posts, post_embeddings)
                    stats["users"] += 1
                    stats["opps_refreshed"] += user_stats["opps"]
                    stats["new_posts_found"] += user_stats["new_posts"]
                    stats["snapshots_created"] += user_stats["snapshots"]
                except Exception:
                    logger.exception("Tracked refresh failed for user %s", uid)

        await asyncio.gather(*[_process_user(uid) for uid in user_ids])

        logger.info("Tracked refresh completed: %s", stats)
        return {"status": "completed", **stats}

    async def _compute_post_embeddings(self, posts: list) -> dict[str, np.ndarray]:
        """Compute embeddings for Stage 1 posts. Returns {source_id: embedding}."""
        if not posts:
            return {}

        texts = [(p.title or "") + " " + (p.content or "")[:500] for p in posts]
        source_ids = [p.source_id for p in posts]

        embeddings = await self._embedding_provider.embed(texts)

        return {sid: embeddings[i] for i, sid in enumerate(source_ids)}

    async def _refresh_user(
        self,
        user_id: uuid.UUID,
        run_id: uuid.UUID,
        stage1_posts: list,
        post_embeddings: dict[str, np.ndarray],
    ) -> dict:
        """Refresh all starred opportunities for one user."""
        starred = await self._opportunity_repo.list_starred(user_id, limit=200)
        if not starred:
            return {"opps": 0, "new_posts": 0, "snapshots": 0}

        # Batch-load opportunity embeddings
        opp_ids = [opp.id for opp in starred]
        opp_embeddings = await self._load_opp_embeddings(opp_ids)

        user_stats = {"opps": 0, "new_posts": 0, "snapshots": 0}

        for opp in starred:
            try:
                opp_emb = opp_embeddings.get(opp.id)
                new_posts = []

                if opp_emb is not None and stage1_posts:
                    new_posts = self._find_new_posts(opp, opp_emb, stage1_posts, post_embeddings)

                if new_posts:
                    await self._apply_new_posts(opp, new_posts, run_id)
                    user_stats["new_posts"] += len(new_posts)

                snapshot_created = await self._ensure_snapshot(
                    opp.id, run_id,
                    self._compute_data_signals(
                        await self._raw_post_repo.get_by_source_ids(opp.source_posts or [])
                    ) if new_posts else None,
                    opp.overall_score,
                )
                if snapshot_created:
                    user_stats["snapshots"] += 1

                user_stats["opps"] += 1
            except Exception:
                logger.exception("Tracked refresh failed for opp %s", opp.id)

        return user_stats

    async def _load_opp_embeddings(self, opp_ids: list[uuid.UUID]) -> dict[uuid.UUID, np.ndarray]:
        """Load existing embeddings for opportunities from DB."""
        result = {}
        for opp_id in opp_ids:
            emb = await self._embedding_repo.get_by_opportunity_id(opp_id)
            if emb is not None:
                result[opp_id] = np.array(emb.embedding, dtype=np.float32)
        return result

    def _find_new_posts(
        self,
        opp,
        opp_embedding: np.ndarray,
        stage1_posts: list,
        post_embeddings: dict[str, np.ndarray],
    ) -> list:
        """Find Stage 1 posts similar to an opportunity but not already in its source_posts."""
        existing = set(opp.source_posts or [])
        opp_norm = opp_embedding / (np.linalg.norm(opp_embedding) + 1e-10)

        matches = []
        for post in stage1_posts:
            if post.source_id in existing:
                continue
            post_emb = post_embeddings.get(post.source_id)
            if post_emb is None:
                continue
            post_norm = post_emb / (np.linalg.norm(post_emb) + 1e-10)
            similarity = float(np.dot(opp_norm, post_norm))
            if similarity >= self._similarity_threshold:
                matches.append(post)

        return matches

    async def _apply_new_posts(self, opp, new_posts: list, run_id: uuid.UUID) -> None:
        """Append new posts and update trend fields on opportunity."""
        updated_source_posts = list(opp.source_posts or []) + [p.source_id for p in new_posts]

        # Fetch all posts to recompute signals
        all_posts = await self._raw_post_repo.get_by_source_ids(updated_source_posts)
        signals = self._compute_data_signals(all_posts)

        new_occurrence = (opp.occurrence_count or 1) + 1
        trend_dir = self._compute_trend_direction(new_occurrence)

        await self._opportunity_repo.update_tracked_refresh(
            opp_id=opp.id,
            source_posts=updated_source_posts,
            data_signals=signals,
            source_platforms=signals["platforms"],
            occurrence_count=new_occurrence,
            trend_direction=trend_dir,
            cross_platform_count=signals["platform_count"],
            last_seen_at=datetime.now(timezone.utc),
        )

        # Update in-memory object for snapshot
        opp.source_posts = updated_source_posts
        opp.occurrence_count = new_occurrence

    @staticmethod
    def _compute_data_signals(posts: list) -> dict:
        """Aggregate metrics from raw posts."""
        platforms = dict(Counter(p.source for p in posts))
        return {
            "post_count": len(posts),
            "total_upvotes": sum(p.score or 0 for p in posts),
            "total_comments": sum(p.num_comments or 0 for p in posts),
            "platform_count": len(platforms),
            "platforms": platforms,
        }

    @staticmethod
    def _compute_trend_direction(occurrence_count: int) -> str:
        if occurrence_count >= 4:
            return "rising"
        elif occurrence_count >= 2:
            return "stable"
        return "new"

    async def _ensure_snapshot(
        self,
        opp_id: uuid.UUID,
        run_id: uuid.UUID,
        data_signals: dict | None,
        overall_score: float | None,
    ) -> bool:
        """Create today's snapshot. Carry forward if no new data. Returns True if created."""
        last = await self._snapshot_repo.get_latest(opp_id)

        # Already has snapshot for today — skip
        if last and last.snapshot_date == date.today():
            return False

        if data_signals:
            # New data available
            snap = OpportunitySnapshot(
                opportunity_id=opp_id,
                run_id=run_id,
                snapshot_date=date.today(),
                overall_score=overall_score,
                post_count=data_signals["post_count"],
                total_upvotes=data_signals["total_upvotes"],
                total_comments=data_signals["total_comments"],
                platform_count=data_signals["platform_count"],
            )
        elif last:
            # Carry forward last snapshot
            snap = OpportunitySnapshot(
                opportunity_id=opp_id,
                run_id=run_id,
                snapshot_date=date.today(),
                overall_score=last.overall_score,
                post_count=last.post_count,
                total_upvotes=last.total_upvotes,
                total_comments=last.total_comments,
                platform_count=last.platform_count,
            )
        else:
            # No previous snapshot and no new data — nothing to do
            return False

        await self._snapshot_repo.create(snap)
        return True
```

**Step 4: Run tests to verify they pass**

```bash
cd backend && python -m pytest tests/services/test_tracked_refresher.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/services/tracked_refresher.py backend/tests/services/test_tracked_refresher.py
git commit -m "feat: add TrackedRefresher service for starred opportunity trend refresh"
```

---

### Task 6: Factory Function — `run_tracked_refresh`

**Files:**
- Modify: `backend/src/app/services/pipeline_factory.py`
- Test: `backend/tests/services/test_tracked_refresh_factory.py`

**Step 1: Write failing test**

Create `backend/tests/services/test_tracked_refresh_factory.py`:

```python
"""Test for run_tracked_refresh factory function."""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock


@pytest.mark.asyncio
async def test_run_tracked_refresh_wires_dependencies():
    """Verify factory creates TrackedRefresher with correct deps and calls run()."""
    mock_refresher_instance = AsyncMock()
    mock_refresher_instance.run = AsyncMock(return_value={"status": "completed", "users": 1})

    mock_refresher_cls = MagicMock(return_value=mock_refresher_instance)

    with (
        patch("app.services.pipeline_factory.async_session") as mock_session_factory,
        patch("app.services.pipeline_factory.TrackedRefresher", mock_refresher_cls),
        patch("app.services.pipeline_factory.EmbeddingProvider") as mock_emb_provider,
    ):
        mock_session = AsyncMock()
        mock_session_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session_factory.return_value.__aexit__ = AsyncMock(return_value=False)

        from app.services.pipeline_factory import run_tracked_refresh
        # Call the unwrapped version if decorated with @observe
        fn = getattr(run_tracked_refresh, "__wrapped__", run_tracked_refresh)
        result = await fn()

    mock_refresher_cls.assert_called_once()
    mock_refresher_instance.run.assert_called_once()
    assert result["status"] == "completed"
```

**Step 2: Run test to verify it fails**

```bash
cd backend && python -m pytest tests/services/test_tracked_refresh_factory.py -v
```

Expected: FAIL — `run_tracked_refresh` not found.

**Step 3: Implement factory function**

Add to `backend/src/app/services/pipeline_factory.py`:

Import at top (add near existing imports):
```python
from app.services.tracked_refresher import TrackedRefresher
```

Add the function at end of file:

```python
@observe(name="run_tracked_refresh")
async def run_tracked_refresh() -> dict:
    """Run tracked opportunity refresh as an independent job."""
    async with async_session() as session:
        refresher = TrackedRefresher(
            pipeline_run_repo=PipelineRunRepo(session),
            opportunity_repo=OpportunityRepo(session),
            snapshot_repo=OpportunitySnapshotRepo(session),
            raw_post_repo=RawPostRepo(session),
            embedding_provider=EmbeddingProvider(
                api_key=settings.embedding_api_key,
                base_url=settings.embedding_base_url,
                model=settings.embedding_model,
                dim=settings.embedding_dim,
            ),
            embedding_repo=OpportunityEmbeddingRepo(session),
            concurrency=settings.tracked_refresh_concurrency,
            similarity_threshold=settings.tracked_refresh_similarity_threshold,
        )
        result = await refresher.run()
        await session.commit()
    return result
```

Note: check `pipeline_factory.py` for the exact config field names for embedding — they may be `embedding_api_key` / `embedding_base_url` etc. Adjust to match existing usage in `create_pipeline()` or wherever `EmbeddingProvider` is currently instantiated. Follow the existing pattern in the file.

**Step 4: Run test to verify it passes**

```bash
cd backend && python -m pytest tests/services/test_tracked_refresh_factory.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/services/pipeline_factory.py backend/tests/services/test_tracked_refresh_factory.py
git commit -m "feat: add run_tracked_refresh factory function"
```

---

### Task 7: Scheduler Integration

**Files:**
- Modify: `backend/src/app/services/scheduler.py`
- Test: `backend/tests/services/test_scheduler_refresh.py`

**Step 1: Write failing test**

Create `backend/tests/services/test_scheduler_refresh.py`:

```python
"""Test for tracked refresh scheduler job registration."""
from unittest.mock import patch, MagicMock

from app.services.scheduler import _add_tracked_refresh_job


def test_add_tracked_refresh_job_registers_with_scheduler():
    """Verify the job is added to APScheduler with correct parameters."""
    with patch("app.services.scheduler.scheduler") as mock_scheduler:
        _add_tracked_refresh_job()

        mock_scheduler.add_job.assert_called_once()
        call_kwargs = mock_scheduler.add_job.call_args
        assert call_kwargs.kwargs.get("id") == "tracked_opportunity_refresh" or \
               call_kwargs[1].get("id") == "tracked_opportunity_refresh"
```

**Step 2: Run test to verify it fails**

```bash
cd backend && python -m pytest tests/services/test_scheduler_refresh.py -v
```

Expected: FAIL — `_add_tracked_refresh_job` not found.

**Step 3: Implement scheduler integration**

Modify `backend/src/app/services/scheduler.py`:

Add at top with other constants (after line 15):
```python
JOB_ID_TRACKED_REFRESH = "tracked_opportunity_refresh"
```

Add import at top:
```python
from app.services.pipeline_factory import run_tracked_refresh
```

Add the worker and job registration functions (follow the pattern of `_run_nightly_with_retry` and `_add_nightly_job`):

```python
async def _run_tracked_refresh():
    """Worker for tracked opportunity refresh job."""
    logger.info("Starting tracked opportunity refresh")
    try:
        result = await run_tracked_refresh()
        logger.info("Tracked refresh completed: %s", result)
    except Exception:
        logger.exception("Tracked refresh failed")


def _add_tracked_refresh_job():
    """Add the tracked opportunity refresh cron job."""
    trigger = CronTrigger(
        hour=settings.tracked_refresh_hour,
        minute=settings.tracked_refresh_minute,
        timezone=settings.nightly_pipeline_timezone,
    )
    scheduler.add_job(
        _run_tracked_refresh,
        trigger=trigger,
        id=JOB_ID_TRACKED_REFRESH,
        replace_existing=True,
        misfire_grace_time=3600,
    )
    logger.info(
        "Tracked refresh job scheduled at %02d:%02d %s",
        settings.tracked_refresh_hour,
        settings.tracked_refresh_minute,
        settings.nightly_pipeline_timezone,
    )
```

Add call in `init_scheduler()` (after `_add_email_delivery_job()`):
```python
    _add_tracked_refresh_job()
```

**Step 4: Run test to verify it passes**

```bash
cd backend && python -m pytest tests/services/test_scheduler_refresh.py -v
```

Expected: PASS

**Step 5: Run all tests**

```bash
cd backend && python -m pytest tests/ -v --timeout=30
```

Expected: All tests PASS, no regressions.

**Step 6: Commit**

```bash
git add backend/src/app/services/scheduler.py backend/tests/services/test_scheduler_refresh.py
git commit -m "feat: add tracked refresh to scheduler (04:30 daily)"
```

---

### Task 8: Integration Smoke Test

**Files:**
- Test: `backend/tests/services/test_tracked_refresher_integration.py`

**Step 1: Write integration test**

Create `backend/tests/services/test_tracked_refresher_integration.py`:

```python
"""Integration-style test for TrackedRefresher end-to-end flow."""
import uuid
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pytest

from app.models.opportunity_snapshot import OpportunitySnapshot
from app.services.tracked_refresher import TrackedRefresher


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

    pipeline_run_repo = AsyncMock()
    pipeline_run_repo.get_latest_completed_today = AsyncMock(return_value=mock_run)

    # Mock opportunity
    opp = MagicMock()
    opp.id = opp_id
    opp.source_posts = ["old_post_1"]
    opp.occurrence_count = 1
    opp.overall_score = 80.0
    opp.last_seen_at = datetime(2026, 3, 9, tzinfo=timezone.utc)

    opportunity_repo = AsyncMock()
    opportunity_repo.get_users_with_starred = AsyncMock(return_value=[user_id])
    opportunity_repo.list_starred = AsyncMock(return_value=[opp])
    opportunity_repo.update_tracked_refresh = AsyncMock()

    # Mock raw post repo
    new_post = _make_post("new_post_1", title="Relevant post", source="hn", score=50, num_comments=15)
    old_post = _make_post("old_post_1", title="Old post", source="reddit", score=30, num_comments=10)

    raw_post_repo = AsyncMock()
    raw_post_repo.get_stage1_passed = AsyncMock(return_value=[new_post])
    raw_post_repo.get_by_source_ids = AsyncMock(return_value=[old_post, new_post])

    # Mock embedding provider — returns unit vectors
    opp_vector = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    post_vector = np.array([0.95, 0.1, 0.0], dtype=np.float32)  # High similarity

    embedding_provider = AsyncMock()
    embedding_provider.embed = AsyncMock(return_value=np.array([post_vector]))

    # Mock embedding repo — opportunity has embedding
    opp_emb = MagicMock()
    opp_emb.opportunity_id = opp_id
    opp_emb.embedding = opp_vector.tolist()

    embedding_repo = AsyncMock()
    embedding_repo.get_by_opportunity_id = AsyncMock(return_value=opp_emb)

    # Mock snapshot repo
    snapshot_repo = AsyncMock()
    snapshot_repo.get_latest = AsyncMock(return_value=None)  # No prior snapshot
    snapshot_repo.create = AsyncMock()

    # Run
    refresher = TrackedRefresher(
        pipeline_run_repo=pipeline_run_repo,
        opportunity_repo=opportunity_repo,
        snapshot_repo=snapshot_repo,
        raw_post_repo=raw_post_repo,
        embedding_provider=embedding_provider,
        embedding_repo=embedding_repo,
        similarity_threshold=0.75,
    )

    result = await refresher.run()

    # Assertions
    assert result["status"] == "completed"
    assert result["users"] == 1
    assert result["new_posts_found"] == 1
    assert result["snapshots_created"] == 1

    # Verify opportunity was updated with new post
    opportunity_repo.update_tracked_refresh.assert_called_once()
    call_kwargs = opportunity_repo.update_tracked_refresh.call_args.kwargs
    assert "new_post_1" in call_kwargs["source_posts"]
    assert "old_post_1" in call_kwargs["source_posts"]
    assert call_kwargs["occurrence_count"] == 2
    assert call_kwargs["trend_direction"] == "stable"

    # Verify snapshot was created
    snapshot_repo.create.assert_called_once()
    snap = snapshot_repo.create.call_args[0][0]
    assert snap.snapshot_date == date.today()
    assert snap.post_count == 2
    assert snap.total_upvotes == 80  # 30 + 50
```

**Step 2: Run test**

```bash
cd backend && python -m pytest tests/services/test_tracked_refresher_integration.py -v
```

Expected: PASS

**Step 3: Run full test suite**

```bash
cd backend && python -m pytest tests/ -v --timeout=60
```

Expected: All PASS

**Step 4: Commit**

```bash
git add backend/tests/services/test_tracked_refresher_integration.py
git commit -m "test: add integration smoke test for TrackedRefresher"
```
