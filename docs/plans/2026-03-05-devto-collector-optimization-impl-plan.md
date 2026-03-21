# Dev.to Collector Optimization — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Optimize the Dev.to collector to maximize signal-to-noise ratio by adding engagement filtering, article body fetching, and expanding to 11 high-value sources.

**Architecture:** Three-layer filtering within the existing collector class: (1) engagement threshold drops zero-interaction noise, (2) article body fetch via `/api/articles/{id}` provides full content for LLM analysis, (3) keyword filter runs on full text. Source configuration expanded from 3 to 11 tag-based sources.

**Tech Stack:** httpx (async HTTP), asyncio.Semaphore (rate limiting), existing BaseCollector/CollectedPost/KeywordFilter

---

### Task 1: Update collector — engagement filter + body fetch + identifier parsing

**Files:**
- Modify: `backend/src/app/collectors/devto_collector.py`

**Step 1: Write failing tests for engagement filter and body fetch**

In `backend/tests/collectors/test_devto_collector.py`, add these tests:

```python
@pytest.mark.anyio
async def test_engagement_filter_drops_zero_engagement():
    """Articles with zero reactions AND zero comments are dropped."""
    kept = _make_article(id=1, positive_reactions_count=2, comments_count=0)
    dropped = _make_article(id=2, positive_reactions_count=0, comments_count=0)
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([])
            if "/articles/" in url and "/articles?" not in url:
                # Body fetch for individual article
                article_id = int(url.split("/")[-1])
                body = "Full article body content for testing purposes here."
                return _mock_resp({"body_markdown": body})
            return _mock_resp([kept, dropped])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "discuss_daily", "hot_limit": 50,
            "min_reactions": 1,
        })

    assert len(results) == 1
    assert results[0].source_id == "devto_1"


@pytest.mark.anyio
async def test_engagement_filter_or_logic():
    """Articles pass if reactions OR comments meet threshold."""
    no_reactions_but_comments = _make_article(id=1, positive_reactions_count=0, comments_count=3)
    reactions_but_no_comments = _make_article(id=2, positive_reactions_count=5, comments_count=0)
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([])
            if "/articles/" in url and "/articles?" not in url:
                return _mock_resp({"body_markdown": "Body text."})
            return _mock_resp([no_reactions_but_comments, reactions_but_no_comments])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "discuss_daily", "hot_limit": 50,
            "min_reactions": 1, "min_comments": 2,
        })

    assert len(results) == 2


@pytest.mark.anyio
async def test_body_fetch_populates_content():
    """Article body is fetched via /articles/{id} and used as content."""
    article = _make_article(id=42, positive_reactions_count=5, comments_count=1)
    collector = DevToCollector()

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([])
            if "/articles/42" in url and "/articles?" not in url:
                return _mock_resp({"body_markdown": "# Full Article\n\nThis is the complete body."})
            return _mock_resp([article])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "discuss_daily", "hot_limit": 50,
            "min_reactions": 1,
        })

    assert len(results) == 1
    assert "Full Article" in results[0].content
    assert "complete body" in results[0].content


@pytest.mark.anyio
async def test_body_fetch_fallback_to_description():
    """If body fetch fails, fall back to description."""
    article = _make_article(
        id=99, positive_reactions_count=5, comments_count=1,
        description="Short description fallback"
    )
    collector = DevToCollector()

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([])
            if "/articles/99" in url and "/articles?" not in url:
                raise httpx.HTTPError("timeout")
            return _mock_resp([article])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "discuss_daily", "hot_limit": 50,
            "min_reactions": 1,
        })

    assert len(results) == 1
    assert results[0].content == "Short description fallback"


@pytest.mark.anyio
async def test_tag_identifier_uses_top_not_rising():
    """tag: identifiers use top parameter (default 1), not state:rising."""
    article = _make_article(tag_list=["startup"], positive_reactions_count=3)
    collector = DevToCollector()

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        captured_params = {}

        async def mock_get(url, **kwargs):
            if "/articles?" in url or url.endswith("/articles"):
                captured_params.update(kwargs.get("params", {}))
                return _mock_resp([article])
            if "/articles/" in url:
                return _mock_resp({"body_markdown": "Body"})
            return _mock_resp([])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        await collector.collect({
            "identifier": "tag:startup", "hot_limit": 50,
            "min_reactions": 1,
        })

    assert captured_params.get("tag") == "startup"
    assert captured_params.get("top") == 1
    assert "state" not in captured_params


@pytest.mark.anyio
async def test_tag_identifier_respects_top_override():
    """source_config 'top' overrides the default for tag: identifiers."""
    article = _make_article(tag_list=["saas"], positive_reactions_count=3)
    collector = DevToCollector()

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        captured_params = {}

        async def mock_get(url, **kwargs):
            if "/articles?" in url or url.endswith("/articles"):
                captured_params.update(kwargs.get("params", {}))
                return _mock_resp([article])
            if "/articles/" in url:
                return _mock_resp({"body_markdown": "Body"})
            return _mock_resp([])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        await collector.collect({
            "identifier": "tag:saas", "hot_limit": 40,
            "top": 3, "min_reactions": 1,
        })

    assert captured_params.get("top") == 3
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/collectors/test_devto_collector.py -v`
Expected: 6 new tests FAIL (methods/behavior not implemented)

**Step 3: Implement the collector changes**

Replace `backend/src/app/collectors/devto_collector.py` with:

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

# Mapping from named identifier to API params
IDENTIFIER_MAP = {
    "discuss_daily": {"tag": "discuss", "top": 1},
    "showdev": {"tag": "showdev", "top": 1},
}

MAX_BODY_LENGTH = 3000


def _strip_html(html: str) -> str:
    if not html:
        return ""
    clean = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", " ", clean).strip()


class DevToCollector(BaseCollector):
    """Collects articles and comments from Dev.to (Forem API).

    source_config keys:
        identifier:      "discuss_daily" | "showdev" | "tag:{name}"
        hot_limit:        max articles to fetch (default 50)
        min_reactions:    minimum positive_reactions_count (default 1)
        min_comments:     minimum comments_count (default 0)
                          Article passes if reactions >= min_reactions OR comments >= min_comments
        min_comments_for_fetch: minimum comments to fetch full comment list (default 5)
        top:              override 'top' API param for tag: identifiers (default 1)
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _parse_identifier(self, identifier: str, source_config: dict) -> dict:
        """Convert identifier to API query params."""
        if identifier in IDENTIFIER_MAP:
            return dict(IDENTIFIER_MAP[identifier])
        tag = identifier[4:] if identifier.startswith("tag:") else identifier
        top = source_config.get("top", 1)
        return {"tag": tag, "top": top}

    async def _fetch_article_body(
        self, client: httpx.AsyncClient, article_id: int, sem: asyncio.Semaphore
    ) -> str | None:
        """Fetch full article body via /articles/{id}."""
        async with sem:
            try:
                resp = await client.get(
                    f"{DEVTO_API}/articles/{article_id}",
                    headers={"User-Agent": "OpportunityRadar/0.1"},
                )
                resp.raise_for_status()
                data = resp.json()
                body = data.get("body_markdown", "")
                return body[:MAX_BODY_LENGTH] if body else None
            except Exception as e:
                logger.debug(f"Dev.to body fetch failed for article {article_id}: {e}")
                return None
            finally:
                await asyncio.sleep(0.35)

    async def _fetch_comments(
        self, client: httpx.AsyncClient, article_id: int, sem: asyncio.Semaphore
    ) -> list[dict]:
        """Fetch top-level comments for an article."""
        async with sem:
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
                        "score": 0,
                    }
                    for c in raw
                ]
            except Exception as e:
                logger.debug(f"Dev.to comments fetch failed for article {article_id}: {e}")
                return []
            finally:
                await asyncio.sleep(0.35)

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 50)
        min_reactions = source_config.get("min_reactions", 1)
        min_comments_threshold = source_config.get("min_comments", 0)
        min_comments_for_fetch = source_config.get("min_comments_for_fetch", 5)

        params = self._parse_identifier(identifier, source_config)

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # ── Phase 1: Fetch article list ─────────────────────────
                per_page = min(limit, 100)
                articles: list[dict] = []
                max_pages = 3

                for page in range(1, max_pages + 1):
                    page_params = {**params, "page": page, "per_page": per_page}
                    resp = await client.get(
                        f"{DEVTO_API}/articles",
                        params=page_params,
                        headers={"User-Agent": "OpportunityRadar/0.1"},
                    )
                    resp.raise_for_status()
                    batch = resp.json()

                    if not batch:
                        break

                    articles.extend(batch)
                    if len(articles) >= limit or len(batch) < per_page:
                        break

                    if page < max_pages:
                        await asyncio.sleep(0.5)

                articles = articles[:limit]

                # ── Phase 2: Engagement filter ──────────────────────────
                engaged = []
                skipped = 0
                for article in articles:
                    reactions = article.get("positive_reactions_count", 0)
                    comments = article.get("comments_count", 0)
                    if reactions >= min_reactions or comments >= min_comments_threshold:
                        engaged.append(article)
                    else:
                        skipped += 1

                if skipped:
                    logger.debug(
                        f"Dev.to/{identifier}: engagement filter dropped {skipped}/{len(articles)}"
                    )

                # ── Phase 3: Fetch bodies + comments concurrently ───────
                sem = asyncio.Semaphore(3)
                results: list[CollectedPost] = []

                for article in engaged:
                    # Fetch body
                    body = await self._fetch_article_body(client, article["id"], sem)
                    description = article.get("description", "")
                    content = body if body else description

                    title = article.get("title", "")
                    filter_text = f"{title} {content}"

                    if self._filter and not self._filter.should_keep(filter_text):
                        continue

                    # Fetch comments if engagement is high enough
                    comments: list[dict] = []
                    if article.get("comments_count", 0) >= min_comments_for_fetch:
                        comments = await self._fetch_comments(
                            client, article["id"], sem
                        )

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
                    f"(fetched {len(articles)}, engaged {len(engaged)}, "
                    f"after filter {len(results)})"
                )
                return results

        except Exception as e:
            logger.error(f"Dev.to/{identifier}: fetch failed: {e}")
            return []
```

**Step 4: Update existing tests to match new behavior**

The existing `test_collect_discuss_daily` and `test_tag_identifier` tests need updates because:
- The collector now calls `/articles/{id}` for body fetch
- `_parse_identifier` now takes `source_config` as second argument
- Default `min_reactions=1` means test articles need `positive_reactions_count >= 1`

Update `_make_article` default: keep `positive_reactions_count=45` (already passes).
Update mock_get functions to handle body fetch URLs.

In `test_collect_discuss_daily`, update mock_get:
```python
async def mock_get(url, **kwargs):
    if "/comments" in url:
        return _mock_resp([_make_comment()])
    if "/articles/" in url and "/articles?" not in url:
        return _mock_resp({"body_markdown": "Full body text for testing."})
    return _mock_resp([article])
```

In `test_tag_identifier`, update mock_get similarly and verify `top` param instead of `state`:
```python
async def mock_get(url, **kwargs):
    params = kwargs.get("params", {})
    if "/articles?" in url or (url.endswith("/articles") and "params" in kwargs):
        assert params.get("tag") == "productivity"
        assert params.get("top") == 1
    if "/comments" in url:
        return _mock_resp([])
    if "/articles/" in url and "/articles?" not in url:
        return _mock_resp({"body_markdown": "Body."})
    return _mock_resp([article])
```

In `test_negative_keyword_filters`, the article has `positive_reactions_count=45` by default from `_make_article`, so it passes engagement. But need to add body fetch mock. Also, the keyword filter now runs on body content, so the body must also contain the negative keyword or the title must (title is still in filter_text). Current test article has title="We're hiring frontend developers" which contains "hiring" — still matches negative filter. Add body fetch mock:
```python
async def mock_get(url, **kwargs):
    if "/articles/" in url and "/articles?" not in url:
        return _mock_resp({"body_markdown": "We are hiring."})
    return _mock_resp([article])
```

In `test_comments_fetched_for_high_engagement`, add body fetch mock and lower `min_comments_for_fetch` to 5 (new default):
```python
async def mock_get(url, **kwargs):
    if "/comments" in url:
        return _mock_resp(comments)
    if "/articles/" in url and "/articles?" not in url:
        return _mock_resp({"body_markdown": "Body text."})
    return _mock_resp([article])
```

**Step 5: Run all tests to verify they pass**

Run: `cd backend && python -m pytest tests/collectors/test_devto_collector.py -v`
Expected: All 11 tests PASS

**Step 6: Commit**

```bash
git add backend/src/app/collectors/devto_collector.py backend/tests/collectors/test_devto_collector.py
git commit -m "feat(devto): add engagement filter, body fetch, and fix tag identifier parsing"
```

---

### Task 2: Update seed sources — expand from 3 to 11 sources

**Files:**
- Modify: `backend/src/app/services/seed.py:108-114`

**Step 1: Update DEVTO_SOURCES**

Replace lines 108-114 in `seed.py`:

```python
# ── Dev.to ────────────────────────────────────────────────────────────────────

DEVTO_SOURCES = [
    # Retained — core discussion sources
    {"platform": "devto", "name": "Dev.to Discuss Daily", "identifier": "discuss_daily", "tier": 1, "config": {"hot_limit": 60, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Tag Help", "identifier": "tag:help", "tier": 1, "config": {"hot_limit": 60, "top": 3, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Show Dev", "identifier": "showdev", "tier": 1, "config": {"hot_limit": 60, "min_reactions": 1}},
    # High value — startup/indie/SaaS/opensource
    {"platform": "devto", "name": "Dev.to Startup", "identifier": "tag:startup", "tier": 1, "config": {"hot_limit": 50, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Build In Public", "identifier": "tag:buildinpublic", "tier": 1, "config": {"hot_limit": 50, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to SaaS", "identifier": "tag:saas", "tier": 1, "config": {"hot_limit": 40, "top": 3, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Open Source", "identifier": "tag:opensource", "tier": 1, "config": {"hot_limit": 50, "min_reactions": 1}},
    # Medium value — devtools/architecture/cli/performance
    {"platform": "devto", "name": "Dev.to DevTools", "identifier": "tag:devtools", "tier": 2, "config": {"hot_limit": 40, "top": 3, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Architecture", "identifier": "tag:architecture", "tier": 2, "config": {"hot_limit": 50, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to CLI", "identifier": "tag:cli", "tier": 2, "config": {"hot_limit": 30, "top": 3, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Performance", "identifier": "tag:performance", "tier": 2, "config": {"hot_limit": 40, "top": 3, "min_reactions": 1}},
]
```

**Step 2: Run seed test to verify no breakage**

Run: `cd backend && python -m pytest tests/services/test_seed.py -v`
Expected: PASS

**Step 3: Commit**

```bash
git add backend/src/app/services/seed.py
git commit -m "feat(devto): expand sources from 3 to 11 (startup, buildinpublic, saas, opensource, devtools, architecture, cli, performance)"
```

---

### Task 3: Live validation — run updated collector against real API

**Files:**
- Modify: `backend/scripts/test_devto_live.py`

**Step 1: Update the live test script to use new source configs**

Update `DEVTO_SOURCES` in the live test to match the new seed configs (all 11 sources with `min_reactions: 1`).

**Step 2: Run live test**

Run: `cd backend && source .venv/bin/activate && python scripts/test_devto_live.py`

**Step 3: Verify these acceptance criteria**

- [ ] Zero-engagement posts: < 5% (was 60%)
- [ ] Posts with body content (> 200 chars): > 80% (was 46% at 100 chars)
- [ ] Total posts after filter: 100+ per run across 11 sources
- [ ] No errors or timeouts
- [ ] tag:help posts are within 3 days (no 54-day-old posts)

**Step 4: Commit live test update**

```bash
git add backend/scripts/test_devto_live.py
git commit -m "test(devto): update live test for 11 sources with engagement filter"
```
