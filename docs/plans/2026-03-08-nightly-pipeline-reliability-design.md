# Nightly Pipeline Reliability Design

**Date:** 2026-03-08
**Status:** Approved
**Goal:** Guarantee that the nightly pipeline collects data, runs all stages, and delivers reports by morning — every night.

## Problem Statement

Current nightly pipeline has an 18% success rate (36/194 runs). Root causes:

1. **No runtime watchdog**: If `run_nightly_pipeline()` hangs (e.g., LLM call freeze), the scheduler is blocked indefinitely. Retry logic never executes. No admin alert is sent. Users see no report.
2. **Ghost run accumulation**: Each frontend SSE connection creates a new PipelineRun. Abandoned runs sit in "running" state until the 40-minute stale cleanup marks them as failed — contributing 132 timeout failures in the database.
3. **No error classification**: A permanent 400 error (e.g., `response_format` unsupported) triggers the same retry logic as a transient 429. All retries fail the same way.
4. **Resume breaks on timeout**: When `asyncio.wait_for` cancels a coroutine, `CancelledError` (BaseException) bypasses `except Exception` blocks, so `mark_failed()` is never called. The PipelineRun stays "running", resume_run_id is lost, and the next attempt starts from scratch.

## Data-Driven Analysis

### Successful Run Stage Durations (36 completed runs)

| Stage | P50 | P90 | Max |
|-------|-----|-----|-----|
| Collection | 2.0 min | 2.0 min | 2.0 min |
| Stage 1 Filter | 1.6 min | 1.8 min | 2.7 min |
| Stage 2 Cluster | 2.0 min | 3.0 min | 5.0 min |
| Evidence Extraction | 3.7 min | 4.0 min | 5.6 min |
| Market Research | 4.0 min | 4.6 min | 4.7 min |
| Per-user (Stage 3+4) | 10.4 min | 16.3 min | 20.0 min |
| Total (shared) | 9.7 min | 13.9 min | 16.2 min |

**Survivorship bias warning:** These durations only reflect runs that completed successfully. Runs that hit rate limiting or LLM throttling timed out at 40 minutes and never entered the "completed" pool. Actual tail latencies under adverse conditions are significantly higher.

### Failure Breakdown (140 failed runs)

| Failed Stage | Count | Top Error |
|-------------|-------|-----------|
| timeout | 132 | "Exceeded 40 minute timeout" (93), "Stale run" (23), "Exceeded 5 minute timeout" (16) |
| filtering | 4 | `response_format type is unavailable` (LLM 400 error) |
| collection | 2 | Network/API errors |
| research | 2 | LLM errors |

### Infrastructure Context

- 38 active users, fan-out concurrency = 5 → ~8 batches × ~15 min = ~80 min per-user phase
- Nightly run at 03:00 Beijing time, email delivery at 07:00 → 4-hour window available
- Collectors have per-source 120s timeout; LLM calls have 120s client timeout + 3 retries + fallback provider

## Design

### 1. Layered Timeout System

**Principle: It's nighttime — finishing matters more than speed. Timeouts prevent hangs, not slowness.**

```
_run_nightly_with_retry()
├── asyncio.wait_for(run_nightly_pipeline(), timeout=240min)
│   ├── run_shared_stages()
│   │   ├── Collection      asyncio.timeout(30 min)
│   │   ├── Stage 1 Filter  asyncio.timeout(30 min)
│   │   ├── Stage 2 Cluster asyncio.timeout(30 min)
│   │   ├── Evidence        asyncio.timeout(30 min)
│   │   └── Research        asyncio.timeout(30 min)
│   └── fan-out per-user (concurrency=5)
│       └── Per user        asyncio.timeout(45 min)
└── retry on failure (up to 3 retries, 10 min interval)
```

**Timeout values rationale:**
- Per-stage 30 min: Generous enough to survive rate limiting, provider retries, and fallback switches. Only triggers on true hangs.
- Per-user 45 min: Max observed is 20 min; 45 min accommodates LLM provider degradation.
- Total 240 min (4h): 03:00 start → 07:00 latest completion → email delivery on time.

**Timeout behavior:**
- Stage timeout → `mark_failed(run_id, stage_name, error, error_class="transient")` → exception propagates to scheduler
- Pipeline total timeout → scheduler catches `TimeoutError` → calls `_mark_running_run_as_failed()` → passes `resume_run_id` to next retry
- Per-user timeout → marks that user's run as failed → does NOT affect other users

### 2. Singleton Lock (Ghost Run Prevention)

**Problem:** Frontend SSE connections create duplicate PipelineRun records. 18 currently stuck runs with `posts=0`.

**Solution:** At `run_shared_stages()` entry, check for existing "running" shared run from today:

```python
existing = await self.pipeline_run_repo.get_today_running_run()
if existing:
    raise PipelineAlreadyRunningError(run_id=existing.id)
```

- Scheduler is the sole nightly caller — unaffected
- Frontend SSE-triggered runs that conflict with a nightly run get a clear error instead of creating orphans
- If the user manually triggers from frontend while nightly is idle, it proceeds normally

### 3. Error Classification + Smart Retry

**Current problem:** 400 error (`response_format` unsupported) triggers 3 retries × 10 min = 30 min of wasted waiting.

**Error taxonomy:**

| Class | Examples | Retry Behavior |
|-------|----------|---------------|
| **Transient** | Timeout, 429 Rate Limit, 500/502/503 | Normal retry with interval |
| **Recoverable** | 400 response_format, 401/403 auth | Retry with fallback provider forced |
| **Permanent** | TypeError, KeyError, schema errors | No retry — alert admin immediately |

**Implementation:**
- Pipeline stages classify errors when calling `mark_failed()`
- Scheduler reads `error_class` from the failed run before deciding retry strategy
- On "recoverable": set a flag so next attempt forces fallback provider from the start
- On "permanent": skip all retries, alert admin immediately

### 4. Scheduler Timeout + Correct mark_failed on Cancel

**The critical fix.** Current `await run_nightly_pipeline()` has no timeout — a hung pipeline blocks the scheduler indefinitely.

```python
async def _run_nightly_with_retry(...):
    for attempt in range(1, total_attempts + 1):
        try:
            result = await asyncio.wait_for(
                run_nightly_pipeline(resume_run_id=resume_run_id),
                timeout=settings.nightly_pipeline_timeout_minutes * 60,
            )
            return result
        except asyncio.TimeoutError:
            # CancelledError killed the coroutine; run is still "running" in DB
            resume_run_id = await _mark_running_run_as_failed(
                error="Pipeline timed out after total timeout",
                error_class="transient",
            )
            if attempt < total_attempts:
                await asyncio.sleep(retry_interval * 60)
        except Exception as e:
            # Normal failure path — run already marked failed by pipeline
            resume_run_id = await _get_latest_failed_run_id()
            error_class = await _get_run_error_class(resume_run_id)
            if error_class == "permanent":
                await _alert_admin(str(e))
                return None
            if attempt < total_attempts:
                await asyncio.sleep(retry_interval * 60)
```

**New helper `_mark_running_run_as_failed()`:**
1. Find today's PipelineRun with `status="running"` (most recent)
2. Determine `failed_stage` by checking which stage timestamps are set (last completed stage's successor)
3. Mark as `failed` with error message and error class
4. Return `run_id` for resume

### 5. Collection Result Caching on Resume

**Problem:** When `resume_run_id` is lost (e.g., after TimeoutError), the next attempt re-collects all data.

**Solution:** The existing `raw_posts` table with `stage1_run_id` field already serves as a cache. Ensure resume logic checks:

```python
# At collection stage start
if resume_from and resume_from != "collecting":
    # Skip collection — data already in raw_posts table
    all_collected = await self.raw_post_repo.get_posts_for_run(run_id)
```

This is mostly already implemented in the resume path. The fix ensures it works even when the run was force-marked as failed by the scheduler (not by the pipeline itself).

### 6. New Configuration

```python
# config.py — new fields
stage_timeout_collecting: int = 30        # minutes
stage_timeout_filtering: int = 30
stage_timeout_clustering: int = 30
stage_timeout_evidence: int = 30
stage_timeout_research: int = 30
stage_timeout_per_user: int = 45
nightly_pipeline_timeout_minutes: int = 240  # 4 hours total
```

## Files Changed

| File | Changes |
|------|---------|
| `config.py` | Add 7 timeout config fields |
| `pipeline.py` | Wrap each stage in `asyncio.timeout()`, classify errors on `mark_failed` |
| `pipeline_factory.py` | Singleton check at run start, `_mark_running_run_as_failed()` helper |
| `scheduler.py` | `asyncio.wait_for` wrapper, TimeoutError handling, error classification routing |
| `pipeline_run_repo.py` | Add `get_today_running_run()`, `mark_running_as_failed()`, `error_class` field support |
| `models/pipeline_run.py` | Add `error_class` column to PipelineRun |

**Not changed:** Collectors, LLM providers, frontend, analyzers.

## Success Criteria

1. Nightly pipeline at 03:00 Beijing time completes (or exhausts retries) before 07:00 email delivery
2. No PipelineRun stays in "running" state for more than 240 minutes under any condition
3. LLM 400 errors trigger fallback provider on retry instead of repeating the same failing call
4. Ghost runs are prevented — only one shared pipeline run active at a time
5. Admin receives alert within 10 minutes of permanent failure (not after 30+ min of wasted retries)
