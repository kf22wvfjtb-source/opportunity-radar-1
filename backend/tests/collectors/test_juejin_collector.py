"""Tests for JuejinCollector — all 3 modes + comments + quality filters."""

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.juejin_collector import JuejinCollector
from app.collectors.keyword_filter import KeywordFilter


# ── Helpers ──────────────────────────────────────────────────────────────────


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["Python", "工具", "自动化", "前端"],
        negative=["广告", "招聘"],
    )


def _make_api_response(items: list[dict]) -> MagicMock:
    """Standard Juejin API response for cate_feed."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"data": items}
    resp.raise_for_status = MagicMock()
    return resp


def _make_search_response(items: list[dict]) -> MagicMock:
    """Search API wraps articles in result_model."""
    data = [{"result_model": {"article_info": art}} for art in items]
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"data": data}
    resp.raise_for_status = MagicMock()
    return resp


def _make_hot_response(items: list[dict]) -> MagicMock:
    """Hot ranking API response (GET endpoint)."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"data": items}
    resp.raise_for_status = MagicMock()
    return resp


def _make_comment_response(comments: list[dict] | None = None) -> MagicMock:
    """Comment API response."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"data": comments or []}
    resp.raise_for_status = MagicMock()
    return resp


def _make_cate_item(
    article_id: str = "123456",
    title: str = "Python 工具测评",
    brief: str = "这是一篇关于Python工具的文章",
    view_count: int = 5000,
    digg_count: int = 100,
    comment_count: int = 20,
    collect_count: int = 30,
    user_name: str = "testdev",
    ctime: str = "1709280000",
    tags: list[str] | None = None,
) -> dict:
    """Build a cate_feed item (article_info + author_user_info + tags)."""
    return {
        "article_info": {
            "article_id": article_id,
            "title": title,
            "brief_content": brief,
            "ctime": ctime,
            "view_count": view_count,
            "digg_count": digg_count,
            "comment_count": comment_count,
            "collect_count": collect_count,
        },
        "author_user_info": {
            "user_name": user_name,
        },
        "tags": [{"tag_name": t} for t in (tags or ["Python"])],
    }


def _make_search_article(
    article_id: str = "900",
    title: str = "Python 自动化工具",
    brief: str = "搜索结果文章",
    view_count: int = 3000,
    digg_count: int = 50,
    comment_count: int = 10,
    collect_count: int = 15,
    ctime: str = "1709280000",
) -> dict:
    """Build a search result article_info dict (no author at search level)."""
    return {
        "article_id": article_id,
        "title": title,
        "brief_content": brief,
        "ctime": ctime,
        "view_count": view_count,
        "digg_count": digg_count,
        "comment_count": comment_count,
        "collect_count": collect_count,
    }


def _make_hot_item(
    content_id: str = "800",
    title: str = "Python 前端热门",
    brief: str = "热门文章简介",
    ctime: str = "1709280000",
    view: int = 10000,
    digg: int = 500,
    comment_count: int = 60,
    collect: int = 100,
    author_name: str = "hotdev",
) -> dict:
    """Build a hot ranking item (content + content_counter + author)."""
    return {
        "content": {
            "content_id": content_id,
            "title": title,
            "brief": brief,
            "ctime": ctime,
        },
        "content_counter": {
            "view": view,
            "digg": digg,
            "comment_count": comment_count,
            "collect": collect,
        },
        "author": {
            "name": author_name,
        },
    }


def _comment_data(body: str, user: str = "commenter", digg: int = 5) -> dict:
    """Build a single comment object for the comment API response."""
    return {
        "comment_info": {
            "comment_content": body,
            "digg_count": digg,
        },
        "user_info": {
            "user_name": user,
        },
    }


def _patch_client():
    """Context manager to patch httpx.AsyncClient and return the mock client."""
    return patch("app.collectors.juejin_collector.httpx.AsyncClient")


def _setup_mock_client(mock_cls):
    """Set up mock_cls to yield a mock_client via async context manager."""
    mock_client = AsyncMock()
    mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
    mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)
    return mock_client


# =============================================================================
# Mode 1: Category Feed (cate:) tests
# =============================================================================


@pytest.mark.anyio
async def test_cate_basic_with_comments():
    """Should parse cate_feed API and fetch comments for results."""
    collector = JuejinCollector(keyword_filter=_kf())

    items = [_make_cate_item()]
    comment = _comment_data("Great article!", "reviewer", 10)

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=[
            _make_api_response(items),              # cate_feed call
            _make_comment_response([comment]),       # comment fetch for article 123456
        ])

        results = await collector.collect({"identifier": "cate:frontend", "hot_limit": 10})

    assert len(results) == 1
    post = results[0]
    assert isinstance(post, CollectedPost)
    assert post.source == "juejin"
    assert post.source_id == "juejin_123456"
    assert post.score == 130  # digg(100) + collect(30)
    assert post.language == "zh"
    assert post.community == "juejin/frontend"
    assert len(post.top_comments) == 1
    assert post.top_comments[0]["body"] == "Great article!"
    assert post.top_comments[0]["author"] == "reviewer"
    assert post.top_comments[0]["score"] == 10


@pytest.mark.anyio
async def test_cate_field_mapping():
    """Verify detailed field mapping for cate_feed articles."""
    collector = JuejinCollector(keyword_filter=_kf())

    items = [
        _make_cate_item(
            article_id="999",
            title="前端自动化工具推荐",
            brief="详细的前端工具测评",
            view_count=8000,
            digg_count=200,
            comment_count=50,
            collect_count=80,
            user_name="frontdev",
            tags=["前端", "工具"],
        )
    ]

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=[
            _make_api_response(items),
            _make_comment_response([]),
        ])

        results = await collector.collect({"identifier": "cate:frontend"})

    post = results[0]
    assert post.author == "frontdev"
    assert post.community == "juejin/frontend"
    assert post.url == "https://juejin.cn/post/999"
    assert post.num_comments == 50
    assert post.score == 280  # digg(200) + collect(80)
    assert post.metadata_extra["views"] == 8000
    assert post.metadata_extra["collect"] == 80
    assert post.metadata_extra["tags"] == ["前端", "工具"]


@pytest.mark.anyio
async def test_cate_negative_filter():
    """Articles matching negative keywords should be excluded (no comment fetch)."""
    collector = JuejinCollector(keyword_filter=_kf())

    items = [_make_cate_item(title="招聘广告：Python开发", brief="我们在招聘")]

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        # Only cate_feed call — no comment calls because article is filtered out
        mock_client.post = AsyncMock(side_effect=[
            _make_api_response(items),
        ])

        results = await collector.collect({"identifier": "cate:backend"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_cate_api_failure():
    """API error should return empty list."""
    collector = JuejinCollector(keyword_filter=_kf())

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=Exception("API down"))

        results = await collector.collect({"identifier": "cate:frontend"})

    assert results == []


@pytest.mark.anyio
async def test_cate_unknown_category():
    """Unknown category should return empty list (no API call)."""
    collector = JuejinCollector(keyword_filter=_kf())
    results = await collector.collect({"identifier": "cate:nonexistent"})
    assert results == []


@pytest.mark.anyio
async def test_cate_max_age_filter():
    """Articles older than max_age_hours should be filtered out."""
    collector = JuejinCollector(keyword_filter=_kf())

    now = time.time()
    old_ctime = str(int(now - 50 * 3600))  # 50 hours ago
    fresh_ctime = str(int(now - 10 * 3600))  # 10 hours ago

    items = [
        _make_cate_item(article_id="old1", title="Python 旧文章", ctime=old_ctime),
        _make_cate_item(article_id="fresh1", title="Python 新文章", ctime=fresh_ctime),
    ]

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=[
            _make_api_response(items),
            _make_comment_response([]),  # comment for fresh1 only
        ])

        results = await collector.collect({
            "identifier": "cate:backend",
            "hot_limit": 20,
            "max_age_hours": 24,
        })

    assert len(results) == 1
    assert results[0].source_id == "juejin_fresh1"


@pytest.mark.anyio
async def test_cate_min_views_filter():
    """Articles with fewer views than min_views should be filtered out."""
    collector = JuejinCollector(keyword_filter=_kf())

    items = [
        _make_cate_item(article_id="low_views", title="Python 小文章", view_count=50),
        _make_cate_item(article_id="high_views", title="Python 热文章", view_count=5000),
    ]

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=[
            _make_api_response(items),
            _make_comment_response([]),  # comment for high_views only
        ])

        results = await collector.collect({
            "identifier": "cate:backend",
            "hot_limit": 20,
            "min_views": 100,
        })

    assert len(results) == 1
    assert results[0].source_id == "juejin_high_views"


# =============================================================================
# Mode 2: Search (search:) tests
# =============================================================================


@pytest.mark.anyio
async def test_search_mode_basic():
    """Search mode should query keyword, return results with comments."""
    collector = JuejinCollector(keyword_filter=_kf())

    articles = [
        _make_search_article(article_id="s1", title="Python 自动化测试"),
        _make_search_article(article_id="s2", title="Python 工具推荐"),
    ]
    comment1 = _comment_data("Very helpful!", "user1", 8)

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=[
            _make_search_response(articles),        # search query
            _make_comment_response([comment1]),      # comment for s1
            _make_comment_response([]),              # comment for s2
        ])

        results = await collector.collect({
            "identifier": "search:pain_points",
            "search_queries": ["Python 自动化"],
            "hot_limit": 30,
        })

    assert len(results) == 2
    assert results[0].source_id == "juejin_s1"
    assert results[0].community == "search:pain_points"
    assert results[0].url == "https://juejin.cn/post/s1"
    assert results[0].author == ""  # search API doesn't return author
    assert results[0].score == 65  # digg(50) + collect(15)
    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["body"] == "Very helpful!"

    assert results[1].source_id == "juejin_s2"
    assert len(results[1].top_comments) == 0


@pytest.mark.anyio
async def test_search_mode_dedup_across_queries():
    """Same article_id from 2 queries should yield only 1 result."""
    collector = JuejinCollector(keyword_filter=_kf())

    art1 = _make_search_article(article_id="dup1", title="Python 工具 A")
    art2 = _make_search_article(article_id="dup1", title="Python 工具 A")  # same id
    art3 = _make_search_article(article_id="uniq1", title="Python 工具 B")

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=[
            _make_search_response([art1]),           # query 1 returns dup1
            _make_search_response([art2, art3]),     # query 2 returns dup1 (skipped) + uniq1
            _make_comment_response([]),              # comment for dup1
            _make_comment_response([]),              # comment for uniq1
        ])

        results = await collector.collect({
            "identifier": "search:tools",
            "search_queries": ["query1", "query2"],
            "hot_limit": 30,
        })

    assert len(results) == 2
    ids = {r.source_id for r in results}
    assert ids == {"juejin_dup1", "juejin_uniq1"}


@pytest.mark.anyio
async def test_search_mode_no_queries():
    """Empty search_queries should return empty result without API call."""
    collector = JuejinCollector(keyword_filter=_kf())

    results = await collector.collect({
        "identifier": "search:empty",
        "search_queries": [],
    })

    assert results == []


@pytest.mark.anyio
async def test_search_mode_negative_filter():
    """Search results matching negative keywords should be filtered out."""
    collector = JuejinCollector(keyword_filter=_kf())

    articles = [
        _make_search_article(article_id="s10", title="招聘 Python 高级工程师"),
        _make_search_article(article_id="s11", title="Python 工具链优化"),
    ]

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=[
            _make_search_response(articles),
            _make_comment_response([]),  # comment for s11 only
        ])

        results = await collector.collect({
            "identifier": "search:dev",
            "search_queries": ["Python"],
            "hot_limit": 30,
        })

    assert len(results) == 1
    assert results[0].source_id == "juejin_s11"


# =============================================================================
# Mode 3: Hot Ranking (hot:) tests
# =============================================================================


@pytest.mark.anyio
async def test_hot_ranking_basic():
    """Hot ranking should parse different API structure and fetch comments."""
    collector = JuejinCollector(keyword_filter=_kf())

    hot_items = [
        _make_hot_item(
            content_id="h1",
            title="Python 前端热门趋势",
            brief="热门文章",
            view=15000,
            digg=800,
            comment_count=120,
            collect=200,
            author_name="topdev",
        ),
    ]
    comment = _comment_data("Trending!", "fan1", 20)

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.get = AsyncMock(return_value=_make_hot_response(hot_items))
        mock_client.post = AsyncMock(return_value=_make_comment_response([comment]))

        results = await collector.collect({
            "identifier": "hot:all",
            "hot_limit": 30,
        })

    assert len(results) == 1
    post = results[0]
    assert post.source_id == "juejin_h1"
    assert post.community == "juejin/hot/all"
    assert post.author == "topdev"
    assert post.score == 1000  # digg(800) + collect(200)
    assert post.num_comments == 120
    assert post.metadata_extra["views"] == 15000
    assert post.url == "https://juejin.cn/post/h1"
    assert len(post.top_comments) == 1
    assert post.top_comments[0]["body"] == "Trending!"
    assert post.top_comments[0]["score"] == 20


@pytest.mark.anyio
async def test_hot_ranking_unknown_category():
    """Unknown hot category should return empty list (no API call)."""
    collector = JuejinCollector(keyword_filter=_kf())

    results = await collector.collect({"identifier": "hot:nonexistent"})

    assert results == []


@pytest.mark.anyio
async def test_hot_ranking_dedup():
    """Hot ranking should dedup articles via _seen_ids."""
    collector = JuejinCollector(keyword_filter=_kf())

    hot_items = [
        _make_hot_item(content_id="hdup", title="Python 工具 重复"),
        _make_hot_item(content_id="hdup", title="Python 工具 重复"),  # same id
        _make_hot_item(content_id="huniq", title="Python 工具 唯一"),
    ]

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.get = AsyncMock(return_value=_make_hot_response(hot_items))
        mock_client.post = AsyncMock(return_value=_make_comment_response([]))

        results = await collector.collect({
            "identifier": "hot:ai",
            "hot_limit": 30,
        })

    assert len(results) == 2
    ids = {r.source_id for r in results}
    assert ids == {"juejin_hdup", "juejin_huniq"}


@pytest.mark.anyio
async def test_hot_ranking_negative_filter():
    """Hot ranking articles matching negative keywords should be excluded."""
    collector = JuejinCollector(keyword_filter=_kf())

    hot_items = [
        _make_hot_item(content_id="h10", title="招聘 Python 专家", brief="广告内容"),
        _make_hot_item(content_id="h11", title="Python 工具最佳实践"),
    ]

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.get = AsyncMock(return_value=_make_hot_response(hot_items))
        mock_client.post = AsyncMock(return_value=_make_comment_response([]))

        results = await collector.collect({
            "identifier": "hot:backend",
            "hot_limit": 30,
        })

    assert len(results) == 1
    assert results[0].source_id == "juejin_h11"


# =============================================================================
# Routing / Unknown identifier
# =============================================================================


@pytest.mark.anyio
async def test_unknown_identifier():
    """Unknown identifier prefix should return empty list."""
    collector = JuejinCollector(keyword_filter=_kf())
    results = await collector.collect({"identifier": "trending"})
    assert results == []


# =============================================================================
# Cross-mode dedup
# =============================================================================


@pytest.mark.anyio
async def test_cross_mode_dedup():
    """_seen_ids persists across calls, deduping across modes on same collector."""
    collector = JuejinCollector(keyword_filter=_kf())

    # First: cate mode adds article "shared1" to _seen_ids
    cate_items = [_make_cate_item(article_id="shared1", title="Python 工具 X")]

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=[
            _make_api_response(cate_items),
            _make_comment_response([]),
        ])
        results1 = await collector.collect({"identifier": "cate:backend", "hot_limit": 10})

    assert len(results1) == 1

    # Second: search mode returns same article_id "shared1" — should be deduped
    search_art = _make_search_article(article_id="shared1", title="Python 工具 X")

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=[
            _make_search_response([search_art]),
        ])
        results2 = await collector.collect({
            "identifier": "search:test",
            "search_queries": ["Python 工具"],
            "hot_limit": 30,
        })

    assert len(results2) == 0


# =============================================================================
# Comment parsing
# =============================================================================


@pytest.mark.anyio
async def test_comment_parsing_multiple():
    """Multiple comments should be parsed with author, body (truncated), and score."""
    collector = JuejinCollector(keyword_filter=_kf())

    items = [_make_cate_item(article_id="c1", title="Python 前端工具")]
    comments = [
        _comment_data("First comment", "user_a", 10),
        _comment_data("Second comment", "user_b", 3),
        _comment_data("", "user_c", 0),  # empty body — should be skipped
    ]

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)
        mock_client.post = AsyncMock(side_effect=[
            _make_api_response(items),
            _make_comment_response(comments),
        ])

        results = await collector.collect({"identifier": "cate:frontend", "hot_limit": 10})

    assert len(results) == 1
    # Empty body comments are excluded by the collector
    assert len(results[0].top_comments) == 2
    assert results[0].top_comments[0]["author"] == "user_a"
    assert results[0].top_comments[0]["body"] == "First comment"
    assert results[0].top_comments[1]["author"] == "user_b"


@pytest.mark.anyio
async def test_comment_fetch_failure_graceful():
    """If comment API fails, article should still be collected with empty comments."""
    collector = JuejinCollector(keyword_filter=_kf())

    items = [_make_cate_item(article_id="cf1", title="Python 前端工具")]

    with _patch_client() as mock_cls:
        mock_client = _setup_mock_client(mock_cls)

        # Build a failing response for comment fetch
        fail_resp = MagicMock()
        fail_resp.raise_for_status.side_effect = Exception("comment API down")

        mock_client.post = AsyncMock(side_effect=[
            _make_api_response(items),  # cate_feed succeeds
            fail_resp,                  # comment fetch fails
        ])

        results = await collector.collect({"identifier": "cate:frontend", "hot_limit": 10})

    assert len(results) == 1
    assert results[0].source_id == "juejin_cf1"
    assert results[0].top_comments == []
