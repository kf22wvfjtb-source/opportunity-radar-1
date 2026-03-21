# Reddit Collector Rewrite: Public JSON Endpoints

Date: 2026-03-05

## Problem

Reddit disabled self-service API key creation in November 2025. The existing PRAW-based collector cannot work without OAuth credentials. We need a new approach.

## Solution

Replace PRAW with direct HTTP requests to Reddit's public JSON endpoints (`reddit.com/r/{sub}.json`). No API key required.

## Technical Design

### Data Fetching

- **Post lists**: `GET https://www.reddit.com/r/{sub}/{sort}.json?limit=100`
  - Sort modes: `hot` and `new` per subreddit, deduped by post `name`
  - Pagination via `after` parameter if needed
- **Comments**: `GET https://www.reddit.com/r/{sub}/comments/{post_id}.json?limit=10&sort=top`
  - Top 10 comments per post (body, author, score)
  - Skip `[deleted]` and bot comments
- **HTTP client**: `httpx.AsyncClient` (consistent with HN/Lobsters collectors)
- **User-Agent**: `OpportunityRadar/0.1`

### Rate Limiting

- Public endpoints: ~10 req/min (no auth)
- Request interval: 6-7 seconds between requests
- Concurrency: serial (no parallel requests)
- Estimated total time: ~50 minutes for full collection run (acceptable for daily pipeline)

### Quality Filters

- **Timeliness**: Only posts from last 48 hours (`created_utc` check)
- **Engagement**: Tier 1 min_score=2, Tier 2 min_score=3
- **Stickied**: Skip stickied/pinned posts (rules, announcements)
- **Keyword filter**: Existing `en_filter` (negative keyword filtering)

### Subreddit Coverage

**Tier 1** (high signal-to-noise, hot_limit=100):
- r/SaaS, r/selfhosted, r/macapps, r/androidapps
- r/startups, r/Entrepreneur, r/smallbusiness
- r/nocode, r/webdev, r/devops
- r/sideproject, r/indiehackers

**Tier 2** (supplementary, hot_limit=50):
- r/ProductManagement, r/freelance, r/artificial
- r/automation, r/opensource, r/software
- r/AppIdeas, r/microsaas, r/buildinpublic

**Estimated yield**: ~1000-1200 unique posts per run after dedup.

### CollectedPost Mapping

| Reddit JSON field | CollectedPost field |
|---|---|
| `data.name` | `source_id` |
| `data.subreddit` | `community` |
| `data.title` | `title` |
| `data.selftext` | `content` |
| `data.score` | `score` |
| `data.num_comments` | `num_comments` |
| `data.author` | `author` |
| `data.created_utc` | `posted_at` |
| `data.url` | `url` |
| `data.upvote_ratio` | `metadata_extra.upvote_ratio` |

## Files to Change

1. `backend/src/app/collectors/reddit_collector.py` — full rewrite (drop PRAW, use httpx)
2. `backend/src/app/services/seed.py` — update TIER1/TIER2 subreddit lists
3. `backend/src/app/services/pipeline_factory.py` — remove PRAW credential guard, simplify constructor
4. `backend/src/app/config.py` — reddit credentials no longer needed (keep for backwards compat)
5. `backend/tests/collectors/test_reddit_collector.py` — new tests with mocked httpx
6. DB cleanup — remove duplicate reddit source entries
