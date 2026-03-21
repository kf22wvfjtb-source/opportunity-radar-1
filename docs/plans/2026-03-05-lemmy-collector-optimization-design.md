# Lemmy Collector Optimization Design

**Date**: 2026-03-05
**Status**: Approved

## Problem

Live testing of the Lemmy collector revealed several data quality issues:

1. **No time filtering** — selfhosted community returned a 2.7-year-old pinned post
2. **No comment fetching** — `top_comments` always empty, losing valuable signal (e.g., 111 comments on a post, none captured)
3. **No engagement thresholds** — programming@lemmy.ml has mean score 8.9, mean comments 1.5
4. **Suboptimal community selection** — programming@lemmy.ml nearly dead; programming.dev 20x more active

## Design

### 1. Filtering Layer (time + pinned + engagement)

New config parameters following HN collector naming conventions:

```
source_config:
  max_age_hours: 48        # Filter posts older than 48h (default 48)
  min_score: 5             # Filter low-engagement posts (default 0 = no filter)
  min_comments: 0          # Optional comment count threshold
  skip_featured: true      # Filter pinned posts (default true)
```

Filter order: **pinned → time → engagement → keyword → collect**

Lemmy API provides `post.featured_community` and `post.featured_local` boolean fields for pinned detection.

### 2. Comment Fetching (high-engagement posts only)

For posts passing all filters with `num_comments >= comment_threshold` (default 5):

```
GET /api/v3/comment/list?post_id={id}&sort=Hot&limit=10
```

- `asyncio.Semaphore(5)` for concurrency control (same pattern as HN collector)
- Comments mapped to standard `{author, body, score}` format
- Estimated extra requests: ~30-50 per pipeline run (3-5 qualifying posts × 10 communities)

### 3. Seed Configuration (10 communities across 3 instances)

**Tier 1 — high volume, high signal:**
| Community | Instance | hot_limit | max_age_hours | min_score |
|-----------|----------|-----------|---------------|-----------|
| technology | lemmy.world | 30 | 48 | 10 |
| selfhosted | lemmy.world | 30 | 48 | 5 |
| programming | programming.dev | 30 | 72 | 3 |
| linux | lemmy.ml | 25 | 48 | 5 |
| opensource | lemmy.ml | 25 | 48 | 5 |

**Tier 2 — precise, lower volume:**
| Community | Instance | hot_limit | max_age_hours | min_score |
|-----------|----------|-----------|---------------|-----------|
| privacy | lemmy.ml | 20 | 72 | 5 |
| webdev | programming.dev | 20 | 72 | 2 |
| rust | programming.dev | 20 | 72 | 2 |
| python | programming.dev | 20 | 72 | 2 |
| godot | programming.dev | 20 | 72 | 2 |

Tier 2 uses lower `min_score` (2-3) because programming.dev communities have lower overall engagement but higher post quality. `max_age_hours` relaxed to 72h to ensure sufficient post volume.

### 4. Files Changed

| File | Change |
|------|--------|
| `collectors/lemmy_collector.py` | Add filtering, comment fetching, semaphore concurrency |
| `services/seed.py` | Update LEMMY_SOURCES to 10 communities |
| `tests/collectors/test_lemmy_collector.py` | Add tests for filtering, comments, pinned posts |

No model, migration, or frontend changes needed.
