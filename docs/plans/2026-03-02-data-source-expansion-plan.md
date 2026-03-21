# Data Source Expansion Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Expand data sources from 5 to 15, adding GitHub, Stack Overflow, Product Hunt, Dev.to, Lobsters as dedicated collectors and 5 Chinese RSS feeds.

**Architecture:** Each new collector inherits `BaseCollector`, implements `async collect(source_config) -> list[CollectedPost]`, and is registered in `pipeline_factory.py`. RSS sources reuse the existing `RSSCollector` with DB config. A new optional `metadata_extra` field on `CollectedPost` carries platform-specific enrichment data.

**Tech Stack:** Python 3.12, httpx (async HTTP), pytest + pytest-asyncio, SQLAlchemy async, feedparser.

**Design Doc:** `docs/plans/2026-03-02-data-source-expansion-design.md`

---

## Task 0: Extend CollectedPost with metadata_extra

**Files:**
- Modify: `backend/src/app/collectors/base.py`
- Modify: `backend/src/app/repos/raw_post_repo.py`
- Test: `backend/tests/collectors/test_base.py` (create)

**Step 1: Write a test for metadata_extra on CollectedPost**

Create `backend/tests/collectors/test_base.py`:

```python
import time
from app.collectors.base import CollectedPost


def test_collected_post_metadata_extra_default_none():
    post = CollectedPost(
        source="test", source_id="t_1", community="c",
        title="t", content="c", top_comments=[], url="http://x",
        score=0, num_comments=0, author="a", posted_at=time.time(),
    )
    assert post.metadata_extra is None


def test_collected_post_metadata_extra_set():
    post = CollectedPost(
        source="test", source_id="t_1", community="c",
        title="t", content="c", top_comments=[], url="http://x",
        score=0, num_comments=0, author="a", posted_at=time.time(),
        metadata_extra={"view_count": 1000, "bounty": 500},
    )
    assert post.metadata_extra["view_count"] == 1000
    assert post.metadata_extra["bounty"] == 500
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/collectors/test_base.py -v`
Expected: FAIL — `CollectedPost.__init__() got an unexpected keyword argument 'metadata_extra'`

**Step 3: Add metadata_extra to CollectedPost**

In `backend/src/app/collectors/base.py`, add after `language: str = "en"`:

```python
    metadata_extra: dict | None = None  # platform-specific enrichment data
```

**Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/collectors/test_base.py -v`
Expected: PASS

**Step 5: Update raw_post_repo.py to propagate metadata_extra**

In `backend/src/app/repos/raw_post_repo.py`, in the `upsert_posts` method's `.values(...)` block, add after the `collected_at` line:

```python
                metadata_extra=post.metadata_extra,
```

**Step 6: Run existing tests to verify no regression**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All existing tests PASS

**Step 7: Commit**

```bash
git add backend/src/app/collectors/base.py backend/src/app/repos/raw_post_repo.py backend/tests/collectors/test_base.py
git commit -m "feat: add metadata_extra field to CollectedPost and propagate to RawPost"
```

---

## Task 1: Add Config Settings

**Files:**
- Modify: `backend/src/app/config.py`
- Modify: `backend/.env.example`

**Step 1: Add new settings to config.py**

In `backend/src/app/config.py`, add after the Jike section (after `jike_refresh_token`):

```python
    # GitHub (optional — 60 req/hr without token, 5000/hr with)
    github_token: str = ""

    # Stack Overflow (optional — 300 req/day without key, 10000/day with)
    stackoverflow_api_key: str = ""

    # Product Hunt (required for PH collector)
    producthunt_token: str = ""
```

**Step 2: Update .env.example**

In `backend/.env.example`, add:

```bash
# GitHub (optional — improves rate limits from 60/hr to 5000/hr)
GITHUB_TOKEN=
# Stack Overflow (optional — improves rate limits from 300/day to 10000/day)
STACKOVERFLOW_API_KEY=
# Product Hunt (required for Product Hunt collector)
PRODUCTHUNT_TOKEN=
```

**Step 3: Verify config loads**

Run: `cd backend && python -c "from app.config import settings; print(settings.github_token, settings.stackoverflow_api_key, settings.producthunt_token)"`
Expected: prints three empty strings

**Step 4: Commit**

```bash
git add backend/src/app/config.py backend/.env.example
git commit -m "feat: add GitHub, SO, ProductHunt config settings"
```

---

## Task 2: Lobsters Collector (simplest — warmup)

**Files:**
- Create: `backend/src/app/collectors/lobsters_collector.py`
- Create: `backend/tests/collectors/test_lobsters_collector.py`

**Step 1: Write tests**

Create `backend/tests/collectors/test_lobsters_collector.py`:

```python
import pytest
import time
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.lobsters_collector import LobstersCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "wish there was"],
        negative=["hiring", "job posting"],
    )


def _make_story(
    short_id="abc123",
    title="Why debugging is painful",
    description="A look at common debugging frustrations.",
    url="https://example.com/article",
    score=25,
    flags=0,
    comment_count=8,
    tags=None,
    created_at="2026-03-01T10:00:00.000-06:00",
    submitter_user=None,
    comments=None,
) -> dict:
    return {
        "short_id": short_id,
        "short_id_url": f"https://lobste.rs/s/{short_id}",
        "created_at": created_at,
        "title": title,
        "url": url,
        "score": score,
        "flags": flags,
        "comment_count": comment_count,
        "description": description,
        "comments_url": f"https://lobste.rs/s/{short_id}/why_debugging_is_painful",
        "submitter_user": submitter_user or {
            "username": "devuser",
            "created_at": "2020-01-01T00:00:00.000-06:00",
            "is_admin": False,
            "is_moderator": False,
            "about": "",
            "karma": 500,
            "avatar_url": "/avatars/devuser-100.png",
            "invited_by_user": "someone",
        },
        "tags": tags or ["debugging", "practices"],
        "comments": comments or [],
    }


def _make_comment(
    short_id="cmt001",
    comment_plain="This is so frustrating, I wish there was a better tool.",
    score=12,
    depth=0,
    commenting_user="commenter1",
    is_deleted=False,
    is_moderated=False,
) -> dict:
    return {
        "short_id": short_id,
        "short_id_url": f"https://lobste.rs/c/{short_id}",
        "created_at": "2026-03-01T12:00:00.000-06:00",
        "last_edited_at": None,
        "is_deleted": is_deleted,
        "is_moderated": is_moderated,
        "score": score,
        "flags": 0,
        "depth": depth,
        "parent_comment": None,
        "comment": f"<p>{comment_plain}</p>",
        "comment_plain": comment_plain,
        "commenting_user": commenting_user,
    }


def _mock_resp(json_data, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.anyio
async def test_collect_hottest_basic():
    """Collect from hottest endpoint returns correct CollectedPost objects."""
    story = _make_story(
        comments=[
            _make_comment(short_id="c1", score=15),
            _make_comment(short_id="c2", score=3, depth=1),  # nested — should be excluded
            _make_comment(short_id="c3", score=8, depth=0),
        ]
    )

    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_resp([story]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 1
    post = results[0]
    assert post.source == "lobsters"
    assert post.source_id == "lobsters_abc123"
    assert post.title == "Why debugging is painful"
    assert post.score == 25
    assert post.community == "debugging,practices"
    assert post.language == "en"
    # Only top-level (depth=0) comments included
    assert len(post.top_comments) == 2
    assert post.top_comments[0]["score"] == 15  # sorted by score desc


@pytest.mark.anyio
async def test_collect_tag_endpoint():
    """Tag-based identifiers use /t/{tag}.json endpoint."""
    story = _make_story(short_id="def456", tags=["devops"])
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            assert "/t/devops.json" in url
            return _mock_resp([story])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "devops", "hot_limit": 25})

    assert len(results) == 1
    assert results[0].community == "devops"


@pytest.mark.anyio
async def test_negative_keyword_filters_story():
    """Stories matching negative keywords are excluded."""
    story = _make_story(title="We're hiring senior devops engineers", description="Job posting for...")
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_resp([story]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 0


@pytest.mark.anyio
async def test_min_score_filter():
    """Stories below min_score are excluded."""
    low = _make_story(short_id="low1", score=1, title="Low signal")
    high = _make_story(short_id="hi1", score=20, title="High signal pain point")
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_resp([low, high]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "hottest", "hot_limit": 50, "min_score": 5
        })

    assert len(results) == 1
    assert results[0].source_id == "lobsters_hi1"


@pytest.mark.anyio
async def test_deleted_comments_excluded():
    """Deleted and moderated comments are excluded from top_comments."""
    story = _make_story(
        comments=[
            _make_comment(short_id="c1", score=10, is_deleted=True),
            _make_comment(short_id="c2", score=8, is_moderated=True),
            _make_comment(short_id="c3", score=5),
        ]
    )
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_resp([story]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 1
    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["body"] == "This is so frustrating, I wish there was a better tool."


@pytest.mark.anyio
async def test_pagination():
    """Multiple pages are fetched when pages config > 1."""
    page1 = [_make_story(short_id=f"p1_{i}") for i in range(25)]
    page2 = [_make_story(short_id=f"p2_{i}") for i in range(10)]
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        call_count = 0

        async def mock_get(url, **kwargs):
            nonlocal call_count
            call_count += 1
            page = kwargs.get("params", {}).get("page", 1)
            if page == 1:
                return _mock_resp(page1)
            return _mock_resp(page2)

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "hottest", "hot_limit": 100, "pages": 2
        })

    assert len(results) == 35  # 25 + 10
    assert call_count == 2


@pytest.mark.anyio
async def test_http_error_returns_empty():
    """HTTP errors result in empty list, not exception."""
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("Connection refused"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert results == []
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/collectors/test_lobsters_collector.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.collectors.lobsters_collector'`

**Step 3: Implement LobstersCollector**

Create `backend/src/app/collectors/lobsters_collector.py`:

```python
import asyncio
import logging
from datetime import datetime

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

LOBSTERS_BASE = "https://lobste.rs"


class LobstersCollector(BaseCollector):
    """Collects stories and comments from Lobsters (lobste.rs).

    source_config keys:
        identifier:  "hottest" | "newest" | tag name (e.g. "ask", "devops")
        hot_limit:   max stories to return (default 50)
        pages:       number of list pages to fetch (default 2, 25 stories/page)
        min_score:   minimum story score to include (default 0)
        max_comments_per_story: top N comments by score (default 15)
        min_comment_score: minimum comment score to include (default 1)
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _build_url(self, identifier: str) -> str:
        if identifier in ("hottest", "newest"):
            return f"{LOBSTERS_BASE}/{identifier}.json"
        return f"{LOBSTERS_BASE}/t/{identifier}.json"

    def _extract_comments(
        self, comments: list[dict], max_comments: int, min_score: int
    ) -> list[dict]:
        """Extract top-level, non-deleted comments sorted by score."""
        filtered = [
            c for c in comments
            if not c.get("is_deleted")
            and not c.get("is_moderated")
            and c.get("depth", 0) == 0
            and c.get("score", 0) >= min_score
        ]
        filtered.sort(key=lambda c: c.get("score", 0), reverse=True)
        return [
            {
                "author": c.get("commenting_user", ""),
                "body": c.get("comment_plain", ""),
                "score": c.get("score", 0),
            }
            for c in filtered[:max_comments]
        ]

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 50)
        pages = source_config.get("pages", 2)
        min_score = source_config.get("min_score", 0)
        max_comments = source_config.get("max_comments_per_story", 15)
        min_comment_score = source_config.get("min_comment_score", 1)

        base_url = self._build_url(identifier)
        all_stories: list[dict] = []

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                for page in range(1, pages + 1):
                    resp = await client.get(
                        base_url,
                        params={"page": page},
                        headers={"User-Agent": "OpportunityRadar/0.1"},
                    )
                    resp.raise_for_status()
                    stories = resp.json()
                    if not stories:
                        break
                    all_stories.extend(stories)
                    if len(all_stories) >= limit:
                        break
                    # Rate limit: community norm 1.5s between requests
                    if page < pages:
                        await asyncio.sleep(1.5)
        except Exception as e:
            logger.error(f"Lobsters/{identifier}: fetch failed: {e}")
            return []

        all_stories = all_stories[:limit]

        results: list[CollectedPost] = []
        for story in all_stories:
            if story.get("score", 0) < min_score:
                continue

            title = story.get("title", "")
            description = story.get("description", "")
            filter_text = f"{title} {description}"

            if self._filter and not self._filter.should_keep(filter_text):
                continue

            tags = story.get("tags", [])
            comments = self._extract_comments(
                story.get("comments", []), max_comments, min_comment_score
            )

            try:
                posted_at = datetime.fromisoformat(story["created_at"]).timestamp()
            except (ValueError, KeyError):
                posted_at = 0.0

            submitter = story.get("submitter_user", {})

            results.append(
                CollectedPost(
                    source="lobsters",
                    source_id=f"lobsters_{story['short_id']}",
                    community=",".join(tags),
                    language="en",
                    title=title,
                    content=description,
                    top_comments=comments,
                    url=story.get("comments_url", story.get("short_id_url", "")),
                    score=story.get("score", 0),
                    num_comments=story.get("comment_count", 0),
                    author=submitter.get("username", ""),
                    posted_at=posted_at,
                    metadata_extra={
                        "tags": tags,
                        "flags": story.get("flags", 0),
                        "submitter_karma": submitter.get("karma", 0),
                    },
                )
            )

        logger.info(
            f"Lobsters/{identifier}: {len(results)} stories collected "
            f"(out of {len(all_stories)} fetched)"
        )
        return results
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/collectors/test_lobsters_collector.py -v`
Expected: All 7 tests PASS

**Step 5: Commit**

```bash
git add backend/src/app/collectors/lobsters_collector.py backend/tests/collectors/test_lobsters_collector.py
git commit -m "feat: add Lobsters collector with tests"
```

---

## Task 3: Dev.to Collector

**Files:**
- Create: `backend/src/app/collectors/devto_collector.py`
- Create: `backend/tests/collectors/test_devto_collector.py`

**Step 1: Write tests**

Create `backend/tests/collectors/test_devto_collector.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.devto_collector import DevToCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "struggle"],
        negative=["hiring", "job posting"],
    )


def _make_article(
    id=1001,
    title="Why is CI/CD still so painful?",
    description="A discussion about the state of CI/CD tooling.",
    positive_reactions_count=45,
    comments_count=22,
    tag_list=None,
    published_at="2026-03-01T10:00:00Z",
    url="https://dev.to/user/article-slug",
    username="devauthor",
    reading_time_minutes=5,
    body_markdown=None,
) -> dict:
    article = {
        "id": id,
        "title": title,
        "description": description,
        "positive_reactions_count": positive_reactions_count,
        "comments_count": comments_count,
        "tag_list": tag_list or ["discuss", "devops"],
        "tags": "discuss, devops",
        "published_at": published_at,
        "url": url,
        "user": {"username": username},
        "reading_time_minutes": reading_time_minutes,
        "last_comment_at": "2026-03-01T15:00:00Z",
    }
    if body_markdown is not None:
        article["body_markdown"] = body_markdown
    return article


def _make_comment(id_code="abc", body_html="<p>Great point!</p>", username="commenter"):
    return {
        "type_of": "comment",
        "id_code": id_code,
        "created_at": "2026-03-01T12:00:00Z",
        "body_html": body_html,
        "user": {"username": username},
        "children": [],
    }


def _mock_resp(json_data, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.anyio
async def test_collect_discuss_daily():
    """Collect discuss articles from last day."""
    article = _make_article()
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([_make_comment()])
            return _mock_resp([article])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "discuss_daily", "hot_limit": 50})

    assert len(results) == 1
    post = results[0]
    assert post.source == "devto"
    assert post.source_id == "devto_1001"
    assert post.score == 45
    assert post.community == "discuss"
    assert post.language == "en"


@pytest.mark.anyio
async def test_tag_identifier():
    """Tag-based identifier like 'tag:productivity' works."""
    article = _make_article(tag_list=["productivity"])
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            params = kwargs.get("params", {})
            assert params.get("tag") == "productivity"
            if "/comments" in url:
                return _mock_resp([])
            return _mock_resp([article])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "tag:productivity", "hot_limit": 50})

    assert len(results) == 1


@pytest.mark.anyio
async def test_negative_keyword_filters():
    """Articles matching negative keywords are excluded."""
    article = _make_article(title="We're hiring frontend developers", description="Job posting")
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_resp([article]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "discuss_daily", "hot_limit": 50})

    assert len(results) == 0


@pytest.mark.anyio
async def test_comments_fetched_for_high_engagement():
    """Comments are fetched for articles with comments_count >= threshold."""
    article = _make_article(comments_count=15)
    comments = [_make_comment(id_code=f"c{i}") for i in range(5)]
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp(comments)
            return _mock_resp([article])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "discuss_daily", "hot_limit": 50})

    assert len(results) == 1
    assert len(results[0].top_comments) == 5


@pytest.mark.anyio
async def test_http_error_returns_empty():
    """HTTP errors result in empty list."""
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("timeout"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "discuss_daily", "hot_limit": 50})

    assert results == []
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/collectors/test_devto_collector.py -v`
Expected: FAIL — `ModuleNotFoundError`

**Step 3: Implement DevToCollector**

Create `backend/src/app/collectors/devto_collector.py`:

```python
import asyncio
import logging
import re
from datetime import datetime

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

DEVTO_API = "https://dev.to/api"

# Mapping from identifier prefix to API params
IDENTIFIER_MAP = {
    "discuss_daily": {"tag": "discuss", "top": 1},
    "help_daily": {"tag": "help", "top": 1},
    "watercooler": {"tag": "watercooler", "top": 1},
    "showdev": {"tag": "showdev", "top": 1},
    "rising": {"tag": "devtools", "state": "rising"},
    "discuss_weekly": {"tag": "discuss", "top": 7},
}


def _strip_html(html: str) -> str:
    if not html:
        return ""
    clean = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", " ", clean).strip()


class DevToCollector(BaseCollector):
    """Collects articles and comments from Dev.to (Forem API).

    source_config keys:
        identifier:  "discuss_daily" | "help_daily" | "watercooler" | "showdev" |
                     "rising" | "discuss_weekly" | "tag:{name}"
        hot_limit:   max articles (default 50)
        min_comments_for_fetch: minimum comments_count to fetch comments (default 10)
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _parse_identifier(self, identifier: str) -> dict:
        """Convert identifier to API query params."""
        if identifier in IDENTIFIER_MAP:
            return dict(IDENTIFIER_MAP[identifier])
        if identifier.startswith("tag:"):
            return {"tag": identifier[4:], "state": "rising"}
        return {"tag": identifier, "top": 1}

    async def _fetch_comments(
        self, client: httpx.AsyncClient, article_id: int
    ) -> list[dict]:
        """Fetch top-level comments for an article."""
        try:
            resp = await client.get(
                f"{DEVTO_API}/comments",
                params={"a_id": str(article_id), "per_page": 50},
                headers={"User-Agent": "OpportunityRadar/0.1"},
            )
            resp.raise_for_status()
            raw = resp.json()
            return [
                {
                    "author": c.get("user", {}).get("username", ""),
                    "body": _strip_html(c.get("body_html", ""))[:500],
                    "score": 0,  # Dev.to comments have no public score
                }
                for c in raw
                if not c.get("children") or True  # include all top-level
            ]
        except Exception as e:
            logger.debug(f"Dev.to comments fetch failed for article {article_id}: {e}")
            return []

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 50)
        min_comments = source_config.get("min_comments_for_fetch", 10)

        params = self._parse_identifier(identifier)
        params["per_page"] = min(limit, 100)

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Fetch article list
                resp = await client.get(
                    f"{DEVTO_API}/articles",
                    params=params,
                    headers={"User-Agent": "OpportunityRadar/0.1"},
                )
                resp.raise_for_status()
                articles = resp.json()[:limit]

                # Fetch comments for high-engagement articles
                results: list[CollectedPost] = []
                for article in articles:
                    title = article.get("title", "")
                    description = article.get("description", "")
                    content = article.get("body_markdown", description)
                    filter_text = f"{title} {content}"

                    if self._filter and not self._filter.should_keep(filter_text):
                        continue

                    # Fetch comments if engagement is high enough
                    comments: list[dict] = []
                    if article.get("comments_count", 0) >= min_comments:
                        comments = await self._fetch_comments(
                            client, article["id"]
                        )
                        await asyncio.sleep(0.2)  # Rate limit

                    tag_list = article.get("tag_list", [])
                    community = tag_list[0] if tag_list else identifier

                    try:
                        posted_at = datetime.fromisoformat(
                            article["published_at"].replace("Z", "+00:00")
                        ).timestamp()
                    except (ValueError, KeyError):
                        posted_at = 0.0

                    results.append(
                        CollectedPost(
                            source="devto",
                            source_id=f"devto_{article['id']}",
                            community=community,
                            language="en",
                            title=title,
                            content=content,
                            top_comments=comments,
                            url=article.get("url", ""),
                            score=article.get("positive_reactions_count", 0),
                            num_comments=article.get("comments_count", 0),
                            author=article.get("user", {}).get("username", ""),
                            posted_at=posted_at,
                        )
                    )

                logger.info(
                    f"Dev.to/{identifier}: {len(results)} articles collected "
                    f"(out of {len(articles)} fetched)"
                )
                return results

        except Exception as e:
            logger.error(f"Dev.to/{identifier}: fetch failed: {e}")
            return []
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/collectors/test_devto_collector.py -v`
Expected: All 5 tests PASS

**Step 5: Commit**

```bash
git add backend/src/app/collectors/devto_collector.py backend/tests/collectors/test_devto_collector.py
git commit -m "feat: add Dev.to collector with tests"
```

---

## Task 4: Stack Overflow Collector

**Files:**
- Create: `backend/src/app/collectors/stackoverflow_collector.py`
- Create: `backend/tests/collectors/test_stackoverflow_collector.py`

**Step 1: Write tests**

Create `backend/tests/collectors/test_stackoverflow_collector.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.stackoverflow_collector import StackOverflowCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "is there a tool"],
        negative=["hiring", "job posting"],
    )


def _make_question(
    question_id=100001,
    title="Is there a tool to automate database migrations?",
    body="I'm frustrated with manual migrations...",
    score=45,
    view_count=12000,
    answer_count=2,
    is_answered=False,
    accepted_answer_id=None,
    bounty_amount=0,
    tags=None,
    creation_date=1709280000,
    link="https://stackoverflow.com/questions/100001",
    owner=None,
) -> dict:
    return {
        "question_id": question_id,
        "title": title,
        "body": body,
        "score": score,
        "view_count": view_count,
        "answer_count": answer_count,
        "is_answered": is_answered,
        "accepted_answer_id": accepted_answer_id,
        "bounty_amount": bounty_amount,
        "tags": tags or ["python", "database"],
        "creation_date": creation_date,
        "last_activity_date": creation_date + 86400,
        "link": link,
        "owner": owner or {"display_name": "devuser", "user_id": 12345},
    }


def _make_answer(answer_id=200001, body="You can try this workaround...", score=15, is_accepted=False):
    return {
        "answer_id": answer_id,
        "body": body,
        "score": score,
        "is_accepted": is_accepted,
        "owner": {"display_name": "answerer"},
    }


def _mock_resp(items, has_more=False, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = {"items": items, "has_more": has_more}
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.anyio
async def test_collect_unanswered():
    """Collect unanswered questions with high views."""
    q = _make_question(is_answered=False, answer_count=0, view_count=5000)
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/answers" in url:
                return _mock_resp([])
            return _mock_resp([q])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "unanswered",
            "site": "stackoverflow",
            "tags": "python,database",
            "hot_limit": 50,
        })

    assert len(results) == 1
    post = results[0]
    assert post.source == "stackoverflow"
    assert post.source_id == "so_100001"
    assert post.community == "python,database"
    assert post.language == "en"
    assert post.metadata_extra["view_count"] == 5000
    assert post.metadata_extra["is_answered"] is False


@pytest.mark.anyio
async def test_collect_bounty():
    """Collect featured/bounty questions."""
    q = _make_question(bounty_amount=500)
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/featured" in url:
                return _mock_resp([q])
            if "/answers" in url:
                return _mock_resp([_make_answer(is_accepted=False)])
            return _mock_resp([q])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "bounty",
            "site": "stackoverflow",
            "hot_limit": 50,
        })

    assert len(results) == 1
    assert results[0].metadata_extra["bounty_amount"] == 500


@pytest.mark.anyio
async def test_answers_as_top_comments():
    """Top answers are mapped to top_comments with is_accepted flag."""
    q = _make_question(answer_count=2)
    answers = [
        _make_answer(answer_id=1, score=30, is_accepted=True, body="Accepted answer"),
        _make_answer(answer_id=2, score=10, is_accepted=False, body="Alternative"),
    ]
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/answers" in url:
                return _mock_resp(answers)
            return _mock_resp([q])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "unanswered",
            "site": "stackoverflow",
            "hot_limit": 50,
        })

    assert len(results) == 1
    comments = results[0].top_comments
    assert len(comments) == 2
    assert comments[0]["score"] == 30  # sorted by score desc


@pytest.mark.anyio
async def test_negative_score_filtered():
    """Questions with negative score are excluded."""
    q = _make_question(score=-3, title="Bad question about database stuff")
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_resp([q]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "votes",
            "site": "stackoverflow",
            "hot_limit": 50,
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_http_error_returns_empty():
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("API down"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "unanswered", "site": "stackoverflow", "hot_limit": 50
        })

    assert results == []
```

**Step 2: Run tests — expect FAIL**

Run: `cd backend && python -m pytest tests/collectors/test_stackoverflow_collector.py -v`

**Step 3: Implement StackOverflowCollector**

Create `backend/src/app/collectors/stackoverflow_collector.py`:

```python
import asyncio
import logging
from datetime import datetime, timezone

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

SO_API = "https://api.stackexchange.com/2.3"

# Custom filter that includes body — register at api.stackexchange.com/docs
# or use "withbody" as the filter name
SO_FILTER = "withbody"


class StackOverflowCollector(BaseCollector):
    """Collects questions and answers from Stack Exchange sites.

    source_config keys:
        identifier:  "unanswered" | "bounty" | "tool_search" | "votes"
        site:        SE site name (default "stackoverflow")
        tags:        comma-separated tags to filter
        hot_limit:   max questions (default 50)
        min_views:   minimum view count for unanswered mode (default 300)
    """

    def __init__(self, api_key: str = "", keyword_filter: KeywordFilter | None = None):
        self._api_key = api_key
        self._filter = keyword_filter
        self._semaphore = asyncio.Semaphore(5)

    def _base_params(self, site: str) -> dict:
        params = {"site": site, "filter": SO_FILTER}
        if self._api_key:
            params["key"] = self._api_key
        return params

    async def _get(self, client: httpx.AsyncClient, endpoint: str, params: dict) -> list[dict]:
        """Make a rate-limited GET request and return items."""
        async with self._semaphore:
            try:
                resp = await client.get(
                    f"{SO_API}{endpoint}",
                    params=params,
                    headers={"User-Agent": "OpportunityRadar/0.1"},
                )
                resp.raise_for_status()
                data = resp.json()
                await asyncio.sleep(0.1)  # Rate limit courtesy
                return data.get("items", [])
            except Exception as e:
                logger.error(f"SO API error on {endpoint}: {e}")
                return []

    async def _fetch_questions(
        self, client: httpx.AsyncClient, identifier: str, config: dict
    ) -> list[dict]:
        """Fetch questions based on the identifier strategy."""
        site = config.get("site", "stackoverflow")
        limit = config.get("hot_limit", 50)
        tags = config.get("tags", "")
        min_views = config.get("min_views", 300)
        params = {**self._base_params(site), "pagesize": min(limit, 100)}

        if identifier == "unanswered":
            params.update({
                "order": "desc", "sort": "votes",
                "answers": 0,
            })
            if tags:
                params["tagged"] = tags
        elif identifier == "bounty":
            return await self._get(client, "/questions/featured", params)
        elif identifier == "tool_search":
            params.update({
                "order": "desc", "sort": "votes",
                "q": '"is there a tool" OR "is there a library" OR "recommend a tool"',
            })
            if tags:
                params["tagged"] = tags
            return await self._get(client, "/search/advanced", params)
        elif identifier == "votes":
            params.update({
                "order": "desc", "sort": "votes",
                "min": 10,
            })
            if tags:
                params["tagged"] = tags
        else:
            params.update({"order": "desc", "sort": "votes"})
            if tags:
                params["tagged"] = tags

        return await self._get(client, "/questions", params)

    async def _fetch_answers_batch(
        self, client: httpx.AsyncClient, question_ids: list[int], site: str
    ) -> dict[int, list[dict]]:
        """Batch-fetch top 3 answers for multiple questions."""
        if not question_ids:
            return {}

        answers_by_qid: dict[int, list[dict]] = {qid: [] for qid in question_ids}

        # API allows up to 100 IDs per request
        for i in range(0, len(question_ids), 100):
            chunk = question_ids[i:i + 100]
            ids_str = ";".join(str(qid) for qid in chunk)
            params = {
                **self._base_params(site),
                "order": "desc", "sort": "votes",
                "filter": SO_FILTER, "pagesize": 3,
            }
            items = await self._get(client, f"/questions/{ids_str}/answers", params)
            for ans in items:
                qid = ans.get("question_id")
                if qid in answers_by_qid:
                    answers_by_qid[qid].append(ans)

        return answers_by_qid

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        site = source_config.get("site", "stackoverflow")

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                questions = await self._fetch_questions(client, identifier, source_config)

                # Filter out negative-score questions
                questions = [q for q in questions if q.get("score", 0) >= 0]

                # Batch fetch answers
                qids = [q["question_id"] for q in questions]
                answers_map = await self._fetch_answers_batch(client, qids, site)

        except Exception as e:
            logger.error(f"SO/{identifier}: fetch failed: {e}")
            return []

        results: list[CollectedPost] = []
        for q in questions:
            title = q.get("title", "")
            body = q.get("body", "")
            filter_text = f"{title} {body}"

            if self._filter and not self._filter.should_keep(filter_text):
                continue

            tags = q.get("tags", [])
            qid = q["question_id"]

            # Map answers to top_comments
            raw_answers = answers_map.get(qid, [])
            raw_answers.sort(key=lambda a: a.get("score", 0), reverse=True)
            top_comments = [
                {
                    "author": a.get("owner", {}).get("display_name", ""),
                    "body": a.get("body", "")[:500],
                    "score": a.get("score", 0),
                    "is_accepted": a.get("is_accepted", False),
                }
                for a in raw_answers[:3]
            ]

            results.append(
                CollectedPost(
                    source="stackoverflow",
                    source_id=f"so_{qid}",
                    community=",".join(tags),
                    language="en",
                    title=title,
                    content=body[:800] if body else "",
                    top_comments=top_comments,
                    url=q.get("link", ""),
                    score=q.get("score", 0),
                    num_comments=q.get("answer_count", 0),
                    author=q.get("owner", {}).get("display_name", ""),
                    posted_at=float(q.get("creation_date", 0)),
                    metadata_extra={
                        "view_count": q.get("view_count", 0),
                        "answer_count": q.get("answer_count", 0),
                        "is_answered": q.get("is_answered", False),
                        "accepted_answer_id": q.get("accepted_answer_id"),
                        "bounty_amount": q.get("bounty_amount", 0),
                        "tags": tags,
                        "se_site": site,
                    },
                )
            )

        logger.info(
            f"SO/{site}/{identifier}: {len(results)} questions collected "
            f"(out of {len(questions)} fetched)"
        )
        return results
```

**Step 4: Run tests**

Run: `cd backend && python -m pytest tests/collectors/test_stackoverflow_collector.py -v`
Expected: All 5 tests PASS

**Step 5: Commit**

```bash
git add backend/src/app/collectors/stackoverflow_collector.py backend/tests/collectors/test_stackoverflow_collector.py
git commit -m "feat: add Stack Overflow collector with tests"
```

---

## Task 5: GitHub Collector

**Files:**
- Create: `backend/src/app/collectors/github_collector.py`
- Create: `backend/tests/collectors/test_github_collector.py`

**Step 1: Write tests**

Create `backend/tests/collectors/test_github_collector.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.github_collector import GitHubCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "wish there was", "pain point"],
        negative=["hiring", "job posting"],
    )


def _make_issue(
    node_id="I_abc123",
    number=42,
    title="Feature request: better debugging support",
    body="I wish there was a way to debug this more easily.",
    html_url="https://github.com/owner/repo/issues/42",
    created_at="2025-06-01T10:00:00Z",
    closed_at=None,
    user_login="reporter",
    comments=5,
    reactions_plus_one=25,
    reactions_eyes=10,
    labels=None,
    assignees=None,
    author_association="NONE",
) -> dict:
    return {
        "node_id": node_id,
        "number": number,
        "title": title,
        "body": body,
        "html_url": html_url,
        "created_at": created_at,
        "closed_at": closed_at,
        "state": "closed" if closed_at else "open",
        "user": {"login": user_login},
        "comments": comments,
        "reactions": {
            "+1": reactions_plus_one,
            "-1": 0,
            "laugh": 0,
            "hooray": 0,
            "confused": 2,
            "heart": 1,
            "rocket": 3,
            "eyes": reactions_eyes,
        },
        "labels": labels or [{"name": "enhancement"}],
        "assignees": assignees or [],
        "author_association": author_association,
        "pull_request": None,  # Not a PR
    }


def _make_comment(body="Same issue here!", login="commenter", reactions_plus_one=3):
    return {
        "user": {"login": login},
        "body": body,
        "reactions": {"+1": reactions_plus_one},
    }


def _mock_resp(json_data, status_code=200, headers=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    resp.headers = headers or {"X-RateLimit-Remaining": "4999"}
    return resp


def _mock_search_resp(items, total_count=None):
    return _mock_resp({
        "total_count": total_count or len(items),
        "incomplete_results": False,
        "items": items,
    })


@pytest.mark.anyio
async def test_search_mode_basic():
    """Search mode returns issues matching query."""
    issue = _make_issue()
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/search/issues" in url:
                return _mock_search_resp([issue])
            if "/comments" in url:
                return _mock_resp([_make_comment()])
            return _mock_resp({})

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "label:enhancement is:issue is:open sort:reactions",
            "type": "search",
            "hot_limit": 50,
            "fetch_comments": True,
            "max_comments_per_issue": 10,
        })

    assert len(results) == 1
    post = results[0]
    assert post.source == "github"
    assert post.source_id == "gh_I_abc123"
    assert post.language == "en"
    assert post.score > 0  # composite score
    assert post.metadata_extra["reactions"]["+1"] == 25


@pytest.mark.anyio
async def test_repo_issues_mode():
    """Repo mode fetches issues from specific repo."""
    issue = _make_issue()
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/repos/owner/repo/issues" in url:
                return _mock_resp([issue])
            if "/repos/owner/repo" == url.rstrip("/"):
                return _mock_resp({"full_name": "owner/repo", "stargazers_count": 5000})
            if "/comments" in url:
                return _mock_resp([])
            return _mock_resp([])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "owner/repo",
            "type": "repo_issues",
            "hot_limit": 50,
        })

    assert len(results) == 1
    assert results[0].community == "owner/repo"


@pytest.mark.anyio
async def test_composite_score_calculation():
    """Score includes reactions, age, and demand density."""
    # Old issue (600+ days) with high reactions, no assignee
    issue = _make_issue(
        created_at="2024-06-01T00:00:00Z",
        reactions_plus_one=50,
        reactions_eyes=20,
        assignees=[],
    )
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/search/issues" in url:
                return _mock_search_resp([issue])
            if "/comments" in url:
                return _mock_resp([])
            return _mock_resp({})

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "test query",
            "type": "search",
            "hot_limit": 50,
        })

    assert len(results) == 1
    # 50 + 10 (eyes/2) = 60 base, * age_multiplier > 1, + abandoned_bonus 20
    assert results[0].score > 60


@pytest.mark.anyio
async def test_pull_requests_excluded():
    """Items with pull_request field are skipped."""
    issue = _make_issue()
    issue["pull_request"] = {"url": "https://api.github.com/repos/o/r/pulls/1"}
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_search_resp([issue]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "test", "type": "search", "hot_limit": 50
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_me_too_comment_counting():
    """Comments like '+1', 'same here' are counted for scoring."""
    issue = _make_issue(reactions_plus_one=10)
    me_too_comments = [
        _make_comment(body="+1", login="u1"),
        _make_comment(body="Same here, this is needed", login="u2"),
        _make_comment(body="I have a detailed workaround involving three scripts...", login="u3"),
    ]
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/search/issues" in url:
                return _mock_search_resp([issue])
            if "/comments" in url:
                return _mock_resp(me_too_comments)
            return _mock_resp({})

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "test", "type": "search", "hot_limit": 50,
            "fetch_comments": True, "max_comments_per_issue": 20,
        })

    assert len(results) == 1
    # "+1" and "Same here" are me-too (short), the long one is not
    # Score should be higher than just reactions alone
    assert results[0].score > 10


@pytest.mark.anyio
async def test_http_error_returns_empty():
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("rate limited"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "test", "type": "search", "hot_limit": 50
        })

    assert results == []
```

**Step 2: Run tests — expect FAIL**

Run: `cd backend && python -m pytest tests/collectors/test_github_collector.py -v`

**Step 3: Implement GitHubCollector**

Create `backend/src/app/collectors/github_collector.py`:

```python
import asyncio
import logging
from datetime import datetime, timezone

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"

ME_TOO_MARKERS = [
    "+1", "same here", "me too", "same issue", "still happening",
    "also having this", "facing this too", "bump", "any update",
    "still needed", "this would be great", "second this",
    "same problem", "would also love",
]


class GitHubCollector(BaseCollector):
    """Collects GitHub issues as pain-point signals.

    source_config keys:
        identifier:   search query string OR "owner/repo" for repo mode
        type:         "search" | "repo_issues" (default "search")
        hot_limit:    max issues (default 50)
        fetch_comments: whether to fetch comments (default False)
        max_comments_per_issue: cap per issue (default 20)
        labels:       label filter for repo mode (comma-separated)
        state:        "open" | "closed" | "all" (default "open")
        min_reactions: minimum reactions to include (default 0)
    """

    def __init__(self, token: str = "", keyword_filter: KeywordFilter | None = None):
        self._token = token
        self._filter = keyword_filter
        self._search_semaphore = asyncio.Semaphore(3)
        self._rest_semaphore = asyncio.Semaphore(10)

    def _headers(self) -> dict:
        h = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "OpportunityRadar/0.1",
        }
        if self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h

    @staticmethod
    def _days_open(created_at: str, closed_at: str | None) -> int:
        try:
            created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
            end = (
                datetime.fromisoformat(closed_at.replace("Z", "+00:00"))
                if closed_at
                else datetime.now(timezone.utc)
            )
            return max((end - created).days, 0)
        except (ValueError, TypeError):
            return 0

    @staticmethod
    def _count_me_too(comments: list[dict]) -> int:
        count = 0
        for c in comments:
            body = c.get("body", "").lower()
            if len(body) < 200 and any(m in body for m in ME_TOO_MARKERS):
                count += 1
        return count

    @staticmethod
    def _compute_score(
        reactions_plus_one: int,
        days_open: int,
        me_too_count: int,
        eyes: int,
        has_assignee: bool,
    ) -> int:
        base = reactions_plus_one + me_too_count + (eyes // 2)
        age_mult = 1.0 + min(days_open / 365, 2.0)
        abandoned_bonus = 20 if not has_assignee else 0
        return int(base * age_mult + abandoned_bonus)

    async def _search_issues(
        self, client: httpx.AsyncClient, query: str, limit: int
    ) -> list[dict]:
        """Search issues globally using GitHub Search API."""
        items = []
        page = 1
        per_page = min(limit, 100)

        while len(items) < limit:
            async with self._search_semaphore:
                try:
                    resp = await client.get(
                        f"{GITHUB_API}/search/issues",
                        params={"q": query, "per_page": per_page, "page": page, "sort": "reactions"},
                        headers=self._headers(),
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    batch = data.get("items", [])
                    if not batch:
                        break
                    items.extend(batch)
                    page += 1
                    await asyncio.sleep(2.0)  # Search API: 30 req/min
                except Exception as e:
                    logger.error(f"GitHub search error: {e}")
                    break

        return items[:limit]

    async def _fetch_repo_issues(
        self, client: httpx.AsyncClient, repo: str, config: dict
    ) -> tuple[list[dict], dict]:
        """Fetch issues from a specific repo + repo metadata."""
        limit = config.get("hot_limit", 50)
        state = config.get("state", "open")
        labels = config.get("labels", "")

        # Fetch repo metadata
        repo_meta = {"full_name": repo, "stargazers_count": 0}
        async with self._rest_semaphore:
            try:
                resp = await client.get(
                    f"{GITHUB_API}/repos/{repo}",
                    headers=self._headers(),
                )
                if resp.status_code == 200:
                    repo_meta = resp.json()
            except Exception:
                pass

        # Fetch issues
        params = {
            "state": state,
            "sort": "reactions",
            "direction": "desc",
            "per_page": min(limit, 100),
        }
        if labels:
            params["labels"] = labels

        async with self._rest_semaphore:
            try:
                resp = await client.get(
                    f"{GITHUB_API}/repos/{repo}/issues",
                    params=params,
                    headers=self._headers(),
                )
                resp.raise_for_status()
                issues = resp.json()
            except Exception as e:
                logger.error(f"GitHub repo issues error for {repo}: {e}")
                return [], repo_meta

        return issues[:limit], repo_meta

    async def _fetch_issue_comments(
        self, client: httpx.AsyncClient, comments_url: str, max_comments: int
    ) -> list[dict]:
        """Fetch comments for a single issue."""
        # comments_url is like https://api.github.com/repos/o/r/issues/42/comments
        # but we build it ourselves from html_url
        async with self._rest_semaphore:
            try:
                resp = await client.get(
                    comments_url,
                    params={"per_page": min(max_comments, 100)},
                    headers=self._headers(),
                )
                if resp.status_code == 200:
                    return resp.json()
            except Exception as e:
                logger.debug(f"GitHub comments fetch failed: {e}")
        return []

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        mode = source_config.get("type", "search")
        limit = source_config.get("hot_limit", 50)
        fetch_comments = source_config.get("fetch_comments", False)
        max_comments = source_config.get("max_comments_per_issue", 20)
        min_reactions = source_config.get("min_reactions", 0)

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                repo_meta = {"full_name": "global", "stargazers_count": 0}

                if mode == "repo_issues":
                    issues, repo_meta = await self._fetch_repo_issues(
                        client, identifier, source_config
                    )
                else:
                    issues = await self._search_issues(client, identifier, limit)

                results: list[CollectedPost] = []
                for issue in issues:
                    # Skip PRs
                    if issue.get("pull_request"):
                        continue

                    reactions = issue.get("reactions", {})
                    plus_one = reactions.get("+1", 0)

                    if plus_one < min_reactions:
                        continue

                    title = issue.get("title", "")
                    body = issue.get("body") or ""
                    filter_text = f"{title} {body}"

                    if self._filter and not self._filter.should_keep(filter_text):
                        continue

                    # Fetch comments if requested
                    raw_comments = []
                    if fetch_comments and issue.get("comments", 0) > 0:
                        # Build comments URL from issue URL
                        comments_url = issue.get("html_url", "").replace(
                            "github.com", "api.github.com/repos"
                        ).replace("/issues/", "/issues/") + "/comments"
                        # Actually use the API URL pattern
                        if issue.get("url"):
                            comments_url = issue["url"] + "/comments"
                        elif "number" in issue:
                            repo_name = repo_meta.get("full_name", "")
                            comments_url = f"{GITHUB_API}/repos/{repo_name}/issues/{issue['number']}/comments"

                        raw_comments = await self._fetch_issue_comments(
                            client, comments_url, max_comments
                        )
                        await asyncio.sleep(0.1)

                    me_too = self._count_me_too(raw_comments)
                    days = self._days_open(
                        issue.get("created_at", ""),
                        issue.get("closed_at"),
                    )
                    eyes = reactions.get("eyes", 0)
                    has_assignee = bool(issue.get("assignees"))

                    score = self._compute_score(plus_one, days, me_too, eyes, has_assignee)

                    top_comments = [
                        {
                            "author": c.get("user", {}).get("login", "") if c.get("user") else "",
                            "body": c.get("body", "")[:500],
                            "score": c.get("reactions", {}).get("+1", 0),
                        }
                        for c in raw_comments[:max_comments]
                    ]

                    labels = [lb["name"] for lb in issue.get("labels", [])]
                    community = repo_meta.get("full_name", "github/global")

                    try:
                        posted_at = datetime.fromisoformat(
                            issue["created_at"].replace("Z", "+00:00")
                        ).timestamp()
                    except (ValueError, KeyError):
                        posted_at = 0.0

                    results.append(
                        CollectedPost(
                            source="github",
                            source_id=f"gh_{issue.get('node_id', issue.get('id', ''))}",
                            community=community,
                            language="en",
                            title=title,
                            content=body[:1500] if body else "",
                            top_comments=top_comments,
                            url=issue.get("html_url", ""),
                            score=score,
                            num_comments=issue.get("comments", 0),
                            author=issue.get("user", {}).get("login", "") if issue.get("user") else "",
                            posted_at=posted_at,
                            metadata_extra={
                                "issue_number": issue.get("number"),
                                "state": issue.get("state"),
                                "repo_full_name": community,
                                "repo_stars": repo_meta.get("stargazers_count", 0),
                                "labels": labels,
                                "reactions": dict(reactions),
                                "days_open": days,
                                "assignees_count": len(issue.get("assignees", [])),
                                "author_association": issue.get("author_association", ""),
                                "github_item_type": "issue",
                            },
                        )
                    )

                logger.info(
                    f"GitHub/{mode}/{identifier}: {len(results)} issues collected "
                    f"(out of {len(issues)} fetched)"
                )
                return results

        except Exception as e:
            logger.error(f"GitHub/{identifier}: fetch failed: {e}")
            return []
```

**Step 4: Run tests**

Run: `cd backend && python -m pytest tests/collectors/test_github_collector.py -v`
Expected: All 6 tests PASS

**Step 5: Commit**

```bash
git add backend/src/app/collectors/github_collector.py backend/tests/collectors/test_github_collector.py
git commit -m "feat: add GitHub collector with composite scoring and tests"
```

---

## Task 6: Product Hunt Collector

**Files:**
- Create: `backend/src/app/collectors/producthunt_collector.py`
- Create: `backend/tests/collectors/test_producthunt_collector.py`

**Step 1: Write tests**

Create `backend/tests/collectors/test_producthunt_collector.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.producthunt_collector import ProductHuntCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "wish there was"],
        negative=["hiring", "job posting"],
    )


def _make_post_node(
    id="12345",
    name="DebugMaster",
    tagline="Debug your code 10x faster",
    description="Debugging is painful. We built DebugMaster to fix that.",
    slug="debugmaster",
    votes_count=150,
    comments_count=25,
    reviews_rating=4.2,
    created_at="2026-03-01T10:00:00Z",
    featured_at="2026-03-01T12:00:00Z",
    url="https://www.producthunt.com/posts/debugmaster",
    pricing_type="FREEMIUM",
    topics=None,
    comments=None,
):
    return {
        "id": id,
        "name": name,
        "tagline": tagline,
        "description": description,
        "slug": slug,
        "website": "https://debugmaster.io",
        "votesCount": votes_count,
        "commentsCount": comments_count,
        "reviewsRating": reviews_rating,
        "createdAt": created_at,
        "featuredAt": featured_at,
        "url": url,
        "pricingType": pricing_type,
        "topics": topics or {
            "edges": [
                {"node": {"name": "Developer Tools", "slug": "developer-tools"}},
            ]
        },
        "comments": comments or {
            "edges": [
                {"node": {"body": "Does it support Python?", "votesCount": 8, "isSpam": False}},
                {"node": {"body": "Great product!", "votesCount": 3, "isSpam": False}},
            ]
        },
    }


def _mock_graphql_resp(nodes, has_next=False):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "data": {
            "posts": {
                "pageInfo": {"hasNextPage": has_next, "endCursor": "cursor123"},
                "edges": [{"node": n} for n in nodes],
            }
        }
    }
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.anyio
async def test_collect_today():
    """Collect today's products."""
    node = _make_post_node()
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_mock_graphql_resp([node]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "today", "hot_limit": 40, "min_votes": 10
        })

    assert len(results) == 1
    post = results[0]
    assert post.source == "producthunt"
    assert post.source_id == "ph_12345"
    assert post.title == "DebugMaster — Debug your code 10x faster"
    assert post.score == 150
    assert post.community == "developer-tools"
    assert post.language == "en"
    assert "Debugging is painful" in post.content
    assert "FREEMIUM" in post.content


@pytest.mark.anyio
async def test_min_votes_filter():
    """Products below min_votes are excluded."""
    low = _make_post_node(id="1", votes_count=5, name="LowVote")
    high = _make_post_node(id="2", votes_count=50, name="HighVote")
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_mock_graphql_resp([low, high]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "today", "hot_limit": 40, "min_votes": 20
        })

    assert len(results) == 1
    assert results[0].source_id == "ph_2"


@pytest.mark.anyio
async def test_spam_comments_excluded():
    """Spam comments are filtered out."""
    node = _make_post_node(comments={
        "edges": [
            {"node": {"body": "Great!", "votesCount": 5, "isSpam": False}},
            {"node": {"body": "Buy cheap...", "votesCount": 0, "isSpam": True}},
        ]
    })
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_mock_graphql_resp([node]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "today", "hot_limit": 40, "min_votes": 10
        })

    assert len(results) == 1
    assert len(results[0].top_comments) == 1  # spam excluded


@pytest.mark.anyio
async def test_topic_collection():
    """Topic-based identifier passes topic to GraphQL."""
    node = _make_post_node()
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_post(url, **kwargs):
            body = kwargs.get("json", {})
            variables = body.get("variables", {})
            assert variables.get("topic") == "developer-tools"
            return _mock_graphql_resp([node])

        mock_client.post = mock_post
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "developer-tools", "hot_limit": 30, "min_votes": 10
        })

    assert len(results) == 1


@pytest.mark.anyio
async def test_http_error_returns_empty():
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=Exception("API error"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "today", "hot_limit": 40, "min_votes": 10
        })

    assert results == []
```

**Step 2: Run tests — expect FAIL**

Run: `cd backend && python -m pytest tests/collectors/test_producthunt_collector.py -v`

**Step 3: Implement ProductHuntCollector**

Create `backend/src/app/collectors/producthunt_collector.py`:

```python
import asyncio
import logging
from datetime import datetime, timezone, timedelta

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

PH_API_URL = "https://api.producthunt.com/v2/api/graphql"

PH_POSTS_QUERY = """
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
"""


class ProductHuntCollector(BaseCollector):
    """Collects product launches and comments from Product Hunt.

    source_config keys:
        identifier:  "today" | "featured" | topic slug (e.g. "developer-tools")
        hot_limit:   max posts (default 40)
        min_votes:   skip below this vote count (default 10)
        days_back:   days to look back for "today" mode (default 1)
    """

    def __init__(self, token: str, keyword_filter: KeywordFilter | None = None):
        self._token = token
        self._filter = keyword_filter

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def _graphql(self, client: httpx.AsyncClient, variables: dict) -> dict | None:
        try:
            resp = await client.post(
                PH_API_URL,
                headers=self._headers(),
                json={"query": PH_POSTS_QUERY, "variables": variables},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                logger.warning("Product Hunt rate limit hit, backing off 60s")
                await asyncio.sleep(60)
            else:
                logger.error(f"PH GraphQL HTTP error: {e}")
            return None
        except Exception as e:
            logger.error(f"PH GraphQL error: {e}")
            return None

    async def _fetch_posts(
        self, client: httpx.AsyncClient, limit: int,
        posted_after: str | None = None, topic: str | None = None,
    ) -> list[dict]:
        posts = []
        cursor = None
        page_size = min(20, limit)

        while len(posts) < limit:
            variables: dict = {"first": page_size, "order": "VOTES"}
            if cursor:
                variables["after"] = cursor
            if posted_after:
                variables["postedAfter"] = posted_after
            if topic:
                variables["topic"] = topic

            data = await self._graphql(client, variables)
            if not data:
                break

            page = data.get("data", {}).get("posts", {})
            edges = page.get("edges", [])
            if not edges:
                break

            posts.extend(e["node"] for e in edges if e.get("node"))

            page_info = page.get("pageInfo", {})
            if not page_info.get("hasNextPage"):
                break
            cursor = page_info.get("endCursor")
            await asyncio.sleep(0.2)

        return posts[:limit]

    def _build_content(self, node: dict) -> str:
        parts = []
        desc = (node.get("description") or "").strip()
        if desc:
            parts.append(f"Problem/Solution: {desc}")

        meta = []
        pricing = node.get("pricingType") or ""
        if pricing:
            meta.append(f"Pricing: {pricing}")
        rating = node.get("reviewsRating")
        if rating is not None:
            meta.append(f"Rating: {rating:.1f}/5")
        topics = [
            e["node"]["name"]
            for e in (node.get("topics") or {}).get("edges", [])
            if e.get("node")
        ]
        if topics:
            meta.append(f"Categories: {', '.join(topics)}")
        if node.get("featuredAt"):
            meta.append("Featured: yes")
        if meta:
            parts.append("Metadata: " + " | ".join(meta))

        return "\n".join(parts)

    def _build_comments(self, node: dict) -> list[dict]:
        comments = []
        for edge in (node.get("comments") or {}).get("edges", []):
            c = edge.get("node", {})
            if not c or c.get("isSpam"):
                continue
            body = (c.get("body") or "").strip()
            if not body:
                continue
            comments.append({
                "author": "",
                "body": body[:500],
                "score": c.get("votesCount", 0),
            })
        return comments

    def _get_community(self, node: dict, fallback: str) -> str:
        edges = (node.get("topics") or {}).get("edges", [])
        slugs = [
            e["node"]["slug"] for e in edges
            if e.get("node") and e["node"].get("slug")
        ]
        return slugs[0] if slugs else fallback

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 40)
        min_votes = source_config.get("min_votes", 10)
        days_back = source_config.get("days_back", 1)

        posted_after: str | None = None
        topic: str | None = None

        if identifier == "today":
            cutoff = datetime.now(timezone.utc) - timedelta(days=days_back)
            posted_after = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")
        elif identifier == "featured":
            cutoff = datetime.now(timezone.utc) - timedelta(days=7)
            posted_after = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            topic = identifier

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                raw_posts = await self._fetch_posts(
                    client, limit=limit, posted_after=posted_after, topic=topic
                )
        except Exception as e:
            logger.error(f"ProductHunt/{identifier}: fetch failed: {e}")
            return []

        results = []
        for node in raw_posts:
            votes = node.get("votesCount", 0)
            if votes < min_votes:
                continue

            title = f"{node.get('name', '')} — {node.get('tagline', '')}".strip(" —")
            content = self._build_content(node)
            comments = self._build_comments(node)

            if self._filter and not self._filter.should_keep(f"{title} {content}"):
                continue

            try:
                dt = datetime.fromisoformat(
                    node["createdAt"].replace("Z", "+00:00")
                )
                posted_at = dt.timestamp()
            except (ValueError, KeyError, AttributeError):
                posted_at = datetime.now(timezone.utc).timestamp()

            results.append(
                CollectedPost(
                    source="producthunt",
                    source_id=f"ph_{node.get('id', node.get('slug', ''))}",
                    community=self._get_community(node, fallback=identifier),
                    language="en",
                    title=title,
                    content=content,
                    top_comments=comments,
                    url=node.get("url") or f"https://www.producthunt.com/posts/{node.get('slug', '')}",
                    score=votes,
                    num_comments=node.get("commentsCount", 0),
                    author="",
                    posted_at=posted_at,
                )
            )

        logger.info(
            f"ProductHunt/{identifier}: {len(results)} posts collected "
            f"(min_votes={min_votes})"
        )
        return results
```

**Step 4: Run tests**

Run: `cd backend && python -m pytest tests/collectors/test_producthunt_collector.py -v`
Expected: All 5 tests PASS

**Step 5: Commit**

```bash
git add backend/src/app/collectors/producthunt_collector.py backend/tests/collectors/test_producthunt_collector.py
git commit -m "feat: add Product Hunt collector with GraphQL API and tests"
```

---

## Task 7: Register All Collectors in Pipeline Factory

**Files:**
- Modify: `backend/src/app/services/pipeline_factory.py`

**Step 1: Add imports and registrations**

In `backend/src/app/services/pipeline_factory.py`:

Add imports after the existing collector imports (after line 14):

```python
from app.collectors.github_collector import GitHubCollector
from app.collectors.stackoverflow_collector import StackOverflowCollector
from app.collectors.producthunt_collector import ProductHuntCollector
from app.collectors.devto_collector import DevToCollector
from app.collectors.lobsters_collector import LobstersCollector
```

In `_create_collectors()`, add after the Jike block (after line 101), before `return collectors`:

```python
    # --- New collectors ---

    collectors["github"] = GitHubCollector(
        token=settings.github_token,
        keyword_filter=en_filter,
    )

    collectors["stackoverflow"] = StackOverflowCollector(
        api_key=settings.stackoverflow_api_key,
        keyword_filter=en_filter,
    )

    if settings.producthunt_token:
        collectors["producthunt"] = ProductHuntCollector(
            token=settings.producthunt_token,
            keyword_filter=en_filter,
        )

    collectors["devto"] = DevToCollector(keyword_filter=en_filter)

    collectors["lobsters"] = LobstersCollector(keyword_filter=en_filter)
```

**Step 2: Run all tests**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests PASS

**Step 3: Commit**

```bash
git add backend/src/app/services/pipeline_factory.py
git commit -m "feat: register 5 new collectors in pipeline factory"
```

---

## Task 8: Add Default RSS Source Configurations

**Files:**
- Create: `backend/src/app/seeds/default_rss_sources.py`

This task creates a seed script that can be run to add the 5 new RSS source configs to the database. These use the existing `RSSCollector` — no new collector code needed.

**Step 1: Create seed script**

Create `backend/src/app/seeds/default_rss_sources.py`:

```python
"""Seed script to add default RSS data sources for Chinese content.

Run with: python -m app.seeds.default_rss_sources
"""

import asyncio
import uuid

from sqlalchemy import select

from app.models.database import async_session
from app.models.source import Source


DEFAULT_RSS_SOURCES = [
    {
        "platform": "rss",
        "name": "少数派",
        "identifier": "https://sspai.com/feed",
        "config": {"hot_limit": 30, "language": "zh"},
    },
    {
        "platform": "rss",
        "name": "IT之家",
        "identifier": "https://www.ithome.com/rss/",
        "config": {"hot_limit": 30, "language": "zh"},
    },
    {
        "platform": "rss",
        "name": "36kr",
        "identifier": "36kr/newsflash",
        "config": {"hot_limit": 30, "language": "zh"},
    },
    {
        "platform": "rss",
        "name": "虎嗅",
        "identifier": "huxiu/channel/104",
        "config": {"hot_limit": 30, "language": "zh"},
    },
    {
        "platform": "rss",
        "name": "掘金",
        "identifier": "juejin/trending/all/weekly",
        "config": {"hot_limit": 30, "language": "zh"},
    },
]


async def seed_rss_sources():
    """Add default RSS sources (skips if already exist)."""
    async with async_session() as session:
        added = 0
        for src in DEFAULT_RSS_SOURCES:
            # Check if already exists (global source, user_id=None)
            stmt = select(Source).where(
                Source.platform == src["platform"],
                Source.identifier == src["identifier"],
                Source.user_id.is_(None),
            )
            existing = (await session.execute(stmt)).scalar_one_or_none()
            if existing:
                print(f"  Skip (exists): {src['name']}")
                continue

            session.add(Source(
                id=uuid.uuid4(),
                user_id=None,
                platform=src["platform"],
                name=src["name"],
                identifier=src["identifier"],
                config=src["config"],
                tier=1,
                is_active=True,
            ))
            added += 1
            print(f"  Added: {src['name']}")

        await session.commit()
        print(f"\nDone: {added} new RSS sources added.")


if __name__ == "__main__":
    asyncio.run(seed_rss_sources())
```

**Step 2: Commit**

```bash
git add backend/src/app/seeds/default_rss_sources.py
git commit -m "feat: add seed script for 5 new RSS data sources"
```

---

## Task 9: Full Integration Smoke Test

**Files:**
- Create: `backend/tests/collectors/test_all_collectors_integration.py`

**Step 1: Write integration test**

This test verifies all collectors can be instantiated and produce the correct output shape:

```python
"""Smoke test: all collectors instantiate and produce valid CollectedPost objects."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.github_collector import GitHubCollector
from app.collectors.stackoverflow_collector import StackOverflowCollector
from app.collectors.producthunt_collector import ProductHuntCollector
from app.collectors.devto_collector import DevToCollector
from app.collectors.lobsters_collector import LobstersCollector
from app.collectors.hn_collector import HNCollector
from app.collectors.rss_collector import RSSCollector


def _en_filter():
    return KeywordFilter(
        positive=["frustrated", "pain point"],
        negative=["hiring"],
    )


def test_all_collectors_instantiate():
    """All collectors can be created without errors."""
    collectors = {
        "github": GitHubCollector(token="", keyword_filter=_en_filter()),
        "stackoverflow": StackOverflowCollector(api_key="", keyword_filter=_en_filter()),
        "producthunt": ProductHuntCollector(token="test", keyword_filter=_en_filter()),
        "devto": DevToCollector(keyword_filter=_en_filter()),
        "lobsters": LobstersCollector(keyword_filter=_en_filter()),
        "hn": HNCollector(keyword_filter=_en_filter()),
        "rss": RSSCollector(keyword_filter=_en_filter()),
    }
    assert len(collectors) == 7


def test_collected_post_has_metadata_extra():
    """CollectedPost supports metadata_extra field."""
    post = CollectedPost(
        source="test", source_id="t1", community="c",
        title="t", content="c", top_comments=[], url="http://x",
        score=0, num_comments=0, author="a", posted_at=0.0,
        metadata_extra={"key": "value"},
    )
    assert post.metadata_extra == {"key": "value"}


def test_collected_post_metadata_extra_optional():
    """metadata_extra defaults to None for backward compatibility."""
    post = CollectedPost(
        source="test", source_id="t1", community="c",
        title="t", content="c", top_comments=[], url="http://x",
        score=0, num_comments=0, author="a", posted_at=0.0,
    )
    assert post.metadata_extra is None
```

**Step 2: Run integration test**

Run: `cd backend && python -m pytest tests/collectors/test_all_collectors_integration.py -v`
Expected: All 3 tests PASS

**Step 3: Run full test suite**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests PASS

**Step 4: Commit**

```bash
git add backend/tests/collectors/test_all_collectors_integration.py
git commit -m "test: add integration smoke test for all collectors"
```

---

## Summary

| Task | What | Files Changed | Tests |
|------|------|--------------|-------|
| 0 | CollectedPost + metadata_extra | base.py, raw_post_repo.py | 2 |
| 1 | Config settings | config.py, .env.example | 0 |
| 2 | Lobsters collector | lobsters_collector.py | 7 |
| 3 | Dev.to collector | devto_collector.py | 5 |
| 4 | Stack Overflow collector | stackoverflow_collector.py | 5 |
| 5 | GitHub collector | github_collector.py | 6 |
| 6 | Product Hunt collector | producthunt_collector.py | 5 |
| 7 | Pipeline factory registration | pipeline_factory.py | 0 (covered by existing) |
| 8 | RSS source seed script | seeds/default_rss_sources.py | 0 |
| 9 | Integration smoke test | test_all_collectors_integration.py | 3 |
| **Total** | | **12 files** | **33 tests** |
