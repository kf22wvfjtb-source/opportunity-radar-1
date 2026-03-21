from unittest.mock import AsyncMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.trustradius_collector import TrustRadiusCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "slow"],
        negative=["hiring", "job posting"],
    )


def _make_review_html(reviews: list[dict]) -> str:
    """Build minimal HTML that matches TrustRadius review parsing patterns."""
    parts = []
    for r in reviews:
        title = r.get("title", "")
        pros = r.get("pros", [])
        cons = r.get("cons", [])
        text = r.get("text", "")
        rating = r.get("rating", 8)

        pros_li = "".join(f"<li>{p}</li>" for p in pros)
        cons_li = "".join(f"<li>{c}</li>" for c in cons)

        parts.append(f'''
        <div class="ReviewNew_article__IlReR">
            <h3>{title}</h3>
            <div class="ReviewAnswer_pros-list__LQAhd"><ul>{pros_li}</ul></div>
            <div class="ReviewAnswer_cons-list__D1nzI"><ul>{cons_li}</ul></div>
            <div class="question-text">{text}</div>
            <span data-rating="{rating}"></span>
        </div>
        ''')
    # End marker for regex splitting
    parts.append('<div class="ReviewsBody_reviews-list-body__eJtjq"></div>')
    return "\n".join(parts)


@pytest.mark.anyio
async def test_collect_product_basic():
    """Should parse product reviews and return CollectedPosts."""
    collector = TrustRadiusCollector(keyword_filter=_kf())

    html = _make_review_html([
        {
            "title": "Slow and frustrating tool",
            "pros": ["Nice UI"],
            "cons": ["Very slow loading", "Crashes often"],
            "text": "Pain point for our team",
            "rating": "3",
        },
    ])

    with patch("app.collectors.trustradius_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "product/asana", "hot_limit": 10})

    assert len(results) == 1
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "trustradius"
    assert results[0].source_id.startswith("trustradius_")
    assert results[0].community == "trustradius/asana"


@pytest.mark.anyio
async def test_collect_field_mapping():
    """Verify field mapping for TrustRadius reviews."""
    collector = TrustRadiusCollector(keyword_filter=_kf())

    html = _make_review_html([
        {
            "title": "Frustrated with performance",
            "pros": ["Good concept"],
            "cons": ["Too slow", "Poor support"],
            "text": "We struggle with this daily",
            "rating": "2",
        },
    ])

    with patch("app.collectors.trustradius_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "product/notion"})

    assert len(results) == 1
    post = results[0]
    assert "Too slow" in post.content
    assert post.metadata_extra["rating"] == 2.0
    assert post.metadata_extra["rating_scale"] == 10
    assert post.score == 80  # (10 - 2) * 10


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Reviews matching negative keywords should be excluded."""
    collector = TrustRadiusCollector(keyword_filter=_kf())

    html = _make_review_html([
        {
            "title": "Job posting feature",
            "cons": ["Hiring module broken"],
            "rating": "4",
        },
    ])

    with patch("app.collectors.trustradius_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "product/test"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_fetch_failure():
    """Failed page fetch should return empty list."""
    collector = TrustRadiusCollector(keyword_filter=_kf())

    with patch("app.collectors.trustradius_collector.fetch_page", new_callable=AsyncMock, return_value=None):
        results = await collector.collect({"identifier": "product/asana"})

    assert results == []


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = TrustRadiusCollector(keyword_filter=_kf())

    results = await collector.collect({"identifier": "category/test"})
    assert results == []
