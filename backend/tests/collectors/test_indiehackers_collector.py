from unittest.mock import AsyncMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.indiehackers_collector import IndieHackersCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["build", "launch", "tool", "saas"],
        negative=["hiring", "job posting"],
    )


def _make_posts_html(posts: list[dict]) -> str:
    """Build minimal HTML that matches IndieHackers parsing patterns."""
    parts = ["<html><body>"]
    for p in posts:
        href = p.get("href", "/post/test-post")
        title = p.get("title", "Test Post")
        parts.append(f'<a href="{href}">{title}</a>')
    parts.append("</body></html>")
    return "\n".join(parts)


@pytest.mark.anyio
async def test_collect_trending_basic():
    """Should parse rendered posts and return CollectedPosts."""
    collector = IndieHackersCollector(keyword_filter=_kf())

    html = _make_posts_html([
        {"href": "/post/how-i-built-my-saas-tool", "title": "How I built my SaaS tool in 30 days"},
        {"href": "/product/acme?post=abc", "title": "Acme: We just launched our new tool for developers"},
    ])

    with patch("app.collectors.indiehackers_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "trending", "hot_limit": 10})

    assert len(results) == 2
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "indiehackers"
    assert results[0].source_id.startswith("ih_")


@pytest.mark.anyio
async def test_collect_product_post_parsing():
    """Product posts should extract product name and title."""
    collector = IndieHackersCollector(keyword_filter=_kf())

    html = _make_posts_html([
        {"href": "/product/myapp?post=xyz", "title": "MyApp: We just launched our SaaS tool"},
    ])

    with patch("app.collectors.indiehackers_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "trending"})

    assert len(results) == 1
    post = results[0]
    assert post.metadata_extra["product"] == "MyApp"
    assert "launched" in post.title.lower()


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Posts matching negative keywords should be excluded."""
    collector = IndieHackersCollector(keyword_filter=_kf())

    html = _make_posts_html([
        {"href": "/post/hiring-developers-job-posting", "title": "We are hiring developers - job posting for startups"},
    ])

    with patch("app.collectors.indiehackers_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "trending"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_fetch_failure():
    """Failed page fetch should return empty list."""
    collector = IndieHackersCollector(keyword_filter=_kf())

    with patch("app.collectors.indiehackers_collector.fetch_page", new_callable=AsyncMock, return_value=None):
        results = await collector.collect({"identifier": "trending"})

    assert results == []


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = IndieHackersCollector(keyword_filter=_kf())
    results = await collector.collect({"identifier": "category/test"})
    assert results == []
