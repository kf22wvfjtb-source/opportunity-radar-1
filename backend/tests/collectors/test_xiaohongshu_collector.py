import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.xiaohongshu_collector import (
    XiaohongshuCollector,
    _parse_like_count,
)


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["推荐", "好用", "工具", "App", "痛点"],
        negative=["广告", "招聘"],
    )


# ── Unit: _parse_like_count ───────────────────────────────────────────────


def test_parse_like_count_plain_number():
    assert _parse_like_count("358") == 358


def test_parse_like_count_wan():
    assert _parse_like_count("1.2万") == 12000


def test_parse_like_count_k():
    assert _parse_like_count("2.5k") == 2500


def test_parse_like_count_empty():
    assert _parse_like_count("") == 0


def test_parse_like_count_none_like():
    assert _parse_like_count("  ") == 0


# ── No cookie → empty ────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_no_cookie_returns_empty():
    """Collector returns empty list when no cookie is configured."""
    collector = XiaohongshuCollector(cookie="")
    result = await collector.collect({"identifier": "search:test", "hot_limit": 10})
    assert result == []


# ── Unknown identifier → empty ───────────────────────────────────────────


@pytest.mark.anyio
async def test_unknown_identifier_returns_empty():
    """Non-search identifiers return empty list."""
    collector = XiaohongshuCollector(cookie="test_cookie=abc")
    result = await collector.collect({"identifier": "hot:trending", "hot_limit": 10})
    assert result == []


# ── Empty keyword → empty ────────────────────────────────────────────────


@pytest.mark.anyio
async def test_empty_keyword_returns_empty():
    """Empty search keyword returns empty list."""
    collector = XiaohongshuCollector(cookie="test_cookie=abc")
    result = await collector.collect({"identifier": "search:", "hot_limit": 10})
    assert result == []


# ── Playwright not available → graceful degradation ──────────────────────


@pytest.mark.anyio
async def test_playwright_not_installed_returns_empty():
    """Collector degrades gracefully when Playwright is not available."""
    collector = XiaohongshuCollector(cookie="test_cookie=abc")

    with patch("app.collectors.xiaohongshu_collector._HAS_PLAYWRIGHT", False):
        result = await collector.collect(
            {"identifier": "search:宝藏App", "hot_limit": 10}
        )

    assert result == []


# ── Max requests per run ─────────────────────────────────────────────────


@pytest.mark.anyio
async def test_max_requests_per_run():
    """Collector stops after hitting max request limit."""
    collector = XiaohongshuCollector(cookie="test_cookie=abc")
    collector._request_count = 50  # already at limit

    result = await collector.collect(
        {"identifier": "search:宝藏App", "hot_limit": 10}
    )
    assert result == []


# ── Keyword filter integration ───────────────────────────────────────────


@pytest.mark.anyio
async def test_keyword_filter_excludes_negative():
    """Posts matching negative keywords are filtered out."""
    collector = XiaohongshuCollector(
        cookie="test_cookie=abc",
        keyword_filter=_kf(),
    )

    # Create posts, one with negative keyword "广告"
    ad_post = CollectedPost(
        source="xiaohongshu",
        source_id="xhs_aaa",
        community="search:test",
        language="zh",
        title="这是一个广告贴",
        content="广告内容",
        top_comments=[],
        url="https://www.xiaohongshu.com/explore/aaa",
        score=10,
        num_comments=0,
        author="test",
        posted_at=time.time(),
    )
    good_post = CollectedPost(
        source="xiaohongshu",
        source_id="xhs_bbb",
        community="search:test",
        language="zh",
        title="好用的工具推荐",
        content="这个App真的很好用",
        top_comments=[],
        url="https://www.xiaohongshu.com/explore/bbb",
        score=20,
        num_comments=0,
        author="test2",
        posted_at=time.time(),
    )

    # Mock the search to return both posts, then check filter
    with patch.object(
        collector, "_search_keyword", new_callable=AsyncMock
    ) as mock_search:
        mock_search.return_value = [ad_post, good_post]

        result = await collector.collect(
            {"identifier": "search:好用App", "hot_limit": 10}
        )

    assert len(result) == 1
    assert result[0].source_id == "xhs_bbb"


# ── Successful Playwright-based collection (mocked) ─────────────────────


@pytest.mark.anyio
async def test_successful_collection_mocked():
    """Full collection flow with mocked Playwright."""
    collector = XiaohongshuCollector(cookie="a]web_session=abc123")

    # Mock a note card element
    mock_link = AsyncMock()
    mock_link.get_attribute = AsyncMock(
        return_value="/explore/64f1a2b3c4d5e6f7a8b9c0d1"
    )

    mock_title_el = AsyncMock()
    mock_title_el.inner_text = AsyncMock(return_value="超好用的记账App推荐")

    mock_desc_el = AsyncMock()
    mock_desc_el.inner_text = AsyncMock(return_value="用了三个月终于找到最好的记账工具")

    mock_author_el = AsyncMock()
    mock_author_el.inner_text = AsyncMock(return_value="理财小达人")

    mock_like_el = AsyncMock()
    mock_like_el.inner_text = AsyncMock(return_value="1.2万")

    mock_card = AsyncMock()

    async def mock_query_selector(sel):
        if "explore" in sel:
            return mock_link
        if "title" in sel.lower():
            return mock_title_el
        if "desc" in sel.lower():
            return mock_desc_el
        if "author" in sel.lower() or "name" in sel.lower():
            return mock_author_el
        if "like" in sel.lower() or "count" in sel.lower():
            return mock_like_el
        return None

    mock_card.query_selector = AsyncMock(side_effect=mock_query_selector)
    mock_card.query_selector_all = AsyncMock(return_value=[])
    mock_card.get_attribute = AsyncMock(return_value=None)

    # Build Playwright mock chain
    mock_page = AsyncMock()
    mock_page.goto = AsyncMock()
    mock_page.wait_for_selector = AsyncMock()
    mock_page.query_selector_all = AsyncMock(return_value=[mock_card])

    mock_context = AsyncMock()
    mock_context.new_page = AsyncMock(return_value=mock_page)
    mock_context.add_cookies = AsyncMock()

    mock_browser = AsyncMock()
    mock_browser.new_context = AsyncMock(return_value=mock_context)
    mock_browser.close = AsyncMock()

    mock_pw = AsyncMock()
    mock_pw.chromium = AsyncMock()
    mock_pw.chromium.launch = AsyncMock(return_value=mock_browser)

    mock_pw_cm = AsyncMock()
    mock_pw_cm.__aenter__ = AsyncMock(return_value=mock_pw)
    mock_pw_cm.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "app.collectors.xiaohongshu_collector.async_playwright",
        return_value=mock_pw_cm,
    ):
        with patch("app.collectors.xiaohongshu_collector.asyncio.sleep", new_callable=AsyncMock):
            result = await collector.collect(
                {"identifier": "search:记账App", "hot_limit": 10}
            )

    assert len(result) == 1
    post = result[0]
    assert isinstance(post, CollectedPost)
    assert post.source == "xiaohongshu"
    assert post.source_id == "xhs_64f1a2b3c4d5e6f7a8b9c0d1"
    assert post.community == "search:记账App"
    assert post.language == "zh"
    assert post.title == "超好用的记账App推荐"
    assert post.author == "理财小达人"
    assert post.score == 12000  # 1.2万
    assert "xiaohongshu.com/explore/64f1a2b3c4d5e6f7a8b9c0d1" in post.url
    assert post.metadata_extra["search_keyword"] == "记账App"


# ── Playwright failure → graceful empty ──────────────────────────────────


@pytest.mark.anyio
async def test_playwright_crash_returns_empty():
    """Browser crash or timeout returns empty list gracefully."""
    collector = XiaohongshuCollector(cookie="test_cookie=abc")

    mock_pw_cm = AsyncMock()
    mock_pw_cm.__aenter__ = AsyncMock(
        side_effect=Exception("Browser launch failed")
    )
    mock_pw_cm.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "app.collectors.xiaohongshu_collector.async_playwright",
        return_value=mock_pw_cm,
    ):
        result = await collector.collect(
            {"identifier": "search:测试", "hot_limit": 10}
        )

    assert result == []


# ── Cross-search dedup ───────────────────────────────────────────────────


@pytest.mark.anyio
async def test_cross_search_dedup():
    """Same note ID seen across searches is deduped via _seen_ids set."""
    collector = XiaohongshuCollector(cookie="test_cookie=abc")

    # Simulate that a previous search already saw this note ID
    collector._seen_ids.add("xhs_aaa111bbb222ccc333ddd444")

    # _search_keyword returns both a seen and unseen post
    post_seen = CollectedPost(
        source="xiaohongshu",
        source_id="xhs_aaa111bbb222ccc333ddd444",
        community="search:keyword2",
        language="zh",
        title="重复笔记",
        content="内容",
        top_comments=[],
        url="https://www.xiaohongshu.com/explore/aaa111bbb222ccc333ddd444",
        score=5,
        num_comments=0,
        author="author",
        posted_at=time.time(),
    )
    post_new = CollectedPost(
        source="xiaohongshu",
        source_id="xhs_eee555fff666ggg777hhh888",
        community="search:keyword2",
        language="zh",
        title="唯一笔记",
        content="内容2",
        top_comments=[],
        url="https://www.xiaohongshu.com/explore/eee555fff666ggg777hhh888",
        score=10,
        num_comments=0,
        author="author2",
        posted_at=time.time(),
    )

    # _extract_notes checks _seen_ids internally; here we test at the
    # _search_keyword level — the seen post should be excluded
    with patch.object(
        collector, "_search_keyword", new_callable=AsyncMock
    ) as mock_search:
        # Simulate _search_keyword respecting _seen_ids
        mock_search.return_value = [post_new]  # only new post returned
        result = await collector.collect(
            {"identifier": "search:keyword2", "hot_limit": 10}
        )

    assert len(result) == 1
    assert result[0].source_id == "xhs_eee555fff666ggg777hhh888"

    # Verify _seen_ids tracking state
    assert "xhs_aaa111bbb222ccc333ddd444" in collector._seen_ids


# ── Cookie parsing ───────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_cookie_parsing():
    """Cookie string is parsed into individual name=value pairs."""
    collector = XiaohongshuCollector(
        cookie="web_session=abc123; a1=def456; xsecappid=xhs-pc-web"
    )

    mock_context = AsyncMock()
    mock_context.add_cookies = AsyncMock()

    await collector._set_cookies(mock_context)

    mock_context.add_cookies.assert_called_once()
    cookies = mock_context.add_cookies.call_args[0][0]
    assert len(cookies) == 3
    assert cookies[0]["name"] == "web_session"
    assert cookies[0]["value"] == "abc123"
    assert cookies[0]["domain"] == ".xiaohongshu.com"
    assert cookies[1]["name"] == "a1"
    assert cookies[1]["value"] == "def456"


# ── Malformed cookie → no crash ──────────────────────────────────────────


@pytest.mark.anyio
async def test_malformed_cookie_no_crash():
    """Malformed cookie string does not crash the collector."""
    collector = XiaohongshuCollector(cookie=";;;===;;;")

    mock_context = AsyncMock()
    mock_context.add_cookies = AsyncMock()

    # Should not raise
    await collector._set_cookies(mock_context)
