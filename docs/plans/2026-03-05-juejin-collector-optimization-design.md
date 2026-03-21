# Juejin Collector Optimization Design

**Date**: 2026-03-05
**Status**: Approved

## Problem

Live testing of the Juejin collector revealed critical data quality issues:

| Problem | Impact | Severity |
|---|---|---|
| `sort_type=200` (recommended) returns articles from 9h to 8379h (349 days) old | Daily pipeline analyzes months-old content | Critical |
| Content is only `brief_content` (~100 chars), no article body or comments | Stage 1 LLM cannot effectively assess opportunity signal | Critical |
| No engagement filter | Zero-interaction articles waste LLM tokens | High |
| Juejin is a blog platform, not a discussion forum | Most content is tutorials, not pain points | Medium |
| No dedup across sources | Same article could appear in multiple categories | Low |

### Key API Discovery

| API | Endpoint | Sort | Data Quality | Value |
|---|---|---|---|---|
| `cate_feed` sort=200 | `recommend_api/v1/article/recommend_cate_feed` | Recommended | Mixed-age, moderate engagement | Current (poor) |
| `cate_feed` sort=300 | Same | Newest | All fresh, zero engagement | Low |
| `article_rank` (hot) | `content_api/v1/content/article_rank` | Hot rank | Popular, good engagement, no ctime | Trend discovery |
| `search_api` sort=2 | `search_api/v1/search` | Hot | Targeted by keyword, good engagement | **Best for pain points** |
| `comment/list` | `interact_api/v1/comment/list` | By time | Real user feedback | **High value** |
| `article/detail` | `content_api/v1/article/detail` | N/A | Requires auth, unusable | N/A |

## Solution: Three-Mode Architecture + Comment Fetching

### Architecture

```
collect() routes by identifier prefix:
  "search:*"  → _collect_search()      ← Primary: targeted pain-point/trend search
  "hot:*"     → _collect_hot_ranking()  ← Supplement: trending topics
  "cate:*"    → _collect_cate_feed()    ← Supplement: category feed with quality filters
                     ↓
              Global _seen_ids dedup (article_id)
                     ↓
              Comment fetching (all articles that pass filters)
```

### Mode 1: Search API (Primary Signal)

- API: `POST search_api/v1/search` with `search_type=2` (article), `sort_type=2` (hot)
- Two search source groups:
  - `search:pain_points`: 踩坑 / 求推荐 / 替代品 / 太贵了 / 有没有工具 / 不好用 / 有没有更好的
  - `search:trends`: AI Agent / MCP / RAG / Tauri / Rust / LLM
- Each keyword returns up to 20 results, dedup by `article_id` across keywords
- Hot sort naturally filters low-quality content; no additional engagement threshold needed

### Mode 2: Hot Ranking (Trend Supplement)

- API: `GET content_api/v1/content/article_rank?category_id={id}&type=hot`
- Categories: `1` (general/frontend-heavy), `6809637773935378440` (AI)
- Returns up to 50 items per category with `hot_rank`, `view`, `digg`, `comment_count`
- Different data structure from cate_feed — needs separate parser
- Hot articles are implicitly timely; no additional time filter needed

### Mode 3: Cate Feed Optimized (Fresh Content)

- Keep existing `recommend_api/v1/article/recommend_cate_feed` with `sort_type=200` (recommended)
- **Add** `max_age_hours: 72` — filter articles older than 3 days
- **Add** `min_views: 50` — filter zero-engagement noise
- Categories: frontend, backend, ai

### Comment Fetching (All Modes)

- API: `POST interact_api/v1/comment/list` with `item_id={article_id}`, `item_type=2`, `limit=10`
- Fetch for ALL articles that pass filters
- Concurrency: `asyncio.Semaphore(5)` with 0.2s inter-request delay
- Map to `top_comments` format: `{author, body, score}`

### Content Strategy

Article detail API requires auth — cannot fetch full body. Strategy:
- `content` = `brief_content` (~100 chars) as base
- `top_comments` provides real user feedback (comments are more valuable than article body for opportunity detection)
- Stage 1 LLM analyzes title + brief + comments together

### Source Configuration (7 sources)

```python
JUEJIN_SOURCES = [
    # Search - pain points
    {"platform": "juejin", "name": "掘金 搜索/痛点", "identifier": "search:pain_points", "tier": 1, "config": {
        "hot_limit": 30, "language": "zh",
        "search_queries": ["踩坑", "求推荐", "替代品", "太贵了", "有没有工具", "不好用", "有没有更好的"],
        "search_sort": 2,
    }},
    # Search - trends
    {"platform": "juejin", "name": "掘金 搜索/趋势", "identifier": "search:trends", "tier": 1, "config": {
        "hot_limit": 30, "language": "zh",
        "search_queries": ["AI Agent", "MCP", "RAG", "Tauri", "Rust", "LLM"],
        "search_sort": 2,
    }},
    # Hot ranking
    {"platform": "juejin", "name": "掘金 热榜/综合", "identifier": "hot:all", "tier": 1, "config": {
        "hot_limit": 30, "language": "zh",
    }},
    {"platform": "juejin", "name": "掘金 热榜/AI", "identifier": "hot:ai", "tier": 2, "config": {
        "hot_limit": 20, "language": "zh",
    }},
    # Cate feed (optimized)
    {"platform": "juejin", "name": "掘金 最新/前端", "identifier": "cate:frontend", "tier": 2, "config": {
        "hot_limit": 20, "language": "zh", "max_age_hours": 72, "min_views": 50,
    }},
    {"platform": "juejin", "name": "掘金 最新/后端", "identifier": "cate:backend", "tier": 2, "config": {
        "hot_limit": 20, "language": "zh", "max_age_hours": 72, "min_views": 50,
    }},
    {"platform": "juejin", "name": "掘金 最新/AI", "identifier": "cate:ai", "tier": 2, "config": {
        "hot_limit": 20, "language": "zh", "max_age_hours": 72, "min_views": 50,
    }},
]
```

### Dedup

- `_seen_ids: set[str]` on the collector instance, shared across all modes within one pipeline run
- Dedup by `article_id` string

## Expected Impact

| Metric | Before | After |
|---|---|---|
| Sources | 4 (cate only) | 7 (search + hot + cate) |
| Signal types | Recommended feed only | Pain points + trends + hot + fresh |
| Timeliness | 9h ~ 8379h mixed | Hot: implicit recent, Cate: ≤72h, Search: hot-sorted |
| Content richness | brief only (~100 chars) | brief + up to 10 comments |
| Engagement filtering | None | Cate: views≥50, Search: hot sort, Hot: implicit |
| Dedup | None | article_id dedup across modes |
| API calls per run | ~4 | ~20 search + 2 hot + 3 cate + ~50-80 comments ≈ 100-110 |
| Collection time | ~3s | ~30-40s |

## Implementation Changes

### Files to modify:
1. `backend/src/app/collectors/juejin_collector.py` — rewrite with 3 modes + comment fetching
2. `backend/src/app/services/seed.py` — update JUEJIN_SOURCES (4→7)
3. `backend/tests/collectors/test_juejin_collector.py` — update tests for new behavior
