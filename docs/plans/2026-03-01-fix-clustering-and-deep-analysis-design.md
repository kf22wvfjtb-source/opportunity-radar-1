# Fix Clustering & Deep Analysis Pipeline

**Date**: 2026-03-01
**Problem**: Clustering silently fails on large batches (73 posts → 73 clusters), and deep analysis is extremely slow (60+ min) due to excessive LLM calls.
**Target**: Pipeline completes in ~2-3 minutes for 150+ posts.

## Root Causes

1. **Clustering**: All posts sent in one prompt → prompt too long for DeepSeek → JSON parse failure → silent fallback to 1:1 mapping
2. **Deep Analysis**: 73 clusters × individual standard-model LLM calls × rate limiting = 60+ minutes

## Solution: Two-Part Fix

### Part 1: Batched Clustering + Merge

**File**: `backend/src/app/analyzers/stage2_cluster.py`

1. Split filtered posts into batches of ≤20
2. Each batch clustered independently via LLM (concurrent, semaphore=3)
3. Collect all intermediate clusters
4. LLM merge pass: send only titles+summaries, merge semantically similar clusters
5. If batch fails: that batch falls back to 1:1 (others unaffected)
6. If merge fails: use unmerged clusters (still much better than 73)
7. Add `logger.warning()` on all fallback paths

### Part 2: Fast Scoring + Top-N Deep Analysis

**File**: `backend/src/app/analyzers/stage3_deep_analysis.py`

1. All clusters scored by fast model (short prompt, concurrent=10, <1s each)
2. Sort by quick_score, take top MAX_DEEP_ANALYZE=25
3. Only top clusters get full standard-model deep analysis
4. Skipped clusters get skeleton opportunity (title + quick_score only)

### What Doesn't Change

- `pipeline.py` — progress callback interface unchanged
- `analyze.py` — SSE endpoint unchanged
- `stage1_filter.py` — working correctly
- `stage4_report.py` — working correctly

## Expected Performance

| Metric | Before | After |
|--------|--------|-------|
| Clusters produced | 73 (broken fallback) | ~12-20 (real clusters) |
| Deep analysis LLM calls | 73 × standard | ~15 × fast + ~15 × standard |
| Total time | 60+ min | ~2-3 min |
| Clustering failure rate | ~100% | ~5% |
