# Nightly Pipeline Reliability Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Guarantee the nightly pipeline completes and delivers reports by morning, every night.

**Architecture:** Add layered timeouts (per-stage + total), error classification for smart retry, singleton lock to prevent ghost runs, and correct mark_failed on timeout cancellation. All timeout values configurable.

**Tech Stack:** Python asyncio.timeout (3.11+), SQLAlchemy async, Alembic migrations, pytest

---

### Task 1: Add `error_class` column to PipelineRun + config fields

**Files:**
- Modify: `backend/src/app/models/pipeline_run.py:20-21`
- Modify: `backend/src/app/config.py:100-109`
- Create: Alembic migration via `alembic revision --autogenerate`

**Step 1: Add `error_class` field to PipelineRun model**

In `backend/src/app/models/pipeline_run.py`, add after `error_message` (line 21):

```python
error_class: Mapped[str | None] = mapped_column(
    String(20), nullable=True
)  # transient / recoverable / permanent
```

**Step 2: Add timeout config fields**

In `backend/src/app/config.py`, replace lines 100-109 with:

```python
# Nightly pipeline
nightly_pipeline_hour: int = 3          # Beijing time
nightly_pipeline_minute: int = 0
nightly_pipeline_timezone: str = "Asia/Shanghai"
nightly_fan_out_concurrency: int = 5
nightly_max_retries: int = 3
nightly_retry_interval_minutes: int = 10
nightly_dormant_days: int = 7           # skip users inactive for this many days
nightly_stale_timeout_minutes: int = 40 # mark stuck runs as failed after this
nightly_email_hour: int = 7             # hour to send report emails (Beijing time)

# Per-stage timeouts (minutes) — generous to survive rate limiting
stage_timeout_collecting: int = 30
stage_timeout_filtering: int = 30
stage_timeout_clustering: int = 30
stage_timeout_evidence: int = 30
stage_timeout_research: int = 30
stage_timeout_per_user: int = 45
nightly_pipeline_timeout_minutes: int = 240  # 4h total budget
```

**Step 3: Generate Alembic migration**

Run: `cd backend && alembic revision --autogenerate -m "add error_class to pipeline_runs"`

Verify migration has `add_column('pipeline_runs', sa.Column('error_class', sa.String(20), nullable=True))`.

**Step 4: Apply migration**

Run: `cd backend && alembic upgrade head`

**Step 5: Commit**

```bash
git add backend/src/app/models/pipeline_run.py backend/src/app/config.py backend/alembic/versions/
git commit -m "feat: add error_class column and stage timeout config"
```

---

### Task 2: Update `pipeline_run_repo.py` — error classification + new queries

**Files:**
- Modify: `backend/src/app/repos/pipeline_run_repo.py`
- Test: `backend/tests/repos/test_pipeline_run_repo.py`

**Step 1: Write failing tests**

Create `backend/tests/repos/test_pipeline_run_repo.py`:

```python
import pytest
import uuid
from datetime import datetime, timezone, timedelta
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.pipeline_run import PipelineRun
from app.repos.pipeline_run_repo import PipelineRunRepo


@pytest.fixture
async def repo(db_session: AsyncSession) -> PipelineRunRepo:
    return PipelineRunRepo(db_session)


@pytest.mark.asyncio
async def test_mark_failed_with_error_class(repo: PipelineRunRepo):
    run = await repo.create_run()
    await repo.mark_failed(run.id, "filtering", "LLM 400 error", error_class="recoverable")
    updated = await repo.get_run(run.id)
    assert updated.status == "failed"
    assert updated.error_class == "recoverable"


@pytest.mark.asyncio
async def test_mark_failed_default_error_class(repo: PipelineRunRepo):
    run = await repo.create_run()
    await repo.mark_failed(run.id, "filtering", "timeout")
    updated = await repo.get_run(run.id)
    assert updated.error_class == "transient"  # default


@pytest.mark.asyncio
async def test_get_today_running_run(repo: PipelineRunRepo):
    run = await repo.create_run()
    found = await repo.get_today_running_run()
    assert found is not None
    assert found.id == run.id


@pytest.mark.asyncio
async def test_get_today_running_run_none_when_completed(repo: PipelineRunRepo):
    run = await repo.create_run()
    await repo.update_run(run.id, status="completed", completed_at=datetime.now(timezone.utc))
    found = await repo.get_today_running_run()
    assert found is None


@pytest.mark.asyncio
async def test_mark_running_as_failed(repo: PipelineRunRepo):
    run = await repo.create_run()
    # Simulate: collection done, stage1 done, currently clustering
    await repo.mark_stage_done(run.id, "collection", status="filtering")
    await repo.mark_stage_done(run.id, "stage1", status="clustering")

    result = await repo.mark_running_as_failed("Pipeline timed out")
    assert result == run.id

    updated = await repo.get_run(run.id)
    assert updated.status == "failed"
    assert updated.failed_stage == "clustering"  # inferred from timestamps
    assert updated.error_class == "transient"


@pytest.mark.asyncio
async def test_get_run_error_class(repo: PipelineRunRepo):
    run = await repo.create_run()
    await repo.mark_failed(run.id, "filtering", "bad format", error_class="recoverable")
    ec = await repo.get_run_error_class(run.id)
    assert ec == "recoverable"
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/repos/test_pipeline_run_repo.py -v`
Expected: FAIL (new methods/params don't exist yet)

**Step 3: Implement the changes**

In `backend/src/app/repos/pipeline_run_repo.py`:

a) Update `mark_failed` to accept `error_class` with default `"transient"`:

```python
async def mark_failed(
    self, run_id: uuid.UUID, stage: str, error: str,
    error_class: str = "transient",
) -> None:
    await self.update_run(
        run_id,
        status="failed",
        failed_stage=stage,
        error_message=error[:2000] if error else None,
        error_class=error_class,
    )
```

b) Add `get_today_running_run`:

```python
async def get_today_running_run(self) -> PipelineRun | None:
    """Find today's pipeline run that is still in a non-terminal state."""
    today_start = datetime.combine(
        datetime.now(timezone.utc).date(), datetime.min.time()
    ).replace(tzinfo=timezone.utc)
    stmt = (
        select(PipelineRun)
        .where(
            PipelineRun.status.not_in(self._TERMINAL_STATUSES),
            PipelineRun.started_at >= today_start,
        )
        .order_by(PipelineRun.started_at.desc())
        .limit(1)
    )
    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()
```

c) Add `mark_running_as_failed` — finds running run, infers failed_stage from timestamps:

```python
async def mark_running_as_failed(
    self, error: str, error_class: str = "transient",
) -> uuid.UUID | None:
    """Find the latest running PipelineRun, infer its failed_stage, mark as failed.

    Returns the run_id if found, None otherwise.
    """
    run = await self.get_today_running_run()
    if not run:
        return None

    # Infer failed_stage from which stage timestamps are set
    # Order: collection → stage1 → stage2 → evidence → research
    stage_sequence = [
        ("collection_done_at", "collecting"),
        ("stage1_done_at", "filtering"),
        ("stage2_done_at", "clustering"),
        ("evidence_done_at", "researching"),
        ("research_done_at", "researching"),
    ]
    failed_stage = "collecting"  # default: failed before anything completed
    for ts_field, next_stage in stage_sequence:
        if getattr(run, ts_field, None) is not None:
            failed_stage = next_stage
    # If all shared timestamps are set, the failure is in per-user fan-out
    if run.research_done_at is not None:
        failed_stage = "analyzing"

    now = datetime.now(timezone.utc)
    await self.update_run(
        run.id,
        status="failed",
        failed_stage=failed_stage,
        error_message=error[:2000] if error else None,
        error_class=error_class,
        completed_at=now,
    )
    return run.id
```

d) Add `get_run_error_class`:

```python
async def get_run_error_class(self, run_id: uuid.UUID) -> str | None:
    stmt = select(PipelineRun.error_class).where(PipelineRun.id == run_id)
    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/repos/test_pipeline_run_repo.py -v`
Expected: ALL PASS

**Step 5: Commit**

```bash
git add backend/src/app/repos/pipeline_run_repo.py backend/tests/repos/test_pipeline_run_repo.py
git commit -m "feat: add error classification and singleton query to pipeline_run_repo"
```

---

### Task 3: Add per-stage timeouts to `pipeline.py`

**Files:**
- Modify: `backend/src/app/services/pipeline.py:245-657` (run_shared_stages)
- Modify: `backend/src/app/services/pipeline.py:659+` (run_for_user)

**Step 1: Add stage timeout wrapper**

At the top of `pipeline.py`, add a helper context manager (after the existing imports):

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def stage_timeout(timeout_minutes: int, stage_name: str, run_id, pipeline_run_repo):
    """Wrap a pipeline stage with a timeout. On timeout, mark_failed and re-raise."""
    try:
        async with asyncio.timeout(timeout_minutes * 60):
            yield
    except TimeoutError:
        if pipeline_run_repo and run_id:
            await pipeline_run_repo.mark_failed(
                run_id, stage_name,
                f"Stage '{stage_name}' timed out after {timeout_minutes} minutes",
                error_class="transient",
            )
        raise
```

**Step 2: Wrap each stage in run_shared_stages**

Wrap the collection block (currently lines 343-438). The pattern for each stage:

```python
# Collection stage — replace existing try/except block
async with stage_timeout(
    settings.stage_timeout_collecting, "collecting",
    run_id, self.pipeline_run_repo,
):
    results = await asyncio.gather(...)
    # ... existing collection logic ...
    # Remove the inner `except Exception` that calls mark_failed
    # (stage_timeout handles it)
```

Apply the same pattern to:
- **Filtering** (lines 486-493): wrap `self.rough_filter.filter_batch(...)` call with `stage_timeout(settings.stage_timeout_filtering, "filtering", ...)`
- **Clustering** (lines 534-541): wrap `self.clusterer.cluster(...)` with `stage_timeout(settings.stage_timeout_clustering, "clustering", ...)`
- **Evidence + Research** (lines 576-643): wrap the entire evidence+research block with `stage_timeout(settings.stage_timeout_research, "researching", ...)`

For each stage, **remove** the existing inner `except Exception` that calls `mark_failed` — `stage_timeout` now handles that uniformly. Keep the exception propagation (`raise`).

**Step 3: Wrap per-user stage in run_for_user / fan-out**

In `pipeline_factory.py:419-479` (`_process_user` function), wrap the inner `user_pipeline.run_for_user(...)` call:

```python
async def _process_user(user):
    async with semaphore:
        user_id = user.id
        try:
            user_pipeline = await create_pipeline()
            result = await asyncio.wait_for(
                user_pipeline.run_for_user(user_id, shared_result),
                timeout=settings.stage_timeout_per_user * 60,
            )
            # ... existing success handling ...
        except asyncio.TimeoutError:
            logger.error(f"Nightly pipeline: user {user_id} timed out after {settings.stage_timeout_per_user} min")
            # Mark user run as failed
            async with async_session() as db:
                run_repo = PipelineRunRepo(db)
                user_run = await run_repo.get_user_run_by_run_and_user(run_id, user_id)
                if user_run:
                    await run_repo.mark_user_failed(user_run.id, "timeout", f"Exceeded {settings.stage_timeout_per_user} min")
            await notifier.notify_report_failed(user_id=user_id, error="Analysis timed out")
            errors.append({"user_id": str(user_id), "error": "timeout"})
        except Exception as e:
            # ... existing error handling unchanged ...
```

**Step 4: Run existing tests**

Run: `cd backend && python -m pytest tests/ -v -x --timeout=120`
Expected: ALL PASS (existing behavior unchanged — timeouts are generous enough to not trigger)

**Step 5: Commit**

```bash
git add backend/src/app/services/pipeline.py backend/src/app/services/pipeline_factory.py
git commit -m "feat: add per-stage timeouts to pipeline stages"
```

---

### Task 4: Error classification in pipeline stages

**Files:**
- Modify: `backend/src/app/services/pipeline.py` (each stage's error handler)

**Step 1: Add error classifier helper**

At the top of `pipeline.py` (near the `stage_timeout` helper):

```python
def classify_error(e: Exception) -> str:
    """Classify an exception for retry decision-making.

    Returns: 'transient', 'recoverable', or 'permanent'.
    """
    error_str = str(e).lower()
    error_type = type(e).__name__

    # Transient: will likely succeed on retry
    if isinstance(e, (TimeoutError, asyncio.TimeoutError, ConnectionError, OSError)):
        return "transient"
    if any(code in error_str for code in ("429", "rate limit", "502", "503", "504")):
        return "transient"
    if "timeout" in error_str or "connection" in error_str:
        return "transient"

    # Recoverable: might succeed with different provider/config
    if "400" in error_str or "response_format" in error_str:
        return "recoverable"
    if "401" in error_str or "403" in error_str or "unauthorized" in error_str:
        return "recoverable"

    # Permanent: code bug or schema issue
    if error_type in ("TypeError", "KeyError", "ValueError", "AttributeError"):
        return "permanent"

    # Default to transient (safer — will retry)
    return "transient"
```

**Step 2: Update stage_timeout to use classify_error**

```python
@asynccontextmanager
async def stage_timeout(timeout_minutes: int, stage_name: str, run_id, pipeline_run_repo):
    try:
        async with asyncio.timeout(timeout_minutes * 60):
            yield
    except TimeoutError:
        if pipeline_run_repo and run_id:
            await pipeline_run_repo.mark_failed(
                run_id, stage_name,
                f"Stage '{stage_name}' timed out after {timeout_minutes} minutes",
                error_class="transient",
            )
        raise
    except Exception as e:
        error_class = classify_error(e)
        if pipeline_run_repo and run_id:
            await pipeline_run_repo.mark_failed(
                run_id, stage_name, str(e),
                error_class=error_class,
            )
        raise
```

Now `stage_timeout` is the **sole** error handler for each stage — it both times out and classifies errors. The individual `except Exception` blocks inside each stage can be removed entirely.

**Step 3: Write tests for classify_error**

In `backend/tests/services/test_error_classification.py`:

```python
from app.services.pipeline import classify_error


def test_timeout_is_transient():
    assert classify_error(TimeoutError("read timed out")) == "transient"


def test_rate_limit_is_transient():
    assert classify_error(Exception("Error 429: rate limit exceeded")) == "transient"


def test_connection_error_is_transient():
    assert classify_error(ConnectionError("refused")) == "transient"


def test_bad_request_is_recoverable():
    assert classify_error(Exception("Error code: 400 - response_format type is unavailable")) == "recoverable"


def test_auth_error_is_recoverable():
    assert classify_error(Exception("401 Unauthorized")) == "recoverable"


def test_type_error_is_permanent():
    assert classify_error(TypeError("unexpected keyword")) == "permanent"


def test_unknown_defaults_to_transient():
    assert classify_error(Exception("something weird")) == "transient"
```

**Step 4: Run tests**

Run: `cd backend && python -m pytest tests/services/test_error_classification.py -v`
Expected: ALL PASS

**Step 5: Commit**

```bash
git add backend/src/app/services/pipeline.py backend/tests/services/test_error_classification.py
git commit -m "feat: add error classification for smart retry decisions"
```

---

### Task 5: Singleton lock in `run_shared_stages`

**Files:**
- Modify: `backend/src/app/services/pipeline.py:114-144` (run_shared_stages entry)

**Step 1: Add PipelineAlreadyRunningError**

At the top of `pipeline.py`:

```python
class PipelineAlreadyRunningError(Exception):
    def __init__(self, run_id: uuid.UUID):
        self.run_id = run_id
        super().__init__(f"Pipeline run {run_id} is already in progress")
```

**Step 2: Add singleton check at run_shared_stages entry**

After the `run_id` / `resume_from` setup (around line 141), before `if not run_id and self.pipeline_run_repo:`, add:

```python
# Singleton check: prevent ghost runs from overlapping with active pipeline
if not run_id and self.pipeline_run_repo:
    existing_running = await self.pipeline_run_repo.get_today_running_run()
    if existing_running:
        raise PipelineAlreadyRunningError(existing_running.id)
```

This only blocks NEW runs (not resume). If `run_id` is provided (resume), the check is skipped.

**Step 3: Handle PipelineAlreadyRunningError in SSE endpoint**

In `backend/src/app/api/v1/analyze.py`, catch this error and return a friendly SSE event instead of crashing:

```python
from app.services.pipeline import PipelineAlreadyRunningError

# In the SSE stream handler, around the pipeline.run call:
except PipelineAlreadyRunningError as e:
    yield format_sse({"stage": "error", "detail": f"Pipeline already running (run_id={e.run_id})"})
    return
```

**Step 4: Run existing tests**

Run: `cd backend && python -m pytest tests/ -v -x --timeout=120`
Expected: ALL PASS

**Step 5: Commit**

```bash
git add backend/src/app/services/pipeline.py backend/src/app/api/v1/analyze.py
git commit -m "feat: add singleton lock to prevent ghost pipeline runs"
```

---

### Task 6: Scheduler timeout + smart retry

**Files:**
- Modify: `backend/src/app/services/scheduler.py:61-110` (_run_nightly_with_retry)

**Step 1: Write failing test**

Create `backend/tests/services/test_scheduler_retry.py`:

```python
import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
import uuid

from app.services.scheduler import _run_nightly_with_retry


@pytest.mark.asyncio
async def test_timeout_triggers_mark_running_as_failed():
    """When pipeline times out, scheduler should mark the running run as failed."""
    fake_run_id = uuid.uuid4()

    with patch("app.services.scheduler.run_nightly_pipeline") as mock_pipeline, \
         patch("app.services.scheduler._mark_running_run_as_failed", new_callable=AsyncMock, return_value=fake_run_id) as mock_mark, \
         patch("app.services.scheduler._alert_admin", new_callable=AsyncMock), \
         patch("app.services.scheduler.settings") as mock_settings:

        mock_settings.nightly_pipeline_timeout_minutes = 0.001  # instant timeout
        mock_settings.nightly_max_retries = 0
        mock_settings.nightly_retry_interval_minutes = 0

        # Pipeline hangs forever
        async def hang_forever(**kwargs):
            await asyncio.sleep(9999)
        mock_pipeline.side_effect = hang_forever

        result = await _run_nightly_with_retry(max_retries=0, retry_interval=0)
        assert result is None
        mock_mark.assert_called_once()


@pytest.mark.asyncio
async def test_permanent_error_skips_retry():
    """Permanent errors should alert admin and not retry."""
    with patch("app.services.scheduler.run_nightly_pipeline") as mock_pipeline, \
         patch("app.services.scheduler._get_latest_failed_run_id", new_callable=AsyncMock, return_value=uuid.uuid4()), \
         patch("app.services.scheduler._get_run_error_class", new_callable=AsyncMock, return_value="permanent"), \
         patch("app.services.scheduler._alert_admin", new_callable=AsyncMock) as mock_alert, \
         patch("app.services.scheduler.settings") as mock_settings:

        mock_settings.nightly_pipeline_timeout_minutes = 240
        mock_pipeline.side_effect = RuntimeError("TypeError in stage")

        result = await _run_nightly_with_retry(max_retries=3, retry_interval=0)
        assert result is None
        # Should have been called only once (no retries)
        assert mock_pipeline.call_count == 1
        mock_alert.assert_called_once()
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/services/test_scheduler_retry.py -v`
Expected: FAIL

**Step 3: Rewrite `_run_nightly_with_retry` in `scheduler.py`**

Replace lines 61-110:

```python
async def _run_nightly_with_retry(
    max_retries: int = settings.nightly_max_retries,
    retry_interval: int = settings.nightly_retry_interval_minutes,
) -> dict | None:
    """Run the nightly pipeline with retry logic.

    - Wraps pipeline in total timeout (nightly_pipeline_timeout_minutes).
    - On TimeoutError: marks running run as failed, preserves resume_run_id.
    - On permanent errors: alerts admin immediately, no retry.
    - On recoverable errors: retries with fallback provider hint.
    - On transient errors: normal retry after interval.
    """
    from app.services.pipeline_factory import run_nightly_pipeline

    total_attempts = 1 + max_retries
    resume_run_id = None
    last_error = None
    pipeline_timeout = settings.nightly_pipeline_timeout_minutes * 60

    for attempt in range(1, total_attempts + 1):
        try:
            logger.info(
                f"Nightly pipeline attempt {attempt}/{total_attempts}"
                + (f" (resuming run {resume_run_id})" if resume_run_id else "")
            )
            result = await asyncio.wait_for(
                run_nightly_pipeline(resume_run_id=resume_run_id),
                timeout=pipeline_timeout,
            )
            logger.info(f"Nightly pipeline completed on attempt {attempt}: {result}")
            return result

        except asyncio.TimeoutError:
            last_error = (
                f"Pipeline timed out after {settings.nightly_pipeline_timeout_minutes} minutes"
            )
            logger.error(
                f"Nightly pipeline attempt {attempt}/{total_attempts} timed out"
            )
            # CancelledError bypassed pipeline's mark_failed — do it from here
            resume_run_id = await _mark_running_run_as_failed(last_error)

            if attempt < total_attempts:
                logger.info(f"Retrying in {retry_interval} minutes...")
                await asyncio.sleep(retry_interval * 60)

        except Exception as e:
            last_error = str(e)
            logger.error(
                f"Nightly pipeline attempt {attempt}/{total_attempts} failed: {e}",
                exc_info=True,
            )

            resume_run_id = await _get_latest_failed_run_id()

            # Check error classification for smart retry
            error_class = await _get_run_error_class(resume_run_id)

            if error_class == "permanent":
                error_msg = (
                    f"Nightly pipeline permanent failure (no retry): {last_error}"
                )
                logger.error(error_msg)
                await _alert_admin(error_msg)
                return None

            if attempt < total_attempts:
                logger.info(f"Retrying in {retry_interval} minutes... (error_class={error_class})")
                await asyncio.sleep(retry_interval * 60)

    # All attempts exhausted
    error_msg = (
        f"Nightly pipeline failed after {total_attempts} attempts. "
        f"Last error: {last_error}"
    )
    logger.error(error_msg)
    await _alert_admin(error_msg)
    return None
```

**Step 4: Add new helpers to `scheduler.py`**

After `_get_latest_failed_run_id`:

```python
async def _mark_running_run_as_failed(error: str) -> uuid.UUID | None:
    """Find today's running PipelineRun and mark it as failed.

    Used when asyncio.wait_for cancels the pipeline coroutine,
    bypassing the pipeline's own mark_failed logic.
    """
    from app.models.database import async_session
    from app.repos.pipeline_run_repo import PipelineRunRepo

    try:
        async with async_session() as db:
            repo = PipelineRunRepo(db)
            run_id = await repo.mark_running_as_failed(error, error_class="transient")
            if run_id:
                logger.info(f"Marked running run {run_id} as failed for resume")
            return run_id
    except Exception:
        logger.debug("Could not mark running run as failed", exc_info=True)
    return None


async def _get_run_error_class(run_id: uuid.UUID | None) -> str | None:
    """Get the error_class of a failed pipeline run."""
    if not run_id:
        return None

    from app.models.database import async_session
    from app.repos.pipeline_run_repo import PipelineRunRepo

    try:
        async with async_session() as db:
            repo = PipelineRunRepo(db)
            return await repo.get_run_error_class(run_id)
    except Exception:
        logger.debug("Could not fetch error class", exc_info=True)
    return None
```

**Step 5: Add `import uuid` to scheduler.py** (if not already present)

**Step 6: Run tests**

Run: `cd backend && python -m pytest tests/services/test_scheduler_retry.py -v`
Expected: ALL PASS

**Step 7: Run full test suite**

Run: `cd backend && python -m pytest tests/ -v -x --timeout=120`
Expected: ALL PASS

**Step 8: Commit**

```bash
git add backend/src/app/services/scheduler.py backend/tests/services/test_scheduler_retry.py
git commit -m "feat: add total pipeline timeout and smart retry to scheduler"
```

---

### Task 7: Integration test — full timeout + retry flow

**Files:**
- Create: `backend/tests/services/test_pipeline_reliability.py`

**Step 1: Write integration test**

```python
"""Integration tests for pipeline reliability features."""
import pytest
import asyncio
import uuid
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, timezone

from app.services.pipeline import classify_error, PipelineAlreadyRunningError


class TestClassifyError:
    def test_timeout_errors(self):
        assert classify_error(TimeoutError()) == "transient"
        assert classify_error(asyncio.TimeoutError()) == "transient"

    def test_rate_limit(self):
        assert classify_error(Exception("429 Too Many Requests")) == "transient"

    def test_server_errors(self):
        assert classify_error(Exception("502 Bad Gateway")) == "transient"
        assert classify_error(Exception("503 Service Unavailable")) == "transient"

    def test_bad_request_recoverable(self):
        e = Exception("Error code: 400 - {'error': {'message': 'This response_format type is unavailable'}}")
        assert classify_error(e) == "recoverable"

    def test_auth_recoverable(self):
        assert classify_error(Exception("401 Unauthorized")) == "recoverable"

    def test_code_bugs_permanent(self):
        assert classify_error(TypeError("unexpected keyword")) == "permanent"
        assert classify_error(KeyError("missing_key")) == "permanent"

    def test_unknown_defaults_transient(self):
        assert classify_error(Exception("unknown error")) == "transient"


class TestPipelineAlreadyRunningError:
    def test_error_carries_run_id(self):
        run_id = uuid.uuid4()
        err = PipelineAlreadyRunningError(run_id)
        assert err.run_id == run_id
        assert str(run_id) in str(err)
```

**Step 2: Run tests**

Run: `cd backend && python -m pytest tests/services/test_pipeline_reliability.py -v`
Expected: ALL PASS

**Step 3: Commit**

```bash
git add backend/tests/services/test_pipeline_reliability.py
git commit -m "test: add integration tests for pipeline reliability features"
```

---

### Task 8: Clean up stale runs in database

**Files:** None (one-time maintenance script run)

**Step 1: Clean up the 18 stuck runs and 132 timeout failures**

Run a one-time cleanup to mark all stuck runs as failed (so the stale data doesn't confuse future runs):

```bash
cd backend && source .venv/bin/activate && python -c "
import asyncio
from app.models.database import async_session
from app.repos.pipeline_run_repo import PipelineRunRepo

async def cleanup():
    async with async_session() as db:
        repo = PipelineRunRepo(db)
        cleaned = await repo.mark_stale_runs_failed(timeout_minutes=0)
        print(f'Cleaned up {cleaned} stale run(s)')

asyncio.run(cleanup())
"
```

**Step 2: Verify no stuck runs remain**

Run same query from diagnostics to verify all runs are in terminal state.

No commit needed (database-only operation).

---

## Summary

| Task | What | Risk |
|------|------|------|
| 1 | DB migration + config | Low — additive only |
| 2 | Repo methods (error_class, singleton query, mark_running) | Low — new methods, no existing changes |
| 3 | Per-stage timeouts in pipeline.py | Medium — refactors error handling pattern |
| 4 | Error classification | Low — pure function + integration with stage_timeout |
| 5 | Singleton lock | Low — entry check only, no logic change |
| 6 | Scheduler timeout + smart retry | Medium — rewrites retry loop |
| 7 | Integration tests | Low — test-only |
| 8 | DB cleanup | Low — one-time maintenance |

**Estimated total:** Tasks 1-7 are implementation; Task 8 is maintenance. All tests should pass after each task.
