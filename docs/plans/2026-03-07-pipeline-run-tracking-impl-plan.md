# Pipeline Run Tracking Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a `pipeline_runs` + `pipeline_user_runs` tracking system so every pipeline execution has a `run_id`, persists intermediate results at each stage, and supports resuming from any failed stage.

**Architecture:** Two new tables (`pipeline_runs` for shared stages, `pipeline_user_runs` for per-user stages) track progress and store intermediate results as JSONB. `raw_posts` gets Stage 1 result cache fields. `opportunities` and `daily_reports` get `run_id` FK. The pipeline is modified to check for resumable state before each stage.

**Tech Stack:** SQLAlchemy 2.0 async models, Alembic migrations, FastAPI, PostgreSQL JSONB

---

## Reference: Current Pipeline Stages

```
Shared:    Collection → Stage 1 (filter) → Stage 2 (cluster)
Per-user:  Stage 2.5 (historical match) → Stage 2.7 (prematch) → Stage 3 (deep analysis) → Stage 4 (report)
```

Key data structures:
- Stage 1 output: posts with `filter_keywords`, `pain_type`, `opportunity_score` added
- Stage 2 output: `OpportunityCluster(title, summary, post_indices, posts, pain_type, signal_score)`
- Stage 2.5 output: `dict[int, dict]` — cluster_idx → `{id, title, occurrence_count, first_seen_at}`
- Stage 2.7 output: `list[PreMatchResult]` — `PreMatchResult(relevance_type, match_score, matched_fact_ids, connection, analysis_angle)`

---

### Task 1: Create `PipelineRun` and `PipelineUserRun` Models

**Files:**
- Create: `backend/src/app/models/pipeline_run.py`
- Modify: `backend/src/app/models/__init__.py`
- Modify: `backend/alembic/env.py`

**Step 1: Create the model file**

```python
# backend/src/app/models/pipeline_run.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Integer, Text, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="collecting", index=True
    )  # collecting / filtering / clustering / completed / failed
    failed_stage: Mapped[str | None] = mapped_column(String(20), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timeline
    started_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    collection_done_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    stage1_done_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    stage2_done_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    # Funnel stats
    posts_collected: Mapped[int] = mapped_column(Integer, default=0)
    posts_filtered: Mapped[int] = mapped_column(Integer, default=0)
    clusters_formed: Mapped[int] = mapped_column(Integer, default=0)
    source_breakdown: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Intermediate results for resume
    stage2_clusters: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class PipelineUserRun(Base):
    __tablename__ = "pipeline_user_runs"
    __table_args__ = (
        UniqueConstraint("run_id", "user_id", name="uq_pipeline_user_run"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pipeline_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )  # pending / matching / analyzing / reporting / completed / failed
    failed_stage: Mapped[str | None] = mapped_column(String(20), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timeline
    started_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    stage2_5_done_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    stage2_7_done_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    stage3_done_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    # Stats
    opportunities_created: Mapped[int] = mapped_column(Integer, default=0)

    # Intermediate results for resume
    stage2_5_historical: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    stage2_7_prematch: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
```

**Step 2: Register models in `__init__.py` and `env.py`**

Add to `backend/src/app/models/__init__.py`:
```python
from app.models.pipeline_run import PipelineRun, PipelineUserRun
```
And add `"PipelineRun", "PipelineUserRun"` to `__all__`.

Add to `backend/alembic/env.py` imports:
```python
from app.models.pipeline_run import PipelineRun, PipelineUserRun  # noqa: F401
```

**Step 3: Commit**

```bash
git add backend/src/app/models/pipeline_run.py backend/src/app/models/__init__.py backend/alembic/env.py
git commit -m "feat: add PipelineRun and PipelineUserRun models"
```

---

### Task 2: Add Stage 1 Cache Fields to `raw_posts` and `run_id` to Existing Tables

**Files:**
- Modify: `backend/src/app/models/raw_post.py`
- Modify: `backend/src/app/models/opportunity.py`
- Modify: `backend/src/app/models/daily_report.py`

**Step 1: Add Stage 1 fields to RawPost**

Add these fields after the existing `metadata_extra` field in `backend/src/app/models/raw_post.py`:

```python
    # Stage 1 result cache (for pipeline resume)
    stage1_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    stage1_passed: Mapped[bool | None] = mapped_column(nullable=True)
    stage1_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stage1_pain_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
```

Note: `stage1_run_id` is not a FK — we don't need cascading behavior, just a loose reference.

**Step 2: Add `run_id` to Opportunity**

Add after the `user_id` field in `backend/src/app/models/opportunity.py`:

```python
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pipeline_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
```

**Step 3: Add `run_id` to DailyReport**

Add after the `user_id` field in `backend/src/app/models/daily_report.py`:

```python
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pipeline_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
```

**Step 4: Commit**

```bash
git add backend/src/app/models/raw_post.py backend/src/app/models/opportunity.py backend/src/app/models/daily_report.py
git commit -m "feat: add stage1 cache fields to raw_posts, run_id to opportunities and daily_reports"
```

---

### Task 3: Generate and Apply Alembic Migration

**Files:**
- Create: `backend/alembic/versions/<auto>_add_pipeline_run_tracking.py` (autogenerated)

**Step 1: Generate migration**

```bash
cd backend
source .venv/bin/activate
alembic revision --autogenerate -m "add pipeline run tracking"
```

**Step 2: Review the generated migration**

Verify it contains:
- `CREATE TABLE pipeline_runs` with all columns
- `CREATE TABLE pipeline_user_runs` with all columns + unique constraint
- `ALTER TABLE raw_posts ADD COLUMN stage1_run_id`, `stage1_passed`, `stage1_score`, `stage1_pain_type`
- `ALTER TABLE opportunities ADD COLUMN run_id`
- `ALTER TABLE daily_reports ADD COLUMN run_id`
- Appropriate indexes

**Step 3: Apply migration**

```bash
alembic upgrade head
```

**Step 4: Commit**

```bash
git add backend/alembic/versions/
git commit -m "migration: add pipeline run tracking tables and fields"
```

---

### Task 4: Create `PipelineRunRepo`

**Files:**
- Create: `backend/src/app/repos/pipeline_run_repo.py`
- Test: `backend/tests/repos/test_pipeline_run_repo.py`

**Step 1: Write the repo tests**

```python
# backend/tests/repos/test_pipeline_run_repo.py
import uuid
import pytest
from datetime import datetime, timezone

from app.models.pipeline_run import PipelineRun, PipelineUserRun
from app.repos.pipeline_run_repo import PipelineRunRepo


@pytest.fixture
def repo(db_session):
    return PipelineRunRepo(db_session)


@pytest.mark.asyncio
async def test_create_run(repo):
    run = await repo.create_run()
    assert run.id is not None
    assert run.status == "collecting"
    assert run.started_at is not None


@pytest.mark.asyncio
async def test_update_stage(repo):
    run = await repo.create_run()
    await repo.update_run(run.id, status="filtering", posts_collected=500)
    updated = await repo.get_run(run.id)
    assert updated.status == "filtering"
    assert updated.posts_collected == 500


@pytest.mark.asyncio
async def test_mark_failed(repo):
    run = await repo.create_run()
    await repo.mark_failed(run.id, stage="clustering", error="LLM timeout")
    updated = await repo.get_run(run.id)
    assert updated.status == "failed"
    assert updated.failed_stage == "clustering"
    assert updated.error_message == "LLM timeout"


@pytest.mark.asyncio
async def test_create_user_run(repo, test_user_id):
    run = await repo.create_run()
    user_run = await repo.create_user_run(run.id, test_user_id)
    assert user_run.run_id == run.id
    assert user_run.user_id == test_user_id
    assert user_run.status == "pending"


@pytest.mark.asyncio
async def test_update_user_run(repo, test_user_id):
    run = await repo.create_run()
    user_run = await repo.create_user_run(run.id, test_user_id)
    await repo.update_user_run(
        user_run.id,
        status="analyzing",
        stage2_5_historical={"0": {"id": "abc", "occurrence_count": 2}},
    )
    updated = await repo.get_user_run(user_run.id)
    assert updated.status == "analyzing"
    assert updated.stage2_5_historical == {"0": {"id": "abc", "occurrence_count": 2}}


@pytest.mark.asyncio
async def test_get_latest_run(repo):
    run1 = await repo.create_run()
    await repo.update_run(run1.id, status="completed")
    run2 = await repo.create_run()
    latest = await repo.get_latest_run()
    assert latest.id == run2.id


@pytest.mark.asyncio
async def test_get_resumable_run(repo):
    run = await repo.create_run()
    await repo.mark_failed(run.id, stage="clustering", error="timeout")
    resumable = await repo.get_latest_failed_run()
    assert resumable is not None
    assert resumable.id == run.id
    assert resumable.failed_stage == "clustering"
```

**Step 2: Run tests to verify they fail**

```bash
cd backend
python -m pytest tests/repos/test_pipeline_run_repo.py -v
```

Expected: ImportError / FAIL (repo doesn't exist yet)

**Step 3: Write the repo**

```python
# backend/src/app/repos/pipeline_run_repo.py
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.pipeline_run import PipelineRun, PipelineUserRun


class PipelineRunRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    # ── PipelineRun (shared) ─────────────────────────

    async def create_run(self) -> PipelineRun:
        run = PipelineRun()
        self.session.add(run)
        await self.session.commit()
        await self.session.refresh(run)
        return run

    async def get_run(self, run_id: uuid.UUID) -> PipelineRun | None:
        return await self.session.get(PipelineRun, run_id)

    async def update_run(self, run_id: uuid.UUID, **kwargs: Any) -> None:
        stmt = update(PipelineRun).where(PipelineRun.id == run_id).values(**kwargs)
        await self.session.execute(stmt)
        await self.session.commit()

    async def mark_failed(self, run_id: uuid.UUID, stage: str, error: str) -> None:
        await self.update_run(
            run_id,
            status="failed",
            failed_stage=stage,
            error_message=error[:2000],
        )

    async def mark_stage_done(
        self, run_id: uuid.UUID, stage: str, **kwargs: Any
    ) -> None:
        now = datetime.now(timezone.utc)
        timestamp_field = f"{stage}_done_at"
        updates: dict[str, Any] = {timestamp_field: now, **kwargs}
        await self.update_run(run_id, **updates)

    async def get_latest_run(self) -> PipelineRun | None:
        stmt = select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_latest_failed_run(self) -> PipelineRun | None:
        stmt = (
            select(PipelineRun)
            .where(PipelineRun.status == "failed")
            .order_by(PipelineRun.started_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ── PipelineUserRun (per-user) ───────────────────

    async def create_user_run(
        self, run_id: uuid.UUID, user_id: uuid.UUID
    ) -> PipelineUserRun:
        user_run = PipelineUserRun(run_id=run_id, user_id=user_id)
        self.session.add(user_run)
        await self.session.commit()
        await self.session.refresh(user_run)
        return user_run

    async def get_user_run(self, user_run_id: uuid.UUID) -> PipelineUserRun | None:
        return await self.session.get(PipelineUserRun, user_run_id)

    async def get_user_run_by_run_and_user(
        self, run_id: uuid.UUID, user_id: uuid.UUID
    ) -> PipelineUserRun | None:
        stmt = select(PipelineUserRun).where(
            PipelineUserRun.run_id == run_id,
            PipelineUserRun.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_user_run(self, user_run_id: uuid.UUID, **kwargs: Any) -> None:
        stmt = (
            update(PipelineUserRun)
            .where(PipelineUserRun.id == user_run_id)
            .values(**kwargs)
        )
        await self.session.execute(stmt)
        await self.session.commit()

    async def mark_user_failed(
        self, user_run_id: uuid.UUID, stage: str, error: str
    ) -> None:
        await self.update_user_run(
            user_run_id,
            status="failed",
            failed_stage=stage,
            error_message=error[:2000],
        )

    async def mark_user_stage_done(
        self, user_run_id: uuid.UUID, stage: str, **kwargs: Any
    ) -> None:
        now = datetime.now(timezone.utc)
        timestamp_field = f"{stage}_done_at"
        updates: dict[str, Any] = {timestamp_field: now, **kwargs}
        await self.update_user_run(user_run_id, **updates)
```

**Step 4: Run tests to verify they pass**

```bash
cd backend
python -m pytest tests/repos/test_pipeline_run_repo.py -v
```

Expected: all tests PASS (may need to adjust fixtures like `test_user_id` and `db_session` to match project conventions — check existing test files for patterns).

**Step 5: Commit**

```bash
git add backend/src/app/repos/pipeline_run_repo.py backend/tests/repos/test_pipeline_run_repo.py
git commit -m "feat: add PipelineRunRepo with tests"
```

---

### Task 5: Add Stage 1 Cache Methods to `RawPostRepo`

**Files:**
- Modify: `backend/src/app/repos/raw_post_repo.py`
- Test: `backend/tests/repos/test_raw_post_repo.py` (create if not exists)

**Step 1: Write tests**

```python
# Add to existing test file or create new one
@pytest.mark.asyncio
async def test_update_stage1_results(repo):
    """Batch update stage1 results on raw_posts."""
    # Assume some posts already exist via upsert_posts
    results = {
        "source_id_1": {"passed": True, "score": 4, "pain_type": "pain_point"},
        "source_id_2": {"passed": False, "score": 1, "pain_type": ""},
    }
    run_id = uuid.uuid4()
    await repo.update_stage1_results(run_id, results)


@pytest.mark.asyncio
async def test_get_stage1_passed(repo):
    """Get posts that passed stage1 for a given run."""
    run_id = uuid.uuid4()
    posts = await repo.get_stage1_passed(run_id)
    assert isinstance(posts, list)
```

**Step 2: Add methods to `RawPostRepo`**

Add to `backend/src/app/repos/raw_post_repo.py`:

```python
    async def update_stage1_results(
        self, run_id: uuid.UUID, results: dict[str, dict]
    ) -> None:
        """Batch update stage1 results on raw_posts.

        Args:
            run_id: The pipeline run ID.
            results: {source_id: {passed: bool, score: int, pain_type: str}}
        """
        for source_id, result in results.items():
            stmt = (
                update(RawPost)
                .where(RawPost.source_id == source_id)
                .values(
                    stage1_run_id=run_id,
                    stage1_passed=result["passed"],
                    stage1_score=result.get("score"),
                    stage1_pain_type=result.get("pain_type"),
                )
            )
            await self.session.execute(stmt)
        await self.session.commit()

    async def get_stage1_passed(self, run_id: uuid.UUID) -> list[RawPost]:
        """Get all posts that passed stage1 in a given run."""
        stmt = select(RawPost).where(
            RawPost.stage1_run_id == run_id,
            RawPost.stage1_passed == True,  # noqa: E712
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_unevaluated_posts(
        self, run_id: uuid.UUID, source_ids: list[str]
    ) -> list[str]:
        """Get source_ids not yet evaluated in this run (for partial stage1 retry)."""
        stmt = select(RawPost.source_id).where(
            RawPost.source_id.in_(source_ids),
            RawPost.stage1_run_id == run_id,
        )
        result = await self.session.execute(stmt)
        already_evaluated = {row[0] for row in result.all()}
        return [sid for sid in source_ids if sid not in already_evaluated]
```

Add import at top of file:
```python
from sqlalchemy import select, update
```

**Step 3: Run tests**

```bash
cd backend
python -m pytest tests/repos/test_raw_post_repo.py -v
```

**Step 4: Commit**

```bash
git add backend/src/app/repos/raw_post_repo.py backend/tests/repos/test_raw_post_repo.py
git commit -m "feat: add stage1 cache methods to RawPostRepo"
```

---

### Task 6: Wire `run_id` into Pipeline — Shared Stages

This is the core change. Modify `run_shared_stages()` to create a `PipelineRun`, persist results at each stage checkpoint, and support resume.

**Files:**
- Modify: `backend/src/app/services/pipeline.py`
- Modify: `backend/src/app/services/pipeline_factory.py` (to inject `PipelineRunRepo`)

**Step 1: Update `AnalysisPipeline.__init__` to accept `PipelineRunRepo`**

In `backend/src/app/services/pipeline.py`, add to constructor:

```python
from app.repos.pipeline_run_repo import PipelineRunRepo

# In __init__ parameters:
    pipeline_run_repo: PipelineRunRepo | None = None,

# In __init__ body:
    self.pipeline_run_repo = pipeline_run_repo
```

**Step 2: Modify `run_shared_stages` signature and add run tracking**

Change signature to accept an optional `run_id` for resume:

```python
@observe(name="shared-stages")
async def run_shared_stages(
    self,
    progress_callback: ProgressCallback | None = None,
    resume_run_id: uuid.UUID | None = None,
) -> SharedPipelineResult | None:
```

Add `run_id` to `SharedPipelineResult`:

```python
class SharedPipelineResult:
    def __init__(
        self,
        filtered_posts: list[dict],
        clusters: list,
        total_scanned: int,
        source_breakdown: dict[str, int],
        run_id: uuid.UUID | None = None,
    ):
        self.filtered_posts = filtered_posts
        self.clusters = clusters
        self.total_scanned = total_scanned
        self.source_breakdown = source_breakdown
        self.run_id = run_id
```

**Step 3: Add run lifecycle to `run_shared_stages`**

At the start of `run_shared_stages`, after the `_progress` helper:

```python
    # Create or resume pipeline run
    run_id = resume_run_id
    resume_from: str | None = None
    if run_id and self.pipeline_run_repo:
        existing = await self.pipeline_run_repo.get_run(run_id)
        if existing and existing.status == "failed":
            resume_from = existing.failed_stage
            await self.pipeline_run_repo.update_run(run_id, status="collecting", failed_stage=None, error_message=None)
            logger.info(f"Resuming pipeline run {run_id} from {resume_from}")

    if not run_id and self.pipeline_run_repo:
        run = await self.pipeline_run_repo.create_run()
        run_id = run.id
        logger.info(f"Created pipeline run {run_id}")
```

**Step 4: Add checkpoints after each stage**

After collection (after `source_breakdown` is built, ~line 264):
```python
    # Checkpoint: collection done
    if self.pipeline_run_repo and run_id:
        await self.pipeline_run_repo.mark_stage_done(
            run_id, "collection",
            status="filtering",
            posts_collected=total_scanned,
            source_breakdown=source_breakdown,
        )
```

After Stage 1 filter (after `filtered_posts` is computed, ~line 330):
```python
    # Persist stage1 results to raw_posts
    if self.pipeline_run_repo and run_id:
        stage1_results = {}
        # Mark passed posts
        for p in filtered_posts:
            stage1_results[p["source_id"]] = {
                "passed": True,
                "score": p.get("opportunity_score", 0),
                "pain_type": p.get("pain_type", ""),
            }
        # Mark failed posts (those in posts_for_filter but not in filtered_posts)
        passed_ids = {p["source_id"] for p in filtered_posts}
        for p in posts_for_filter:
            if p["source_id"] not in passed_ids:
                stage1_results[p["source_id"]] = {
                    "passed": False,
                    "score": p.get("opportunity_score", 0),
                    "pain_type": "",
                }
        await self.raw_post_repo.update_stage1_results(run_id, stage1_results)
        await self.pipeline_run_repo.mark_stage_done(
            run_id, "stage1",
            status="clustering",
            posts_filtered=len(filtered_posts),
        )
```

After Stage 2 cluster (after `clusters` is computed, ~line 356):
```python
    # Serialize and persist clusters
    if self.pipeline_run_repo and run_id:
        from dataclasses import asdict
        clusters_json = [asdict(c) for c in clusters]
        # Convert non-serializable fields (datetime etc.) in posts
        for cj in clusters_json:
            for post in cj.get("posts", []):
                for key, val in list(post.items()):
                    if isinstance(val, datetime):
                        post[key] = val.isoformat()
        await self.pipeline_run_repo.mark_stage_done(
            run_id, "stage2",
            status="completed",
            clusters_formed=len(clusters),
            stage2_clusters=clusters_json,
        )
```

**Step 5: Add resume logic — skip completed stages**

After the resume detection block, add stage-skipping logic:

```python
    if resume_from and resume_from in ("clustering", "analyzing", "reporting"):
        # Skip collection + stage1: load from DB
        logger.info(f"Skipping collection and stage1 (resuming from {resume_from})")
        passed_posts = await self.raw_post_repo.get_stage1_passed(run_id)
        total_scanned = (await self.pipeline_run_repo.get_run(run_id)).posts_collected
        source_breakdown_raw = (await self.pipeline_run_repo.get_run(run_id)).source_breakdown or {}

        # Reconstruct filtered_posts dicts from RawPost objects
        filtered_posts = [
            {
                "source_id": p.source_id,
                "source": p.source,
                "community": p.community,
                "language": p.language,
                "title": p.title,
                "content": p.content,
                "top_comments": p.top_comments,
                "url": p.url,
                "score": p.score,
                "num_comments": p.num_comments,
                "author": p.author,
                "posted_at": p.posted_at,
                "pain_type": p.stage1_pain_type,
                "opportunity_score": p.stage1_score,
            }
            for p in passed_posts
        ]
        await _progress("filtering", f"Loaded {len(filtered_posts)} cached stage1 results", len(filtered_posts), total_scanned)

        if resume_from == "clustering":
            # Need to re-run stage 2
            pass  # Fall through to clustering code below
        else:
            # Load cached clusters too
            existing_run = await self.pipeline_run_repo.get_run(run_id)
            if existing_run and existing_run.stage2_clusters:
                from app.analyzers.stage2_cluster import OpportunityCluster
                clusters = [
                    OpportunityCluster(**cj) for cj in existing_run.stage2_clusters
                ]
                return SharedPipelineResult(
                    filtered_posts=filtered_posts,
                    clusters=clusters,
                    total_scanned=total_scanned,
                    source_breakdown=source_breakdown_raw,
                    run_id=run_id,
                )

        # Run stage 2 only (collection + stage1 skipped)
        await _progress("clustering", f"Clustering {len(filtered_posts)} posts", 0, 0)
        clusters = await self.clusterer.cluster(filtered_posts)
        # ... (same cluster checkpoint code as above)

        return SharedPipelineResult(
            filtered_posts=filtered_posts,
            clusters=clusters,
            total_scanned=total_scanned,
            source_breakdown=source_breakdown_raw,
            run_id=run_id,
        )

    # Otherwise, proceed with normal flow (existing code)
```

**Step 6: Include `run_id` in the normal-flow return**

Update the return statements in the normal flow to include `run_id`:

```python
    return SharedPipelineResult(
        filtered_posts=filtered_posts,
        clusters=clusters,
        total_scanned=total_scanned,
        source_breakdown=source_breakdown,
        run_id=run_id,
    )
```

**Step 7: Wrap stage bodies in try/except to mark failures**

Wrap each stage in the normal flow with error handling:

```python
    try:
        # ... collection code ...
    except Exception as e:
        if self.pipeline_run_repo and run_id:
            await self.pipeline_run_repo.mark_failed(run_id, "collecting", str(e))
        raise

    try:
        # ... stage 1 code ...
    except Exception as e:
        if self.pipeline_run_repo and run_id:
            await self.pipeline_run_repo.mark_failed(run_id, "filtering", str(e))
        raise

    try:
        # ... stage 2 code ...
    except Exception as e:
        if self.pipeline_run_repo and run_id:
            await self.pipeline_run_repo.mark_failed(run_id, "clustering", str(e))
        raise
```

**Step 8: Update `pipeline_factory.py`**

In `backend/src/app/services/pipeline_factory.py`, inject `PipelineRunRepo`:

```python
from app.repos.pipeline_run_repo import PipelineRunRepo

# In the factory function, add:
pipeline_run_repo = PipelineRunRepo(session)

# Pass to AnalysisPipeline constructor:
pipeline_run_repo=pipeline_run_repo,
```

**Step 9: Commit**

```bash
git add backend/src/app/services/pipeline.py backend/src/app/services/pipeline_factory.py
git commit -m "feat: wire run_id into shared pipeline stages with checkpoints and resume"
```

---

### Task 7: Wire `run_id` into Pipeline — Per-User Stages

**Files:**
- Modify: `backend/src/app/services/pipeline.py` (the `run_for_user` method)

**Step 1: Update `run_for_user` signature**

```python
@observe(name="per-user-stages")
async def run_for_user(
    self, user_id: uuid.UUID, shared_result: SharedPipelineResult,
    progress_callback: ProgressCallback | None = None,
) -> dict:
```

No signature change needed — `shared_result.run_id` carries the run_id.

**Step 2: Create `PipelineUserRun` at start of `run_for_user`**

After the `_progress` helper definition:

```python
    run_id = shared_result.run_id
    user_run_id: uuid.UUID | None = None

    if self.pipeline_run_repo and run_id:
        # Check for existing user run (resume case)
        existing_ur = await self.pipeline_run_repo.get_user_run_by_run_and_user(run_id, user_id)
        if existing_ur and existing_ur.status == "failed":
            user_run_id = existing_ur.id
            resume_from = existing_ur.failed_stage
            await self.pipeline_run_repo.update_user_run(
                user_run_id, status="matching", failed_stage=None, error_message=None
            )
            logger.info(f"Resuming user run {user_run_id} from {resume_from}")
        elif not existing_ur:
            ur = await self.pipeline_run_repo.create_user_run(run_id, user_id)
            user_run_id = ur.id
            resume_from = None
        else:
            user_run_id = existing_ur.id
            resume_from = None
```

**Step 3: Add checkpoints after Stage 2.5 and 2.7**

After historical matching (~line 418):
```python
    if self.pipeline_run_repo and user_run_id:
        # Serialize historical_matches: convert UUIDs/datetimes
        hist_json = {}
        for idx, match in historical_matches.items():
            hist_json[str(idx)] = {
                k: (str(v) if isinstance(v, (uuid.UUID, datetime)) else v)
                for k, v in match.items()
            }
        await self.pipeline_run_repo.mark_user_stage_done(
            user_run_id, "stage2_5",
            status="matching",
            stage2_5_historical=hist_json,
        )
```

After prematch (~line 464):
```python
    if self.pipeline_run_repo and user_run_id:
        from dataclasses import asdict
        prematch_json = [asdict(r) for r in prematch_results] if prematch_results else None
        await self.pipeline_run_repo.mark_user_stage_done(
            user_run_id, "stage2_7",
            status="analyzing",
            stage2_7_prematch=prematch_json,
        )
```

**Step 4: Add checkpoint after Stage 3 and 4**

After saving opportunities (~line 678):
```python
    if self.pipeline_run_repo and user_run_id:
        await self.pipeline_run_repo.mark_user_stage_done(
            user_run_id, "stage3",
            status="reporting",
            opportunities_created=len(saved_opportunities),
        )
```

After saving report (~line 691), inject `run_id` into opportunity and report saves:
```python
    # Before create_many (in the opportunity_dicts loop):
    opp["run_id"] = run_id

    # Before report_repo.create:
    report_data["run_id"] = run_id
```

After report is saved:
```python
    if self.pipeline_run_repo and user_run_id:
        await self.pipeline_run_repo.update_user_run(
            user_run_id,
            status="completed",
            completed_at=datetime.now(timezone.utc),
        )
```

**Step 5: Wrap stages in try/except**

```python
    try:
        # Stage 2.5 + 2.7 code
    except Exception as e:
        if self.pipeline_run_repo and user_run_id:
            await self.pipeline_run_repo.mark_user_failed(user_run_id, "matching", str(e))
        raise

    try:
        # Stage 3 code
    except Exception as e:
        if self.pipeline_run_repo and user_run_id:
            await self.pipeline_run_repo.mark_user_failed(user_run_id, "analyzing", str(e))
        raise

    try:
        # Stage 4 code
    except Exception as e:
        if self.pipeline_run_repo and user_run_id:
            await self.pipeline_run_repo.mark_user_failed(user_run_id, "reporting", str(e))
        raise
```

**Step 6: Add user-stage resume logic**

After the resume detection, before Stage 2.5:

```python
    if resume_from and resume_from in ("analyzing", "reporting"):
        # Load cached 2.5 + 2.7 results
        cached_ur = await self.pipeline_run_repo.get_user_run(user_run_id)
        if cached_ur.stage2_5_historical:
            historical_matches = {
                int(k): v for k, v in cached_ur.stage2_5_historical.items()
            }
        if cached_ur.stage2_7_prematch:
            from app.analyzers.stage2_7_prematch import PreMatchResult
            prematch_results = [PreMatchResult(**d) for d in cached_ur.stage2_7_prematch]
        logger.info(f"Loaded cached stage 2.5/2.7 results for user {user_id}")

    if resume_from == "reporting":
        # Skip stage 3, go straight to report
        # Load existing opportunities for this run
        # ... (query opportunities WHERE run_id = run_id AND user_id = user_id)
        pass
```

**Step 7: Commit**

```bash
git add backend/src/app/services/pipeline.py
git commit -m "feat: wire run_id into per-user pipeline stages with checkpoints and resume"
```

---

### Task 8: Add Resume API Endpoint

**Files:**
- Modify: `backend/src/app/api/v1/analyze.py`

**Step 1: Add a resume parameter to the SSE endpoint**

The existing `/analyze/stream` endpoint currently always starts a fresh run. Add support for a `run_id` query parameter:

```python
@router.get("/stream")
async def analyze_stream(
    request: Request,
    ticket: str = Query(...),
    run_id: str | None = Query(None),  # Optional: resume a failed run
):
```

When `run_id` is provided, pass it through to the pipeline:

```python
    resume_run_id = uuid.UUID(run_id) if run_id else None
    # Pass to run_pipeline_for_user or run_shared_stages
```

**Step 2: Add a GET endpoint for run status**

```python
@router.get("/runs/latest")
async def get_latest_run(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
):
    """Get the latest pipeline run and its status."""
    repo = PipelineRunRepo(session)
    run = await repo.get_latest_run()
    if not run:
        return {"run": None}

    user_run = await repo.get_user_run_by_run_and_user(run.id, user_id)

    return {
        "run": {
            "id": str(run.id),
            "status": run.status,
            "failed_stage": run.failed_stage,
            "error_message": run.error_message,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "posts_collected": run.posts_collected,
            "posts_filtered": run.posts_filtered,
            "clusters_formed": run.clusters_formed,
        },
        "user_run": {
            "id": str(user_run.id),
            "status": user_run.status,
            "failed_stage": user_run.failed_stage,
            "error_message": user_run.error_message,
            "opportunities_created": user_run.opportunities_created,
        } if user_run else None,
    }
```

**Step 3: Commit**

```bash
git add backend/src/app/api/v1/analyze.py
git commit -m "feat: add resume support and run status endpoint to analyze API"
```

---

### Task 9: Integration Test

**Files:**
- Create: `backend/tests/services/test_pipeline_run_tracking.py`

**Step 1: Write integration test**

```python
# backend/tests/services/test_pipeline_run_tracking.py
import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.services.pipeline import AnalysisPipeline, SharedPipelineResult
from app.repos.pipeline_run_repo import PipelineRunRepo


@pytest.mark.asyncio
async def test_shared_stages_create_run(db_session):
    """Verify run_shared_stages creates a PipelineRun and returns run_id."""
    repo = PipelineRunRepo(db_session)
    # Setup pipeline with mocked collectors that return empty
    pipeline = AnalysisPipeline(
        collectors={},
        rough_filter=AsyncMock(),
        clusterer=AsyncMock(),
        deep_analyzer=AsyncMock(),
        report_generator=AsyncMock(),
        raw_post_repo=AsyncMock(),
        opportunity_repo=AsyncMock(),
        report_repo=AsyncMock(),
        source_repo=AsyncMock(list_all_active_sources=AsyncMock(return_value=[])),
        preference_repo=AsyncMock(),
        pipeline_run_repo=repo,
    )
    result = await pipeline.run_shared_stages()
    # Even with no sources, a run should be created
    latest = await repo.get_latest_run()
    assert latest is not None


@pytest.mark.asyncio
async def test_failed_stage_marked(db_session):
    """Verify failed stage is recorded on PipelineRun."""
    repo = PipelineRunRepo(db_session)
    run = await repo.create_run()
    await repo.mark_failed(run.id, "filtering", "LLM rate limited")

    loaded = await repo.get_run(run.id)
    assert loaded.status == "failed"
    assert loaded.failed_stage == "filtering"
    assert "rate limited" in loaded.error_message
```

**Step 2: Run tests**

```bash
cd backend
python -m pytest tests/services/test_pipeline_run_tracking.py -v
```

**Step 3: Commit**

```bash
git add backend/tests/services/test_pipeline_run_tracking.py
git commit -m "test: add pipeline run tracking integration tests"
```

---

## Summary of Changes

| Change | Files |
|---|---|
| New model: `PipelineRun` + `PipelineUserRun` | `models/pipeline_run.py`, `models/__init__.py`, `alembic/env.py` |
| Schema: `raw_posts` +4 fields, `opportunities` +1, `daily_reports` +1 | `models/raw_post.py`, `models/opportunity.py`, `models/daily_report.py` |
| Alembic migration | `alembic/versions/<auto>.py` |
| New repo: `PipelineRunRepo` | `repos/pipeline_run_repo.py` |
| Repo extension: `RawPostRepo` +3 methods | `repos/raw_post_repo.py` |
| Pipeline: run tracking + checkpoints + resume | `services/pipeline.py` |
| Factory: inject new repo | `services/pipeline_factory.py` |
| API: resume param + status endpoint | `api/v1/analyze.py` |
| Tests | `tests/repos/test_pipeline_run_repo.py`, `tests/services/test_pipeline_run_tracking.py` |
