from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.echojs_collector import EchoJSCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["react", "vue", "typescript", "javascript"],
        negative=["spam", "nsfw"],
    )


def _make_api_response(news: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"news": news}
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.anyio
async def test_collect_latest_basic():
    """Should parse EchoJS API and return CollectedPosts."""
    collector = EchoJSCollector(keyword_filter=_kf())

    news = [
        {
            "id": 12345,
            "title": "Build a React component library with TypeScript",
            "url": "https://example.com/article",
            "up": 15,
            "comments": 3,
            "username": "jsdev",
            "ctime": 1709280000,
        },
    ]

    with patch("app.collectors.echojs_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(news))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "latest", "hot_limit": 10})

    assert len(results) == 1
    assert isinstance(results[0], CollectedPost)
    assert results[0].source == "echojs"
    assert results[0].source_id == "echojs_12345"
    assert results[0].score == 15
    assert results[0].num_comments == 3


@pytest.mark.anyio
async def test_collect_field_mapping():
    """Verify field mapping for EchoJS items."""
    collector = EchoJSCollector(keyword_filter=_kf())

    news = [
        {
            "id": 999,
            "title": "Vue 4 release notes and TypeScript improvements",
            "url": "https://example.com/vue4",
            "up": 42,
            "comments": 10,
            "username": "vuedev",
            "ctime": 1709280000,
        },
    ]

    with patch("app.collectors.echojs_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(news))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "top"})

    post = results[0]
    assert post.author == "vuedev"
    assert post.community == "echojs/top"
    assert post.url == "https://example.com/vue4"
    assert post.metadata_extra["echojs_url"] == "https://echojs.com/news/999"


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Items matching negative keywords should be excluded."""
    collector = EchoJSCollector(keyword_filter=_kf())

    news = [
        {
            "id": 1,
            "title": "spam nsfw content",
            "url": "https://spam.com",
            "up": 0,
            "comments": 0,
            "username": "spammer",
            "ctime": 0,
        },
    ]

    with patch("app.collectors.echojs_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(news))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "latest"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_api_failure():
    """API error should return empty list."""
    collector = EchoJSCollector(keyword_filter=_kf())

    with patch("app.collectors.echojs_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("API down"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "latest"})

    assert results == []


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = EchoJSCollector(keyword_filter=_kf())
    results = await collector.collect({"identifier": "hot"})
    assert results == []
