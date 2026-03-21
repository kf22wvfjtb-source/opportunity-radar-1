# Lobsters Collector Optimization Design

**Date**: 2026-03-05
**Status**: Approved

## Problem Statement

Live testing of the Lobsters collector revealed three critical issues:

1. **Comments extraction completely broken**: List endpoints (`/hottest.json`, `/t/ask.json`) do not include a `comments` field. The collector attempts `story.get("comments", [])` which always returns `[]`. All 99 posts have 0 extracted comments, depriving Stage 1 LLM of discussion context.

2. **Ask source timeliness**: 23/24 Ask posts are >72h old (oldest: 1250h / 52 days). The `ask` tag only produces ~3 posts/week on Lobsters. No age filtering exists.

3. **Ask pagination ineffective**: Seed config sets `hot_limit=50` but `pages=1` (default), so only 25 posts are returned. The `hot_limit` only slices — it doesn't trigger additional page fetches.

## Design

### 1. Full Detail Fetching for Comments

For **both** Hottest and Ask sources, fetch the detail endpoint `/s/{short_id}.json` for every post. The detail endpoint returns inline comments (unlike the list endpoint).

**Implementation**:
- New method `_fetch_detail(client, short_id) -> dict | None` — fetches `/s/{short_id}.json`
- Concurrency: `asyncio.Semaphore(5)` to limit parallel requests
- Rate limiting: 0.3s delay between batches (community courtesy)
- Error handling: individual detail fetch failures return `None`, post falls back to list-only data (no comments)

**Why full fetch (not threshold-based)**:
- Lobsters detail endpoint is fast (~200ms per request)
- 75 posts with Semaphore(5) ≈ 20s total — acceptable for a pipeline that runs daily
- Even posts with 1-2 comments may contain valuable signals
- Detail endpoint also provides richer `submitter_user` data

**Expected volume**:
- Hottest: 75 detail requests → ~44 posts with 3+ comments extracted
- Ask: ~25 detail requests → ~24 posts with rich discussion threads

### 2. Timeliness Filtering

Add `max_age_hours` config support to filter old posts:

- **Hottest**: No limit (natural timeliness is good — 97% within 72h)
- **Ask**: `max_age_hours: 336` (14 days) — captures ~6 posts per cycle instead of 52-day-old content

Implementation: check `created_at` timestamp against `now - max_age_hours * 3600`, skip posts that exceed the threshold. Applied after fetching list data, before detail fetching (to avoid wasting requests on old posts).

### 3. Ask Pagination Fix

Set Ask source to `pages: 2` to actually fetch up to 50 posts before age filtering. With 14-day window, effective yield is ~6 posts, but the extra page ensures we don't miss any within the window.

### 4. Updated Seed Config

```python
LOBSTERS_SOURCES = [
    {
        "platform": "lobsters",
        "name": "Lobsters Hottest",
        "identifier": "hottest",
        "tier": 1,
        "config": {"hot_limit": 75, "pages": 3},
    },
    {
        "platform": "lobsters",
        "name": "Lobsters Ask",
        "identifier": "ask",
        "tier": 1,
        "config": {"hot_limit": 50, "pages": 2, "max_age_hours": 336},
    },
]
```

### 5. Collector Code Changes

File: `backend/src/app/collectors/lobsters_collector.py`

#### New method: `_fetch_detail`
```python
async def _fetch_detail(
    self, client: httpx.AsyncClient, short_id: str
) -> dict | None:
    """Fetch story detail (with comments) from /s/{short_id}.json."""
    try:
        resp = await client.get(
            f"{LOBSTERS_BASE}/s/{short_id}.json",
            headers={"User-Agent": "OpportunityRadar/0.1"},
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.debug(f"Lobsters detail fetch failed for {short_id}: {e}")
        return None
```

#### Modified `collect()` flow

```
1. Fetch list pages (existing logic, unchanged)
2. Slice to limit (existing)
3. NEW: Apply max_age_hours filter
4. NEW: Concurrent detail fetching with Semaphore(5)
5. For each story: merge detail comments into CollectedPost
   - If detail fetch succeeds: use detail's comments
   - If detail fetch fails: proceed with no comments (graceful degradation)
6. Apply keyword filter + min_score filter (existing)
7. Build CollectedPost list (existing, with comments now populated)
```

### 6. Performance Impact

| Metric | Before | After |
|---|---|---|
| HTTP requests (Hottest) | 3 | 3 + ~75 = 78 |
| HTTP requests (Ask) | 1 | 2 + ~6 = 8 |
| Total time (Hottest) | ~5s | ~25s |
| Total time (Ask) | ~2s | ~5s |
| Comments extracted | 0 | ~44 hottest + ~6 ask with full threads |

### 7. Test Updates

Update `test_lobsters_collector.py`:
- Mock detail endpoint responses in existing tests
- Add test: detail fetch failure gracefully returns post without comments
- Add test: `max_age_hours` filtering works correctly
- Add test: concurrent detail fetching respects semaphore

## Out of Scope

- Adding new Lobsters tag sources (e.g., `show`, `release`) — can be done separately
- `submitter_karma` enrichment from detail endpoint (detail endpoint also returns string, not dict)
- Changing the keyword filter strategy (negative-only is appropriate for this invite-only community)
