from unittest.mock import AsyncMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.capterra_collector import CapterraCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "slow"],
        negative=["hiring", "job posting"],
    )


def _make_review_html(reviews: list[dict]) -> str:
    """Build minimal HTML that matches Capterra review parsing patterns."""
    parts = []
    for r in reviews:
        parts.append(f'<h3 class="review-title">{r.get("title", "")}</h3>')
        parts.append(f'Cons<p>{r.get("cons", "")}</p>')
        parts.append(f'Pros<p>{r.get("pros", "")}</p>')
        parts.append(f'<span class="overall-rating">★ {r.get("rating", 3)} out of 5</span>')
    return "\n".join(parts)


def _make_category_html(product_links: list[str]) -> str:
    """Build minimal HTML for category page with product links."""
    parts = [f'<a href="/reviews/{i}/{slug}">Product</a>' for i, slug in enumerate(product_links, 1)]
    return "\n".join(parts)


@pytest.mark.anyio
async def test_collect_category_basic():
    """Should parse category page and reviews, return CollectedPosts."""
    collector = CapterraCollector(keyword_filter=_kf())

    category_html = _make_category_html(["test-tool"])
    review_html = _make_review_html([
        {"title": "Slow and frustrating", "cons": "Very slow performance", "pros": "Good design", "rating": "2"},
    ])

    call_count = 0

    async def mock_fetch(url, **kwargs):
        nonlocal call_count
        call_count += 1
        if "project-management" in url and "/reviews/" not in url:
            return category_html
        return review_html

    with patch("app.collectors.capterra_collector.fetch_page", side_effect=mock_fetch):
        results = await collector.collect({"identifier": "category/project-management-software", "hot_limit": 10})

    assert len(results) == 1
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "capterra"
    assert results[0].source_id.startswith("capterra_")


@pytest.mark.anyio
async def test_collect_field_mapping():
    """Verify field mapping for Capterra reviews."""
    collector = CapterraCollector(keyword_filter=_kf())

    category_html = _make_category_html(["pm-tool"])
    review_html = _make_review_html([
        {"title": "Frustrated with bugs", "cons": "Too many crashes", "pros": "Nice features", "rating": "1"},
    ])

    async def mock_fetch(url, **kwargs):
        if "/reviews/" not in url:
            return category_html
        return review_html

    with patch("app.collectors.capterra_collector.fetch_page", side_effect=mock_fetch):
        results = await collector.collect({"identifier": "category/pm"})

    assert len(results) == 1
    post = results[0]
    assert "crashes" in post.content
    assert post.metadata_extra["rating"] == 1.0
    assert post.metadata_extra["cons"] == "Too many crashes"
    assert post.score == 80  # (5 - 1) * 20


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Reviews matching negative keywords should be excluded."""
    collector = CapterraCollector(keyword_filter=_kf())

    category_html = _make_category_html(["hr-tool"])
    review_html = _make_review_html([
        {"title": "Bad hiring module", "cons": "Job posting is broken", "rating": "2"},
    ])

    async def mock_fetch(url, **kwargs):
        if "/reviews/" not in url:
            return category_html
        return review_html

    with patch("app.collectors.capterra_collector.fetch_page", side_effect=mock_fetch):
        results = await collector.collect({"identifier": "category/hr"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_fetch_failure():
    """Failed page fetch should return empty list."""
    collector = CapterraCollector(keyword_filter=_kf())

    with patch("app.collectors.capterra_collector.fetch_page", new_callable=AsyncMock, return_value=None):
        results = await collector.collect({"identifier": "category/pm"})

    assert results == []


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = CapterraCollector(keyword_filter=_kf())

    results = await collector.collect({"identifier": "product/test"})
    assert results == []
