import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.sspai_collector import SSPAICollector, _strip_html


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["效率", "工具", "自动化", "tool", "AI"],
        negative=["广告", "招聘"],
    )


def _make_article(
    article_id: int = 100,
    title: str = "AI 效率工具推荐",
    summary: str = "一篇关于效率工具的文章",
    like_count: int = 5,
    comment_count: int = 2,
    released_time: float | None = None,
    author_nickname: str = "测试作者",
    post_type: str = "article",
) -> dict:
    """Build a realistic SSPAI article dict."""
    return {
        "id": article_id,
        "title": title,
        "summary": summary,
        "like_count": like_count,
        "comment_count": comment_count,
        "released_time": released_time or time.time() - 3600,
        "author": {"nickname": author_nickname},
        "post_type": post_type,
    }


def _mock_response(data: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"data": data}
    resp.raise_for_status = MagicMock()
    return resp


def _mock_detail_response(body: str = "<p>Full body</p>", tags: list[dict] | None = None) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "data": {
            "body": body,
            "tags": tags or [{"title": "AI"}, {"title": "效率"}],
        }
    }
    resp.raise_for_status = MagicMock()
    return resp


# ── Unit: _strip_html ──────────────────────────────────────────────────────

def test_strip_html():
    assert _strip_html("<p>Hello <b>world</b></p>") == "Hello world"
    assert _strip_html("plain text") == "plain text"
    assert _strip_html("") == ""


# ── Tag mode ───────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_tag_basic():
    """Tag mode: parses tag API, correct field mapping (author populated, no view_count)."""
    collector = SSPAICollector(keyword_filter=_kf())
    articles = [_make_article(article_id=100, author_nickname="张三", like_count=3)]

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        # Tag API returns articles; no detail fetch (low engagement)
        mock_client.get = AsyncMock(return_value=_mock_response(articles))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "tag:效率工具", "hot_limit": 10, "max_age_hours": 168,
        })

    assert len(results) == 1
    post = results[0]
    assert isinstance(post, CollectedPost)
    assert post.source == "sspai"
    assert post.source_id == "sspai_100"
    assert post.author == "张三"
    assert post.community == "sspai/tag/效率工具"
    assert post.score == 3  # like_count
    assert "view_count" not in post.metadata_extra
    assert post.url == "https://sspai.com/post/100"


@pytest.mark.anyio
async def test_tag_pagination():
    """Tag mode: fetches 2 pages when limit > page size."""
    collector = SSPAICollector(keyword_filter=_kf())
    page1 = [_make_article(article_id=i, title=f"AI tool {i}") for i in range(1, 11)]
    page2 = [_make_article(article_id=i, title=f"AI tool {i}") for i in range(11, 16)]

    call_count = 0

    async def mock_get(url, params=None, **kwargs):
        nonlocal call_count
        call_count += 1
        if params and params.get("offset", 0) == 0:
            return _mock_response(page1)
        return _mock_response(page2)

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=mock_get)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "tag:AI", "hot_limit": 15, "max_age_hours": 168,
        })

    # Should have fetched 2 pages (tag API calls only, no detail enrichment for low engagement)
    assert call_count == 2
    assert len(results) == 15


@pytest.mark.anyio
async def test_tag_max_age_filter():
    """Tag mode: old articles are skipped."""
    collector = SSPAICollector(keyword_filter=_kf())
    now = time.time()
    articles = [
        _make_article(article_id=1, released_time=now - 3600),       # 1h ago — keep
        _make_article(article_id=2, released_time=now - 3600 * 200), # 200h ago — skip
    ]

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_response(articles))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "tag:效率工具", "hot_limit": 10, "max_age_hours": 168,
        })

    assert len(results) == 1
    assert results[0].source_id == "sspai_1"


@pytest.mark.anyio
async def test_tag_detail_enrichment():
    """Tag mode: high-like article gets body + tags from detail API."""
    collector = SSPAICollector(keyword_filter=_kf())
    articles = [_make_article(article_id=100, like_count=15)]

    async def mock_get(url, params=None, **kwargs):
        if "info/get" in url:
            return _mock_detail_response(
                body="<p>Detailed body about AI tools</p>",
                tags=[{"title": "AI"}, {"title": "Productivity"}],
            )
        return _mock_response(articles)

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=mock_get)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "tag:效率工具", "hot_limit": 10, "max_age_hours": 168,
        })

    assert len(results) == 1
    post = results[0]
    assert "Detailed body about AI tools" in post.content
    assert post.metadata_extra["tags"] == ["AI", "Productivity"]


@pytest.mark.anyio
async def test_tag_detail_skipped_low_engagement():
    """Tag mode: low-like article does NOT trigger detail fetch."""
    collector = SSPAICollector(keyword_filter=_kf())
    articles = [_make_article(article_id=100, like_count=2, comment_count=1)]

    get_urls: list[str] = []

    async def mock_get(url, params=None, **kwargs):
        get_urls.append(url)
        return _mock_response(articles)

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=mock_get)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "tag:效率工具", "hot_limit": 10, "max_age_hours": 168,
        })

    assert len(results) == 1
    # Only the tag API should be called, NOT the detail API
    assert not any("info/get" in u for u in get_urls)


# ── Matrix mode ────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_matrix_basic():
    """Matrix mode: parses matrix API correctly."""
    collector = SSPAICollector(keyword_filter=_kf())
    articles = [
        _make_article(article_id=200, title="Matrix AI 效率分享"),
        _make_article(article_id=201, title="Matrix 自动化工具"),
    ]

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_response(articles))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "matrix", "hot_limit": 30, "max_age_hours": 240,
        })

    assert len(results) == 2
    assert results[0].community == "sspai/matrix"
    assert results[1].source_id == "sspai_201"


@pytest.mark.anyio
async def test_matrix_max_age_filter():
    """Matrix mode: timeliness filter works."""
    collector = SSPAICollector(keyword_filter=_kf())
    now = time.time()
    articles = [
        _make_article(article_id=300, released_time=now - 3600),       # fresh
        _make_article(article_id=301, released_time=now - 3600 * 300), # 300h old — skip
    ]

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_response(articles))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "matrix", "hot_limit": 30, "max_age_hours": 240,
        })

    assert len(results) == 1
    assert results[0].source_id == "sspai_300"


# ── Home mode ──────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_home_basic():
    """Home mode: parses home API, caps at limit."""
    collector = SSPAICollector(keyword_filter=_kf())
    articles = [_make_article(article_id=400 + i, title=f"编辑推荐 AI tool {i}") for i in range(10)]

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_response(articles))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "home", "hot_limit": 10, "max_age_hours": 72,
        })

    assert len(results) == 10
    assert results[0].community == "sspai/home"


# ── Cross-mode dedup ──────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_cross_mode_dedup():
    """Article seen in tag mode is skipped in matrix mode."""
    collector = SSPAICollector(keyword_filter=_kf())

    shared_article = _make_article(article_id=500, title="共享 AI 效率文章")
    matrix_only = _make_article(article_id=501, title="Matrix 独有 AI 工具")

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        # First: tag mode collects article 500
        mock_client.get = AsyncMock(return_value=_mock_response([shared_article]))
        tag_results = await collector.collect({
            "identifier": "tag:效率工具", "hot_limit": 10, "max_age_hours": 168,
        })

        # Second: matrix mode sees both 500 and 501
        mock_client.get = AsyncMock(return_value=_mock_response([shared_article, matrix_only]))
        matrix_results = await collector.collect({
            "identifier": "matrix", "hot_limit": 30, "max_age_hours": 240,
        })

    assert len(tag_results) == 1
    assert tag_results[0].source_id == "sspai_500"
    assert len(matrix_results) == 1  # 500 deduped, only 501 remains
    assert matrix_results[0].source_id == "sspai_501"


# ── Negative keyword filter ───────────────────────────────────────────────

@pytest.mark.anyio
async def test_negative_keyword_filter():
    """Articles matching negative keywords are excluded."""
    collector = SSPAICollector(keyword_filter=_kf())
    articles = [
        _make_article(article_id=600, title="招聘广告：寻找AI开发者", summary="这是一个招聘帖子"),
        _make_article(article_id=601, title="AI 效率工具测评"),
    ]

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_response(articles))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "tag:AI", "hot_limit": 10, "max_age_hours": 168,
        })

    assert len(results) == 1
    assert results[0].source_id == "sspai_601"


# ── Error handling ─────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_unknown_identifier():
    """Unknown identifier returns empty list."""
    collector = SSPAICollector(keyword_filter=_kf())
    results = await collector.collect({"identifier": "trending"})
    assert results == []


@pytest.mark.anyio
async def test_api_failure():
    """API error returns empty list gracefully."""
    collector = SSPAICollector(keyword_filter=_kf())

    with patch("app.collectors.sspai_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("API down"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "tag:AI", "hot_limit": 10, "max_age_hours": 168,
        })

    assert results == []
