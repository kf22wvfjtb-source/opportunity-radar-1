# Data Source Expansion Design

**Date:** 2026-03-02
**Status:** Approved
**Goal:** Expand from 5 to 15 data sources (中英文并重), using a mixed strategy of dedicated collectors and RSS feeds.

## Overview

| Category | New Sources | Strategy |
|----------|------------|---------|
| Dedicated collectors (5) | GitHub, Stack Overflow, Product Hunt, Dev.to, Lobsters | New `xxx_collector.py` files |
| RSS sources (5) | 少数派, IT之家, 36kr, 虎嗅, 掘金 | Reuse existing `RSSCollector`, DB config only |

**Existing code changes:**
- `CollectedPost`: add optional `metadata_extra: dict | None = None`
- `raw_post_repo.py`: propagate `metadata_extra` to `RawPost.metadata_extra` (JSONB column already exists)
- `pipeline_factory.py`: register 5 new collectors
- `config.py`: add optional tokens/keys for GitHub, SO, PH

**Zero changes to:** Stage 1-4 analyzers, existing collectors, pipeline service.

---

## 1. GitHub Collector (`github_collector.py`)

### API
- GitHub REST API + Search API
- Auth: optional PAT (60 req/hr without, 5000/hr with)
- Search API: 30 req/min (separate limit)

### Collection Modes

**`source_config.identifier` formats:**

| Format | Mode | Example |
|--------|------|---------|
| Search query string | Global search | `label:enhancement is:issue is:open sort:reactions` |
| `owner/repo` | Repo-specific issues | `microsoft/vscode` |

**`source_config.config` keys:**
- `type`: `"search"` | `"repo_issues"`
- `min_reactions`: minimum 👍 to include (default 10)
- `max_pages`: max pages to fetch (default 3)
- `fetch_comments`: whether to fetch comments (default true)
- `max_comments_per_issue`: cap per issue (default 20)
- `labels`: filter by labels (for repo mode)
- `state`: `"open"` | `"closed"` | `"all"`

### Field Mapping

```
title            → CollectedPost.title
body             → CollectedPost.content
reactions[+1]    → score (composite, see scoring below)
html_url         → url
created_at       → posted_at
user.login       → author
comments_count   → num_comments
top 10 comments  → top_comments [{author, body, score: comment.reactions[+1]}]
community        → "github/{repo_full_name}" or "github/global"
language         → "en"
```

### Composite Scoring

```python
score = (reactions_+1 + me_too_count + eyes/2)
        * age_multiplier(1.0 to 3.0 based on days_open)
        + demand_density_bonus(reactions / repo_stars * 500, capped at 50)
        + abandoned_bonus(+20 if no assignee)
```

- `me_too_count`: count of comments containing "+1", "same here", "me too", "same issue", "bump", etc. (< 200 chars)
- `age_multiplier`: `1.0 + min(days_open / 365, 2.0)`

### metadata_extra Schema

```json
{
    "issue_number": 1234,
    "state": "open",
    "repo_full_name": "owner/repo",
    "repo_stars": 15000,
    "labels": ["bug", "enhancement", "help wanted"],
    "reactions": {"+1": 47, "-1": 0, "confused": 5, "heart": 3, "rocket": 8, "eyes": 12},
    "days_open": 847,
    "assignees_count": 0,
    "author_association": "NONE",
    "github_item_type": "issue"
}
```

### High-Value Query Presets

1. `label:enhancement is:issue is:open sort:reactions` — reactions >= 15
2. `label:wontfix is:issue is:closed reactions:>20` — maintainer-refused but demanded
3. `"I wish" OR "would love" is:issue is:open reactions:>5` — explicit desire
4. `"no way to" OR "not possible" is:issue created:<2024-01-01 reactions:>10` — chronic pain
5. Repo-specific: `microsoft/vscode` labels:["feature-request"], reactions >= 20

### Rate Limiting
- Semaphore: 10 concurrent for REST, 3 concurrent for Search
- Respect `X-RateLimit-Remaining` header
- Batch comment fetching where possible

---

## 2. Stack Overflow Collector (`stackoverflow_collector.py`)

### API
- Stack Exchange API v2.3
- Auth: free registered API key (10,000 req/day)
- Base URL: `https://api.stackexchange.com/2.3`

### Collection Strategies

**`source_config.identifier` values:**

| identifier | Strategy | API Call |
|-----------|---------|---------|
| `unanswered` | High-view unanswered questions | `?answers=0&min_views=500&sort=votes` |
| `bounty` | Active bounty questions | `/questions/featured` |
| `tool_search` | Tool/library recommendations | `/search/advanced?q="is there a tool"` |
| `votes` | High-score questions | `?min=50&sort=votes` |

**`source_config.config` keys:**
- `site`: SE site name (default `"stackoverflow"`, also `"devops"`, `"softwareengineering"`, `"dba"`)
- `tags`: comma-separated tags to filter on
- `hot_limit`: max questions (default 50)
- `min_views`: minimum view count (default 300)

### Field Mapping

```
title            → CollectedPost.title
body (markdown)  → CollectedPost.content (truncated to ~800 chars)
score            → CollectedPost.score
link             → url
creation_date    → posted_at
owner.display_name → author
answer_count     → num_comments
top 3 answers    → top_comments [{author, body, score, is_accepted}]
tags (joined)    → community
language         → "en"
```

### metadata_extra Schema

```json
{
    "view_count": 45230,
    "answer_count": 3,
    "is_answered": false,
    "accepted_answer_id": null,
    "bounty_amount": 500,
    "tags": ["python", "asyncio"],
    "se_site": "stackoverflow"
}
```

### Answer Batching (Key Efficiency Trick)

```
GET /questions/{id1;id2;...;id100}/answers?order=desc&sort=votes&filter=withbody&pagesize=3
```
- Fetches answers for up to 100 questions in ONE API call
- Reduces N+1 calls to 2 total (1 questions + 1 answers batch)

### Cross-Site Source Presets

| Source Name | site | identifier | tags |
|-------------|------|-----------|------|
| SO: Unanswered JS/TS | stackoverflow | unanswered | javascript,typescript,react |
| SO: Active Bounties | stackoverflow | bounty | — |
| SO: Tool Recs | stackoverflow | tool_search | python,javascript |
| DevOps SE: Unanswered | devops | unanswered | — |
| SoftEng SE: Tool Gaps | softwareengineering | tool_search | — |

### Rate Limiting
- 10,000 req/day with key, 300 without
- 30 req/sec burst limit
- Semaphore: 5 concurrent, 0.1s delay between calls
- Respect `backoff` field in error responses

---

## 3. Product Hunt Collector (`producthunt_collector.py`)

### API
- GraphQL API v2: `https://api.producthunt.com/v2/api/graphql`
- Auth: free Developer Token (register at api.producthunt.com)
- Rate limit: complexity-based (~6250 points/15min), ~900 points per 20-post query

### Collection Modes

**`source_config.identifier` values:**

| identifier | Behavior |
|-----------|---------|
| `today` | Posts from last N days (`days_back` config, default 1) |
| `featured` | Featured posts from last 7 days |
| `developer-tools` | Topic-specific collection |
| `artificial-intelligence` | Topic-specific |
| `productivity` | Topic-specific |

**`source_config.config` keys:**
- `hot_limit`: max posts (default 40)
- `min_votes`: skip below this (default 10)
- `days_back`: days to look back for "today" mode (default 1)

### GraphQL Query

```graphql
query($first: Int!, $after: String, $postedAfter: DateTime, $topic: String, $order: PostsOrder) {
  posts(first: $first, after: $after, postedAfter: $postedAfter, topic: $topic, order: $order) {
    pageInfo { hasNextPage endCursor }
    edges {
      node {
        id name tagline description slug website
        votesCount commentsCount reviewsRating
        createdAt featuredAt url pricingType
        topics(first: 3) { edges { node { name slug } } }
        comments(first: 20, order: VOTES) {
          edges { node { body votesCount isSpam } }
        }
      }
    }
  }
}
```

### Field Mapping

```
name + " — " + tagline  → title
structured content       → content (see below)
votesCount              → score
commentsCount           → num_comments
comments (non-spam)     → top_comments [{author: "", body, score: votesCount}]
topics[0].slug          → community
createdAt               → posted_at
url                     → url
language                → "en"
```

### Structured Content Construction

```
Problem/Solution: {description}
Metadata: Pricing: {pricingType} | Rating: {reviewsRating}/5 | Categories: {topics} | Featured: yes/no
```

### Opportunity Signals
- High votes + low rating (< 3.5) = validated demand, execution gap
- Comments asking "does it do X?" = feature gap
- Same topic, many launches, no clear winner = unsettled market
- Maker's first comment = origin story with problem statement

### Rate Limiting
- 1 page (20 posts) per 5-10 seconds
- 0.2s between pagination calls
- 60s backoff on 429

---

## 4. Dev.to Collector (`devto_collector.py`)

### API
- Forem REST API v1: `https://dev.to/api`
- Auth: none required for reads
- Rate limit: aggressive 429 throttling, use 0.2s delay between requests

### Collection Strategies

**`source_config.identifier` values:**

| identifier | API Call | Frequency |
|-----------|---------|-----------|
| `discuss_daily` | `?tag=discuss&top=1&per_page=100` | Daily |
| `help_daily` | `?tag=help&top=1&per_page=100` | Daily |
| `watercooler` | `?tag=watercooler&top=1&per_page=100` | Daily |
| `showdev` | `?tag=showdev&top=1&per_page=100` | Daily |
| `rising` | `?tag=devtools&state=rising&per_page=50` | Daily |
| `discuss_weekly` | `?tag=discuss&top=7&per_page=100` | Weekly |
| `tag:{name}` | `?tag={name}&state=rising&per_page=50` | Daily |

### Field Mapping

```
title                       → title
body_markdown (or description fallback) → content
positive_reactions_count    → score
comments_count              → num_comments
tag_list[0]                 → community
published_at                → posted_at
url                         → url
user.username               → author
language                    → "en"
```

### Two-Phase Content Fetching

1. **List phase**: `GET /articles?tag=...` returns `description` (short excerpt) — no auth, fast
2. **Detail phase**: Only for articles where `positive_reactions_count >= 15 OR comments_count >= 15`, fetch `GET /articles/{id}` for full `body_markdown`

### Comment Fetching

- Only for articles with `comments_count >= 10`
- `GET /api/comments?a_id={id}&per_page=100`
- Take top-level comments only (no nested children)
- Dev.to comments have NO score — use `{"author", "body", "score": 0}` format

### Rate Limiting
- Semaphore: 3 concurrent
- 0.2s sleep between requests (especially comment fetches)

---

## 5. Lobsters Collector (`lobsters_collector.py`)

### API
- JSON API: append `.json` to any page URL
- Auth: none required
- Base URL: `https://lobste.rs`

### Collection Modes

**`source_config.identifier` values:**

| identifier | Endpoint | Signal |
|-----------|---------|--------|
| `hottest` | `/hottest.json` | Front page hot stories |
| `newest` | `/newest.json` | Chronological new stories |
| `ask` | `/t/ask.json` | Ask Lobsters = unmet needs |
| `rant` | `/t/rant.json` | Rants that survived -0.25 hotness penalty |
| `practices` | `/t/practices.json` | Workflow pain |
| `devops` | `/t/devops.json` | Infrastructure pain |
| `security` | `/t/security.json` | Security tooling gaps |

**`source_config.config` keys:**
- `hot_limit`: max stories (default 50)
- `pages`: list pages to fetch (default 2, 25 stories/page)
- `min_score`: minimum story score (default 3)
- `max_comments_per_story`: top N by score (default 15)
- `min_comment_score`: filter noise (default 1)

### Field Mapping

```
title                       → title
description                 → content (submitter's optional context)
score                       → score
comment_count               → num_comments
tags (comma-joined)         → community
created_at                  → posted_at
comments_url                → url (link to discussion, not article)
submitter_user.username     → author
comments[].comment_plain    → top_comments[].body (PLAIN TEXT, no HTML!)
comments[].score            → top_comments[].score (VISIBLE unlike HN!)
comments[].commenting_user  → top_comments[].author
language                    → "en"
```

### Key Implementation Detail

**List endpoints include full comment trees** — no need for per-story detail requests. This makes Lobsters the most efficient collector: ~20 HTTP requests → 400+ stories with all comments.

### Comment Filtering

For top_comments, filter to:
- `depth == 0` (top-level replies only)
- `score >= min_comment_score`
- `is_deleted == false AND is_moderated == false`
- Sort by score descending, take top N

### metadata_extra Schema

```json
{
    "tags": ["devops", "practices"],
    "flags": 0,
    "submitter_karma": 7351,
    "submitter_account_age_days": 3100
}
```

### Rate Limiting
- Community norms: 1-1.5s between requests
- Semaphore: 2 concurrent max
- User-Agent: `OpportunityRadar/0.1`

---

## 6. RSS Source Configurations (No New Code)

Add these records to the `sources` table. All use `platform="rss"` and the existing `RSSCollector`.

| name | identifier | language | config |
|------|-----------|----------|--------|
| 少数派 | `https://sspai.com/feed` | zh | `{"hot_limit": 30}` |
| IT之家 | `https://www.ithome.com/rss/` | zh | `{"hot_limit": 30}` |
| 36kr | `36kr/newsflash` | zh | `{"hot_limit": 30}` |
| 虎嗅 | `huxiu/channel/104` | zh | `{"hot_limit": 30}` |
| 掘金 | `juejin/trending/all/weekly` | zh | `{"hot_limit": 30}` |

---

## 7. CollectedPost Schema Extension

### Change

```python
@dataclass
class CollectedPost:
    source: str
    source_id: str
    community: str
    title: str
    content: str
    top_comments: list[dict]
    url: str
    score: int
    num_comments: int
    author: str
    posted_at: float
    language: str = "en"
    metadata_extra: dict | None = None  # NEW
```

### Impact
- `raw_post_repo.py`: map `CollectedPost.metadata_extra` → `RawPost.metadata_extra` during upsert
- All other code: zero changes (field is optional with default None)

---

## 8. Config Changes (`config.py`)

```python
# GitHub (optional - 60 req/hr without, 5000/hr with)
github_token: str = ""

# Stack Overflow (optional - 300 req/day without, 10000/day with)
stackoverflow_api_key: str = ""

# Product Hunt (required for PH collector)
producthunt_token: str = ""
```

---

## 9. Pipeline Factory Registration (`pipeline_factory.py`)

```python
from app.collectors.github_collector import GitHubCollector
from app.collectors.stackoverflow_collector import StackOverflowCollector
from app.collectors.producthunt_collector import ProductHuntCollector
from app.collectors.devto_collector import DevToCollector
from app.collectors.lobsters_collector import LobstersCollector

# In _create_collectors():
collectors["github"] = GitHubCollector(token=settings.github_token)
collectors["stackoverflow"] = StackOverflowCollector(api_key=settings.stackoverflow_api_key)

if settings.producthunt_token:
    collectors["producthunt"] = ProductHuntCollector(
        token=settings.producthunt_token, keyword_filter=en_filter
    )

collectors["devto"] = DevToCollector(keyword_filter=en_filter)
collectors["lobsters"] = LobstersCollector(keyword_filter=en_filter)
```

---

## 10. Final Source Coverage (5 → 15)

| # | Platform | Language | Type | Auth |
|---|----------|----------|------|------|
| 1 | Reddit | EN | Dedicated | OAuth required |
| 2 | Hacker News | EN | Dedicated | None |
| 3 | V2EX | ZH | Dedicated | Optional |
| 4 | Jike | ZH | Dedicated | Token required |
| 5 | RSS (existing) | Flexible | Dedicated | None |
| **6** | **GitHub** | **EN** | **Dedicated (NEW)** | **Optional PAT** |
| **7** | **Stack Overflow** | **EN** | **Dedicated (NEW)** | **Optional key** |
| **8** | **Product Hunt** | **EN** | **Dedicated (NEW)** | **Token required** |
| **9** | **Dev.to** | **EN** | **Dedicated (NEW)** | **None** |
| **10** | **Lobsters** | **EN** | **Dedicated (NEW)** | **None** |
| **11** | **少数派** | **ZH** | **RSS (NEW)** | **None** |
| **12** | **IT之家** | **ZH** | **RSS (NEW)** | **None** |
| **13** | **36kr** | **ZH** | **RSS (NEW)** | **None** |
| **14** | **虎嗅** | **ZH** | **RSS (NEW)** | **None** |
| **15** | **掘金** | **ZH** | **RSS (NEW)** | **None** |

**Coverage:** EN 7 sources, ZH 7 sources, flexible 1 source
