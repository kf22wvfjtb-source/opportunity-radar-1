from unittest.mock import AsyncMock, patch

import pytest

from app.collectors.ted_collector import TEDCollector


@pytest.mark.asyncio
async def test_collect_normalizes_ted_multilingual_notice():
    response = AsyncMock()
    response.json.return_value = {
        "notices": [{
            "publication-number": "123456-2026",
            "notice-title": {"eng": "Road maintenance"},
            "buyer-name": {"eng": ["City Council"]},
            "notice-type": "cn-standard",
            "publication-date": "2026-12-20+01:00",
            "deadline-receipt-tender-date-lot": ["2027-01-20"],
            "place-of-performance": {"eng": ["Tivat", "Montenegro"]},
            "estimated-value-proc": "125000",
            "estimated-value-cur-proc": "EUR",
            "buyer-country": "MNE",
            "classification-cpv": ["45233141"],
        }],
        "totalNoticeCount": 1,
        "iterationNextToken": None,
    }
    response.raise_for_status = lambda: None

    client = AsyncMock()
    client.__aenter__.return_value.post.return_value = response

    with patch("app.collectors.ted_collector.httpx.AsyncClient", return_value=client):
        posts = await TEDCollector().collect({"hot_limit": 500})

    assert len(posts) == 1
    post = posts[0]
    assert post.source_id == "ted_123456-2026"
    assert post.title == "Road maintenance"
    assert post.author == "City Council"
    assert "2027-01-20" in post.content
    assert "125000 EUR" in post.content
    assert post.metadata_extra["buyer_country"] == "MNE"
    assert post.metadata_extra["cpv"] == "45233141"


@pytest.mark.asyncio
async def test_collect_returns_empty_for_unexpected_response_shape():
    response = AsyncMock()
    response.json.return_value = {"items": []}
    response.raise_for_status = lambda: None
    client = AsyncMock()
    client.__aenter__.return_value.post.return_value = response

    with patch("app.collectors.ted_collector.httpx.AsyncClient", return_value=client):
        posts = await TEDCollector().collect({"hot_limit": 10})

    assert posts == []
