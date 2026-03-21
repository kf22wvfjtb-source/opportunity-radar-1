from unittest.mock import AsyncMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.g2_collector import G2Collector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "slow"],
        negative=["hiring", "job posting"],
    )


def _make_review_html(reviews: list[dict]) -> str:
    """Build minimal HTML that matches G2 review parsing patterns."""
    parts = []
    for r in reviews:
        parts.append(f'<h3 class="review-title">{r.get("title", "")}</h3>')
        parts.append(f'<div>What do you dislike?<div>{r.get("dislike", "")}</div></div>')
        parts.append(f'<div>What do you like?<div>{r.get("like", "")}</div></div>')
        parts.append(f'<span data-rating="{r.get("rating", 3)}"></span>')
    return "\n".join(parts)


@pytest.mark.anyio
async def test_collect_product_basic():
    """Should parse product reviews and return CollectedPosts."""
    collector = G2Collector(keyword_filter=_kf())

    html = _make_review_html([
        {"title": "Slow and frustrating", "dislike": "Very slow loading times", "like": "Nice UI", "rating": "2"},
        {"title": "Decent tool", "dislike": "Some minor issues", "like": "Good features", "rating": "3"},
    ])

    with patch("app.collectors.g2_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "product/asana", "hot_limit": 10})

    assert len(results) == 2
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "g2"
    assert results[0].source_id.startswith("g2_")
    assert results[0].community == "g2/asana"


@pytest.mark.anyio
async def test_collect_product_field_mapping():
    """Verify field mapping for G2 reviews."""
    collector = G2Collector(keyword_filter=_kf())

    html = _make_review_html([
        {"title": "Frustrated with bugs", "dislike": "Too many bugs and crashes", "like": "Good concept", "rating": "1"},
    ])

    with patch("app.collectors.g2_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "product/notion"})

    assert len(results) == 1
    post = results[0]
    assert "Too many bugs" in post.content
    assert post.metadata_extra["rating"] == 1.0
    assert post.metadata_extra["cons"] == "Too many bugs and crashes"
    assert post.score == 80  # (5 - 1) * 20


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Reviews matching negative keywords should be excluded."""
    collector = G2Collector(keyword_filter=_kf())

    html = _make_review_html([
        {"title": "Job posting feature is bad", "dislike": "Hiring module is broken", "rating": "2"},
    ])

    with patch("app.collectors.g2_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "product/test"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_fetch_failure():
    """Failed page fetch should return empty list."""
    collector = G2Collector(keyword_filter=_kf())

    with patch("app.collectors.g2_collector.fetch_page", new_callable=AsyncMock, return_value=None):
        results = await collector.collect({"identifier": "product/asana"})

    assert results == []


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = G2Collector(keyword_filter=_kf())

    results = await collector.collect({"identifier": "unknown/test"})
    assert results == []


@pytest.mark.anyio
async def test_collect_category():
    """Should extract product links from category page and fetch reviews."""
    collector = G2Collector(keyword_filter=_kf())

    category_html = '<a href="/products/asana">Asana</a> <a href="/products/notion">Notion</a>'
    review_html = _make_review_html([
        {"title": "Frustrated with performance", "dislike": "Slow and painful", "rating": "2"},
    ])

    call_count = 0

    async def mock_fetch(url, **kwargs):
        nonlocal call_count
        call_count += 1
        if "categories" in url:
            return category_html
        return review_html

    with patch("app.collectors.g2_collector.fetch_page", side_effect=mock_fetch):
        results = await collector.collect({"identifier": "category/crm", "hot_limit": 10})

    assert len(results) >= 1
    assert results[0].source == "g2"
