# Dev.to Collector Optimization Design

**Date**: 2026-03-05
**Status**: Approved

## Problem

Live testing (2026-03-05) of the Dev.to collector revealed critical data quality issues:

| Problem | Impact | Severity |
|---|---|---|
| Content is only `description` (~100 chars), no article body | Stage 1 LLM cannot effectively filter | Critical |
| 60% of posts have zero engagement | Noise enters pipeline, wastes LLM tokens | High |
| `tag:help` uses `state:rising` with no time bound | Posts from 54 days ago appear | Medium |
| `watercooler` source returns 1 post | Dead source | Low |
| AI promotional posts ~37% of content | Low signal-to-noise ratio | Medium |
| Keyword filter removes only 4/222 posts | Ineffective on short descriptions | Medium |

## Solution: Three-Layer Filtering + Body Fetch

### Layer 1: Source Reconfiguration (11 sources)

**Retained (3):**
- `discuss_daily` — `{tag: discuss, top: 1}`, limit 60
- `tag:help` — `{tag: help, top: 3}`, limit 60 (changed from `state:rising` to `top:3`)
- `showdev` — `{tag: showdev, top: 1}`, limit 60

**New — High Value (4):**
- `tag:startup` — `{tag: startup, top: 1}`, limit 50
- `tag:buildinpublic` — `{tag: buildinpublic, top: 1}`, limit 50
- `tag:saas` — `{tag: saas, top: 3}`, limit 40
- `tag:opensource` — `{tag: opensource, top: 1}`, limit 50

**New — Medium Value (4):**
- `tag:devtools` — `{tag: devtools, top: 3}`, limit 40
- `tag:architecture` — `{tag: architecture, top: 1}`, limit 50
- `tag:cli` — `{tag: cli, top: 3}`, limit 30
- `tag:performance` — `{tag: performance, top: 3}`, limit 40

**Deleted:**
- `watercooler` — dead (1 post)

### Layer 2: Engagement Threshold

Filter within collector before body fetch:
- `min_reactions` (default 1) — configurable via `source_config`
- `min_comments` (default 0) — configurable via `source_config`
- Logic: `reactions >= min_reactions OR comments >= min_comments` (either condition passes)
- Consistent with HN's `min_score`, GitHub's `min_reactions`, Lobsters' `min_score` patterns

### Layer 3: Article Body Fetch

For posts passing the engagement threshold:
- Call `GET /api/articles/{id}` to get `body_markdown`
- Concurrency: `asyncio.Semaphore(3)` matching Dev.to's 3 req/s rate limit
- Inter-request delay: 0.35s
- Truncate body to first 3000 chars (sufficient for Stage 1, avoids long articles)
- Fallback to `description` on fetch failure

### Updated Data Flow

```
Before: API list → keyword filter → output (content=description ~100 chars)
After:  API list → engagement filter → fetch body → keyword filter → output (content=body ≤3000 chars)
```

Keyword filter moves after body fetch for effective matching on full content.

## Expected Impact

| Metric | Before | After |
|---|---|---|
| Sources | 3 | 11 |
| Raw articles per run | ~180 | ~550 |
| After engagement filter | ~180 (no filter) | ~200 |
| With article body | 0% (description only) | ~95% |
| Zero-engagement noise | 60% | ~0% |
| API calls per run | ~10 | ~250-300 |
| Collection time | ~15s | ~90-120s |

## Implementation Changes

### Files to modify:
1. `backend/src/app/collectors/devto_collector.py` — add engagement filter, body fetch, update IDENTIFIER_MAP
2. `backend/src/app/services/seed.py` — update DEVTO_SOURCES with 11 sources
3. `backend/tests/collectors/test_devto_collector.py` — update tests for new behavior

### Collector changes:
- Add `min_reactions` and `min_comments` to source_config handling
- Add `_fetch_article_body()` method with semaphore-controlled concurrency
- Move keyword filter after body fetch
- Remove `watercooler` and `discuss_weekly` from IDENTIFIER_MAP
- Add new tag-based sources to IDENTIFIER_MAP (or keep using the generic `tag:` prefix parsing)

### Seed changes:
- Replace 3 DEVTO_SOURCES entries with 11 entries
- Each entry includes `min_reactions: 1` in config
