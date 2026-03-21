# Juejin Collector Optimization Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Rewrite the Juejin collector from single-mode cate_feed to three-mode (Search + Hot Ranking + Cate Feed) with comment fetching and cross-mode dedup.

**Architecture:** The collector routes by identifier prefix (`search:*`, `hot:*`, `cate:*`) to three internal methods. All modes share a `_seen_ids` set for dedup and a common `_fetch_comments()` helper. Follows the same dual-mode pattern as HN collector (Firebase + Algolia).

**Tech Stack:** Python, httpx, asyncio, pytest with mock

**Design doc:** `docs/plans/2026-03-05-juejin-collector-optimization-design.md`

---

### Task 1: Rewrite collector — routing + shared helpers

**Files:**
- Modify: `backend/src/app/collectors/juejin_collector.py` (full rewrite)

**Step 1: Write the full collector rewrite**

Replace the entire file with:

```python
import asyncio
import logging
import time

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

JUEJIN_CATE_FEED_API = "https://api.juejin.cn/recommend_api/v1/article/recommend_cate_feed"
JUEJIN_SEARCH_API = "https://api.juejin.cn/search_api/v1/search"
JUEJIN_HOT_RANK_API = "https://api.juejin.cn/content_api/v1/content/article_rank"
JUEJIN_COMMENT_API = "https://api.juejin.cn/interact_api/v1/comment/list"

# Category IDs for Juejin
CATEGORY_IDS: dict[str, str] = {
    "backend": "6809637769959178254",
    "frontend": "6809637767543259144",
    "android": "6809635626879549454",
    "ios": "6809635626661445640",
    "ai": "6809637773935378440",
    "devtools": "6809637771511070734",
    "all": "1",
}


class JuejinCollector(BaseCollector):
    """Collector for Juejin (掘金) articles via public API.

    Three collection modes routed by identifier prefix:
      - "search:{group}"  → Search API with keyword queries (primary signal)
      - "hot:{category}"  → Hot ranking API (trend supplement)
      - "cate:{category}" → Category feed with quality filters (fresh content)

    All modes share cross-source dedup and comment fetching.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter
        self._seen_ids: set[str] = set()

    # ── Routing ────────────────────────────────────────────────────────────

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Route to the appropriate collection mode based on identifier prefix."""
        identifier = source_config["identifier"]
        if identifier.startswith("search:"):
            return await self._collect_search(source_config)
        elif identifier.startswith("hot:"):
            return await self._collect_hot_ranking(source_config)
        elif identifier.startswith("cate:"):
            return await self._collect_cate_feed(source_config)
        else:
            logger.warning(f"Unknown Juejin identifier: {identifier}")
            return []

    # ── Shared helpers ─────────────────────────────────────────────────────

    async def _fetch_comments(
        self, client: httpx.AsyncClient, article_id: str, sem: asyncio.Semaphore
    ) -> list[dict]:
        """Fetch top comments for an article."""
        async with sem:
            try:
                resp = await client.post(
                    JUEJIN_COMMENT_API,
                    json={
                        "item_id": article_id,
                        "item_type": 2,
                        "cursor": "0",
                        "limit": 10,
                        "sort": 0,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                comments = []
                for c in data.get("data", []) or []:
                    ci = c.get("comment_info", {})
                    ui = c.get("user_info", {})
                    body = ci.get("comment_content", "")
                    if body:
                        comments.append({
                            "author": ui.get("user_name", ""),
                            "body": body[:500],
                            "score": ci.get("digg_count", 0),
                        })
                return comments
            except Exception as e:
                logger.debug(f"Juejin comment fetch failed for {article_id}: {e}")
                return []
            finally:
                await asyncio.sleep(0.2)

    def _build_post(
        self,
        article_id: str,
        title: str,
        brief: str,
        author: str,
        posted_at: float,
        views: int,
        digg: int,
        comments_count: int,
        collect_count: int,
        tags: list[str],
        community: str,
        top_comments: list[dict],
    ) -> CollectedPost:
        """Build a CollectedPost from article fields."""
        return CollectedPost(
            source="juejin",
            source_id=f"juejin_{article_id}",
            community=community,
            language="zh",
            title=title,
            content=brief or title,
            top_comments=top_comments,
            url=f"https://juejin.cn/post/{article_id}",
            score=digg + collect_count,
            num_comments=comments_count,
            author=author,
            posted_at=posted_at,
            metadata_extra={
                "views": views,
                "digg": digg,
                "collect": collect_count,
                "tags": tags,
            },
        )

    def _parse_ctime(self, ctime: str) -> float:
        """Parse Juejin ctime string to unix timestamp."""
        if ctime:
            try:
                return float(ctime)
            except (ValueError, TypeError):
                pass
        return time.time()

    # ── Mode 1: Search API ─────────────────────────────────────────────────

    async def _collect_search(self, source_config: dict) -> list[CollectedPost]:
        """Collect via Search API with keyword queries.

        source_config expects:
            identifier: "search:{group}" (e.g. "search:pain_points")
            search_queries: list of keyword strings
            search_sort: sort type (0=relevance, 1=time, 2=hot). Default 2.
            hot_limit: max total results after dedup (default 30)
        """
        community = source_config["identifier"]
        queries = source_config.get("search_queries", [])
        sort_type = source_config.get("search_sort", 2)
        limit = source_config.get("hot_limit", 30)

        if not queries:
            logger.warning(f"Juejin search: no search_queries for {community}")
            return []

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Phase 1: Run keyword searches, dedup by article_id
                raw_articles: list[dict] = []

                for query in queries:
                    payload = {
                        "search_type": 2,
                        "key_word": query,
                        "sort_type": sort_type,
                        "limit": 20,
                        "cursor": "0",
                    }
                    try:
                        resp = await client.post(JUEJIN_SEARCH_API, json=payload)
                        resp.raise_for_status()
                        data = resp.json()
                        for item in data.get("data", []) or []:
                            rm = item.get("result_model", {})
                            art = rm.get("article_info", {})
                            aid = art.get("article_id", "")
                            if aid and aid not in self._seen_ids:
                                self._seen_ids.add(aid)
                                raw_articles.append(art)
                    except Exception as e:
                        logger.debug(f"Juejin search failed for '{query}': {e}")

                raw_articles = raw_articles[:limit]

                # Phase 2: Filter + fetch comments
                sem = asyncio.Semaphore(5)
                results: list[CollectedPost] = []

                for art in raw_articles:
                    title = art.get("title", "")
                    brief = art.get("brief_content", "") or ""

                    if self._filter and not self._filter.should_keep(f"{title} {brief}"):
                        continue

                    article_id = art.get("article_id", "")
                    comments = await self._fetch_comments(client, article_id, sem)

                    results.append(self._build_post(
                        article_id=article_id,
                        title=title,
                        brief=brief,
                        author="",  # search API doesn't return author in article_info
                        posted_at=self._parse_ctime(art.get("ctime", "")),
                        views=art.get("view_count", 0),
                        digg=art.get("digg_count", 0),
                        comments_count=art.get("comment_count", 0),
                        collect_count=art.get("collect_count", 0),
                        tags=[],  # search API doesn't return tags
                        community=community,
                        top_comments=comments,
                    ))

                logger.info(
                    f"Juejin/{community}: {len(results)} articles collected "
                    f"from {len(queries)} queries ({len(raw_articles)} raw)"
                )
                return results

        except Exception as e:
            logger.error(f"Juejin search collection failed for {community}: {e}")
            return []

    # ── Mode 2: Hot Ranking API ────────────────────────────────────────────

    async def _collect_hot_ranking(self, source_config: dict) -> list[CollectedPost]:
        """Collect from Hot Ranking API.

        source_config expects:
            identifier: "hot:{category}" (e.g. "hot:all", "hot:ai")
            hot_limit: max articles (default 30)
        """
        identifier = source_config["identifier"]
        category = identifier[len("hot:"):]
        category_id = CATEGORY_IDS.get(category)
        limit = source_config.get("hot_limit", 30)

        if not category_id:
            logger.warning(f"Unknown Juejin hot category: {category}")
            return []

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(
                    JUEJIN_HOT_RANK_API,
                    params={"category_id": category_id, "type": "hot"},
                )
                resp.raise_for_status()
                data = resp.json()

                items = data.get("data", []) or []
                sem = asyncio.Semaphore(5)
                results: list[CollectedPost] = []

                for item in items[:limit]:
                    content = item.get("content", {})
                    counter = item.get("content_counter", {})
                    author_info = item.get("author", {})

                    content_id = str(content.get("content_id", ""))
                    if not content_id or content_id in self._seen_ids:
                        continue
                    self._seen_ids.add(content_id)

                    title = content.get("title", "")
                    brief = content.get("brief", "") or ""

                    if self._filter and not self._filter.should_keep(f"{title} {brief}"):
                        continue

                    comments = await self._fetch_comments(client, content_id, sem)

                    results.append(self._build_post(
                        article_id=content_id,
                        title=title,
                        brief=brief,
                        author=author_info.get("name", ""),
                        posted_at=self._parse_ctime(str(content.get("ctime", ""))),
                        views=counter.get("view", 0),
                        digg=counter.get("digg", 0),
                        comments_count=counter.get("comment_count", 0),
                        collect_count=counter.get("collect", 0),
                        tags=[],  # hot ranking returns tag_ids but not tag names
                        community=f"juejin/hot/{category}",
                        top_comments=comments,
                    ))

                logger.info(
                    f"Juejin/hot/{category}: {len(results)} articles collected "
                    f"(from {len(items)} ranked)"
                )
                return results

        except Exception as e:
            logger.error(f"Juejin hot ranking failed for {category}: {e}")
            return []

    # ── Mode 3: Category Feed (optimized) ──────────────────────────────────

    async def _collect_cate_feed(self, source_config: dict) -> list[CollectedPost]:
        """Collect from category feed with timeliness and engagement filters.

        source_config expects:
            identifier: "cate:{category}" (e.g. "cate:frontend")
            hot_limit: max articles (default 20)
            max_age_hours: skip articles older than this (default 0 = no filter)
            min_views: skip articles with fewer views (default 0 = no filter)
        """
        identifier = source_config["identifier"]
        category = identifier[len("cate:"):]
        category_id = CATEGORY_IDS.get(category)
        limit = source_config.get("hot_limit", 20)
        max_age_hours = source_config.get("max_age_hours", 0)
        min_views = source_config.get("min_views", 0)

        if not category_id:
            logger.warning(f"Unknown Juejin category: {category}")
            return []

        now = time.time()

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                payload = {
                    "sort_type": 200,
                    "cursor": "0",
                    "limit": min(limit, 20),
                    "id_type": 2,
                    "cate_id": category_id,
                }
                resp = await client.post(JUEJIN_CATE_FEED_API, json=payload)
                resp.raise_for_status()
                data = resp.json()

                items = data.get("data", [])
                if not isinstance(items, list):
                    logger.warning("Juejin cate_feed: unexpected response format")
                    return []

                sem = asyncio.Semaphore(5)
                results: list[CollectedPost] = []
                filtered_count = 0

                for item in items[:limit]:
                    article = item.get("article_info", {})
                    author_info = item.get("author_user_info", {})
                    tag_list = item.get("tags", [])

                    article_id = article.get("article_id", "")
                    if not article_id or article_id in self._seen_ids:
                        continue
                    self._seen_ids.add(article_id)

                    # Timeliness filter
                    posted_at = self._parse_ctime(article.get("ctime", ""))
                    if max_age_hours:
                        age_hours = (now - posted_at) / 3600
                        if age_hours > max_age_hours:
                            filtered_count += 1
                            continue

                    # Engagement filter
                    views = article.get("view_count", 0)
                    if min_views and views < min_views:
                        filtered_count += 1
                        continue

                    title = article.get("title", "")
                    brief = article.get("brief_content", "") or ""
                    tags = [t.get("tag_name", "") for t in tag_list if t.get("tag_name")]

                    if self._filter and not self._filter.should_keep(
                        f"{title} {brief} {' '.join(tags)}"
                    ):
                        continue

                    comments = await self._fetch_comments(client, article_id, sem)

                    digg = article.get("digg_count", 0)
                    comments_count = article.get("comment_count", 0)
                    collect_count = article.get("collect_count", 0)

                    results.append(self._build_post(
                        article_id=article_id,
                        title=title,
                        brief=brief,
                        author=author_info.get("user_name", ""),
                        posted_at=posted_at,
                        views=views,
                        digg=digg,
                        comments_count=comments_count,
                        collect_count=collect_count,
                        tags=tags,
                        community=f"juejin/{category}",
                        top_comments=comments,
                    ))

                logger.info(
                    f"Juejin/{category}: {len(results)} articles collected "
                    f"({filtered_count} filtered, from {len(items)} raw)"
                )
                return results

        except Exception as e:
            logger.error(f"Juejin cate_feed failed for {category}: {e}")
            return []
```

**Step 2: Run existing tests to verify they fail (expected — API structure changed)**

Run: `cd backend && python -m pytest tests/collectors/test_juejin_collector.py -v`
Expected: Tests should still pass for `cate:` mode since the cate_feed logic is preserved. Verify.

**Step 3: Commit**

```bash
git add backend/src/app/collectors/juejin_collector.py
git commit -m "feat(juejin): rewrite collector with 3-mode routing + comments

Add search API, hot ranking, and optimized cate_feed modes.
All modes share cross-source dedup and comment fetching."
```

---

### Task 2: Write tests for search mode

**Files:**
- Modify: `backend/tests/collectors/test_juejin_collector.py`

**Step 1: Add search mode test helpers and tests**

Add these at the end of the test file:

```python
def _make_search_response(items: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"data": items}
    resp.raise_for_status = MagicMock()
    return resp


def _make_search_item(
    article_id: str = "s001",
    title: str = "踩坑记录",
    brief: str = "这是一篇踩坑文章",
    view_count: int = 2000,
    digg_count: int = 15,
    comment_count: int = 5,
    collect_count: int = 10,
    ctime: str = "1709280000",
) -> dict:
    return {
        "result_model": {
            "article_info": {
                "article_id": article_id,
                "title": title,
                "brief_content": brief,
                "ctime": ctime,
                "view_count": view_count,
                "digg_count": digg_count,
                "comment_count": comment_count,
                "collect_count": collect_count,
            }
        }
    }


def _make_comment_response(comments: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"data": comments}
    resp.raise_for_status = MagicMock()
    return resp


def _make_comment(body: str = "真的太难用了", user_name: str = "user1", digg: int = 3) -> dict:
    return {
        "comment_info": {"comment_content": body, "digg_count": digg},
        "user_info": {"user_name": user_name},
    }


@pytest.mark.anyio
async def test_search_mode_basic():
    """Search mode should query keywords and return deduped results with comments."""
    collector = JuejinCollector(keyword_filter=_kf())

    search_items = [_make_search_item(), _make_search_item(article_id="s002", title="求推荐工具")]
    comment_items = [_make_comment()]

    with patch("app.collectors.juejin_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        # search returns items, comment API returns comments
        mock_client.post = AsyncMock(side_effect=[
            _make_search_response(search_items),  # first query
            _make_comment_response(comment_items),  # comments for s001
            _make_comment_response([]),  # comments for s002
        ])
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "search:pain_points",
            "search_queries": ["踩坑"],
            "search_sort": 2,
            "hot_limit": 30,
        })

    assert len(results) == 2
    assert results[0].source_id == "juejin_s001"
    assert results[0].community == "search:pain_points"
    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["body"] == "真的太难用了"


@pytest.mark.anyio
async def test_search_mode_dedup_across_queries():
    """Same article_id from different queries should be deduped."""
    collector = JuejinCollector(keyword_filter=_kf())

    items_q1 = [_make_search_item(article_id="dup1", title="工具踩坑")]
    items_q2 = [_make_search_item(article_id="dup1", title="工具踩坑")]  # same article

    with patch("app.collectors.juejin_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=[
            _make_search_response(items_q1),
            _make_search_response(items_q2),
            _make_comment_response([]),  # one comment fetch only
        ])
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "search:test",
            "search_queries": ["踩坑", "工具"],
            "hot_limit": 30,
        })

    assert len(results) == 1


@pytest.mark.anyio
async def test_search_mode_no_queries():
    """Search with no queries should return empty."""
    collector = JuejinCollector()
    results = await collector.collect({"identifier": "search:empty", "search_queries": []})
    assert results == []
```

**Step 2: Run search mode tests**

Run: `cd backend && python -m pytest tests/collectors/test_juejin_collector.py::test_search_mode_basic tests/collectors/test_juejin_collector.py::test_search_mode_dedup_across_queries tests/collectors/test_juejin_collector.py::test_search_mode_no_queries -v`
Expected: All PASS

**Step 3: Commit**

```bash
git add backend/tests/collectors/test_juejin_collector.py
git commit -m "test(juejin): add search mode tests with dedup and comments"
```

---

### Task 3: Write tests for hot ranking mode

**Files:**
- Modify: `backend/tests/collectors/test_juejin_collector.py`

**Step 1: Add hot ranking test helpers and tests**

```python
def _make_hot_response(items: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"data": items}
    resp.raise_for_status = MagicMock()
    return resp


def _make_hot_item(
    content_id: str = "h001",
    title: str = "前端工具推荐",
    brief: str = "这是一篇热门文章",
    view: int = 5000,
    digg: int = 100,
    comment_count: int = 20,
    collect: int = 30,
    author_name: str = "hotdev",
) -> dict:
    return {
        "content": {
            "content_id": content_id,
            "title": title,
            "brief": brief,
            "ctime": 0,
        },
        "content_counter": {
            "view": view,
            "digg": digg,
            "comment_count": comment_count,
            "collect": collect,
            "hot_rank": 2500,
        },
        "author": {"name": author_name},
    }


@pytest.mark.anyio
async def test_hot_ranking_basic():
    """Hot ranking mode should parse article_rank API response."""
    collector = JuejinCollector(keyword_filter=_kf())

    with patch("app.collectors.juejin_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_hot_response([_make_hot_item()]))
        mock_client.post = AsyncMock(return_value=_make_comment_response([_make_comment()]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot:all", "hot_limit": 30})

    assert len(results) == 1
    assert results[0].source_id == "juejin_h001"
    assert results[0].community == "juejin/hot/all"
    assert results[0].score == 130  # digg 100 + collect 30
    assert results[0].metadata_extra["views"] == 5000
    assert len(results[0].top_comments) == 1


@pytest.mark.anyio
async def test_hot_ranking_unknown_category():
    """Unknown hot category should return empty."""
    collector = JuejinCollector()
    results = await collector.collect({"identifier": "hot:unknown"})
    assert results == []
```

**Step 2: Run hot ranking tests**

Run: `cd backend && python -m pytest tests/collectors/test_juejin_collector.py::test_hot_ranking_basic tests/collectors/test_juejin_collector.py::test_hot_ranking_unknown_category -v`
Expected: All PASS

**Step 3: Commit**

```bash
git add backend/tests/collectors/test_juejin_collector.py
git commit -m "test(juejin): add hot ranking mode tests"
```

---

### Task 4: Update cate_feed tests for new quality filters

**Files:**
- Modify: `backend/tests/collectors/test_juejin_collector.py`

**Step 1: Update existing cate tests and add quality filter tests**

The existing `test_collect_cate_basic` and `test_collect_field_mapping` tests should still pass since the cate_feed API structure is preserved. Add new tests for the quality filters:

```python
@pytest.mark.anyio
async def test_cate_max_age_filter():
    """Cate feed should skip articles older than max_age_hours."""
    collector = JuejinCollector(keyword_filter=_kf())

    old_ctime = str(int(time.time()) - 100 * 3600)  # 100 hours ago
    items = [_make_item(ctime=old_ctime)]

    with patch("app.collectors.juejin_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_make_api_response(items))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "cate:frontend",
            "hot_limit": 10,
            "max_age_hours": 72,
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_cate_min_views_filter():
    """Cate feed should skip articles with views below min_views."""
    collector = JuejinCollector(keyword_filter=_kf())

    items = [_make_item(view_count=10)]  # below threshold

    with patch("app.collectors.juejin_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_make_api_response(items))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "cate:frontend",
            "hot_limit": 10,
            "min_views": 50,
        })

    assert len(results) == 0
```

Note: The existing `test_collect_cate_basic` will need a small update — the mock now needs to handle both the cate_feed POST and comment POST calls. Update the mock's `post` to use `side_effect` returning cate_feed response then comment response. If this is too complex for the existing test, the simplest fix is to make the mock return the cate response for the first call and an empty comment response for subsequent calls.

Update `test_collect_cate_basic`:
```python
@pytest.mark.anyio
async def test_collect_cate_basic():
    """Should parse Juejin cate_feed API and return CollectedPosts."""
    collector = JuejinCollector(keyword_filter=_kf())

    items = [_make_item()]

    with patch("app.collectors.juejin_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=[
            _make_api_response(items),  # cate_feed
            _make_comment_response([]),  # comments
        ])
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "cate:frontend", "hot_limit": 10})

    assert len(results) == 1
    assert isinstance(results[0], CollectedPost)
    assert results[0].source == "juejin"
    assert results[0].source_id == "juejin_123456"
    assert results[0].score == 130  # digg + collect
    assert results[0].language == "zh"
```

Similarly update `test_collect_field_mapping`, `test_collect_negative_filter` to include comment mock side_effect.

**Step 2: Run all tests**

Run: `cd backend && python -m pytest tests/collectors/test_juejin_collector.py -v`
Expected: All PASS

**Step 3: Commit**

```bash
git add backend/tests/collectors/test_juejin_collector.py
git commit -m "test(juejin): update cate tests for comment mocking + add quality filter tests"
```

---

### Task 5: Update seed sources

**Files:**
- Modify: `backend/src/app/services/seed.py` (lines 269-274)

**Step 1: Replace JUEJIN_SOURCES**

Replace the existing `JUEJIN_SOURCES` block (lines 269-274) with:

```python
JUEJIN_SOURCES = [
    # Search - pain points (primary signal)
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
    # Cate feed (optimized with quality filters)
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

**Step 2: Run seed tests to verify nothing breaks**

Run: `cd backend && python -m pytest tests/services/test_seed.py -v`
Expected: PASS (seed tests verify structure, not Juejin-specific logic)

**Step 3: Commit**

```bash
git add backend/src/app/services/seed.py
git commit -m "feat(juejin): update seed sources — 7 sources across 3 modes"
```

---

### Task 6: Live verification

**Step 1: Run the full test suite**

Run: `cd backend && python -m pytest tests/collectors/test_juejin_collector.py tests/services/test_seed.py -v`
Expected: All PASS

**Step 2: Run a live smoke test (manual)**

Run a quick Python script to test each mode against the real API:

```bash
cd backend && source .venv/bin/activate && python3 -c "
import asyncio
from app.collectors.juejin_collector import JuejinCollector

async def test():
    c = JuejinCollector()

    # Search mode
    posts = await c.collect({
        'identifier': 'search:pain_points',
        'search_queries': ['踩坑', '求推荐'],
        'search_sort': 2,
        'hot_limit': 5,
    })
    print(f'Search/pain_points: {len(posts)} posts')
    for p in posts[:2]:
        print(f'  [{p.score:>3}] {p.title[:50]}  comments={len(p.top_comments)}')

    # Hot ranking
    posts2 = await c.collect({'identifier': 'hot:all', 'hot_limit': 5})
    print(f'Hot/all: {len(posts2)} posts')
    for p in posts2[:2]:
        print(f'  [{p.score:>3}] {p.title[:50]}  comments={len(p.top_comments)}')

    # Cate feed
    posts3 = await c.collect({
        'identifier': 'cate:frontend',
        'hot_limit': 10,
        'max_age_hours': 72,
        'min_views': 50,
    })
    print(f'Cate/frontend (72h, views>=50): {len(posts3)} posts')
    for p in posts3[:2]:
        print(f'  [{p.score:>3}] {p.title[:50]}  comments={len(p.top_comments)}')

asyncio.run(test())
"
```

Expected: Each mode returns results with comments populated.

**Step 3: Final commit if any fixes needed**

```bash
git add -A
git commit -m "fix(juejin): address issues found in live verification"
```
