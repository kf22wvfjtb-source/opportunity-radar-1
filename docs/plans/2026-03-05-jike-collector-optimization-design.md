# Jike Collector Optimization Design

**Date**: 2026-03-05
**Status**: Approved

## Problem

Current Jike collector yields ~133 posts from two topic feeds ("产品经理的日常", "创业者的日常") with near-zero useful pain-point signals. Issues:
- Topic sources are "vibe-oriented" — mood posts, news bots, zero pain points
- "创业者的日常" returns 0 posts (dead topic)
- No comment collection (`top_comments: []`)
- No timeliness filtering — search returns posts from years ago
- Search mode exists but hasn't been configured/tested live

## Solution

Switch to search-driven collection with curated pain-point keywords, add comment collection via discovered API endpoint, and add timeliness filtering.

## API Findings (Live Tested 2026-03-05)

### Search API
- **Endpoint**: `POST /1.0/search/integrate`
- **Response structure**: Post data is FLAT (content at top level) — current `_normalize_post` works correctly
- **Item types returned**: `ORIGINAL_POST`, `TOPIC`, `USER_SECTION`, `SECTION_HEADER`, `SECTION_FOOTER`
- **Pagination**: cursor-based via `loadMoreKey`

### Comment API
- **Working endpoint**: `POST /1.0/comments/listPrimary`
- **Parameters**: `{targetId: post_id, targetType: "ORIGINAL_POST", limit: N}`
- **Returns**: Top-level comments only (level=1)
- **Comment structure**: `{content, user: {screenName}, likeCount, level, replyCount, ...}`
- **Alternative**: `POST /1.0/comments/list` returns ALL comments including replies

### Quality Assessment by Keyword

| Keyword | Quality | Signal | Notes |
|---------|---------|--------|-------|
| 难用 | ★★★ | Tool pain points | Verified: specific tool complaints |
| 有没有工具 | ★★★ | Active demand | Verified: AI tool discussions |
| 效率工具 | ★★★ | Productivity | Verified: workflow tool needs |
| 愿意付费 | ★★★ | Payment intent | Verified: concrete willingness to pay |
| AI工具 | ★★★ | AI ecosystem | Verified: tool comparisons, tutorials |
| 独立开发 | ★★★ | Indie dev | Verified: product launches, competition |
| 不好用 | ★★☆ | Pain points (noisy) | Mixed: some household complaints |
| AI工作流 | ★★☆ | AI workflows | Mixed: some meta-commentary |
| 踩坑 | ★★☆ | Tech pain | Mixed: non-tech "踩坑" posts |
| 一人公司 | ★★☆ | Solopreneur | Mixed: some motivation posts |
| 值得买 | ★☆☆ | DROPPED | Consumer goods, not software |
| 有什么好用的 | ★☆☆ | DROPPED | Viral unrelated posts |
| 替代品 | ★☆☆ | DROPPED | Very old, irrelevant content |
| 太贵了 | ★☆☆ | DROPPED | Consumer price complaints |
| 折腾了半天 | ★☆☆ | DROPPED | Non-tech usage |

## Design

### 1. Search-Driven Collection with Two-Tier Keywords

**Core tier (6 keywords, 20 posts each)**: 难用, 有没有工具, 效率工具, 愿意付费, AI工具, 独立开发
**Extended tier (4 keywords, 10 posts each)**: 不好用, AI工作流, 踩坑, 一人公司

Expected: ~160 raw → ~75-105 after filtering (vs current 133 mostly noise).

### 2. Comment Collection

- Endpoint: `POST /1.0/comments/listPrimary`
- Only fetch for posts with `commentCount > 0`
- Concurrency: `Semaphore(3)`, 0.3s delay between requests
- Max 10 comments per post
- Format: `{author: screenName, body: content[:500], score: likeCount}`

### 3. Timeliness Filtering

- Default `max_age_hours=168` (7 days)
- Applied before comment fetching to avoid wasted API calls
- Configurable per source via `source_config`

### 4. Architecture

```
collect(source_config)
  ├─ search:xxx → _collect_search()
  │     1. Search API (paginated, max 3 pages)
  │     2. Filter type == ORIGINAL_POST
  │     3. Dedup (seen_ids)
  │     4. Timeliness filter (max_age_hours)
  │     5. Keyword filter (negative keywords)
  │     6. Concurrent comment fetch (Semaphore(3))
  │     7. Build CollectedPost
  │     8. Return + log
  │
  └─ topic:xxx → _fetch_topic_feed() (retained, not recommended)

_fetch_comments(client, post_id, sem)
  POST /1.0/comments/listPrimary
  {targetId, targetType: "ORIGINAL_POST", limit: 10}
  → [{author, body, score}]
```

### 5. Seed Configuration

10 search sources in `services/seed.py`:
```python
JIKE_SOURCES = [
    # Core tier (20 posts each)
    {"name": "Jike / 难用", "identifier": "search:难用", "config": {"hot_limit": 20}},
    {"name": "Jike / 有没有工具", "identifier": "search:有没有工具", "config": {"hot_limit": 20}},
    {"name": "Jike / 效率工具", "identifier": "search:效率工具", "config": {"hot_limit": 20}},
    {"name": "Jike / 愿意付费", "identifier": "search:愿意付费", "config": {"hot_limit": 20}},
    {"name": "Jike / AI工具", "identifier": "search:AI工具", "config": {"hot_limit": 20}},
    {"name": "Jike / 独立开发", "identifier": "search:独立开发", "config": {"hot_limit": 20}},
    # Extended tier (10 posts each)
    {"name": "Jike / 不好用", "identifier": "search:不好用", "config": {"hot_limit": 10}},
    {"name": "Jike / AI工作流", "identifier": "search:AI工作流", "config": {"hot_limit": 10}},
    {"name": "Jike / 踩坑", "identifier": "search:踩坑", "config": {"hot_limit": 10}},
    {"name": "Jike / 一人公司", "identifier": "search:一人公司", "config": {"hot_limit": 10}},
]
```

### 6. Files to Modify

| File | Changes |
|------|---------|
| `collectors/jike_collector.py` | Add comment fetching, timeliness filter, refactor collect() |
| `services/seed.py` | Add JIKE_SOURCES, remove old topic sources |
| `tests/collectors/test_jike_collector.py` | Update tests for new features |
| `scripts/test_jike_live.py` | Update to test new collector configuration |
