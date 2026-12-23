from unittest.mock import AsyncMock, patch

import pytest

from app.collectors.sam_gov_collector import SAMGovCollector


@pytest.mark.asyncio
async def test_collect_maps_sam_gov_public_notice():
    response = AsyncMock()
    response.json.return_value = {
        "opportunitiesData": [{
            "noticeId": "abc123",
            "title": "Bridge rehabilitation",
            "department": "Department of Transportation",
            "postedDate": "2026-12-20",
            "responseDeadLine": "2027-01-20",
            "solicitationNumber": "DOT-2027-01",
            "type": "Solicitation",
            "placeOfPerformance": {"city": "Austin", "state": "Texas", "country": "USA"},
            "naicsCode": "237310",
        }]
    }
    response.raise_for_status = lambda: None
    client = AsyncMock()
    client.__aenter__.return_value.get.return_value = response

    with patch("app.collectors.sam_gov_collector.httpx.AsyncClient", return_value=client):
        posts = await SAMGovCollector(api_key="test-key").collect({"hot_limit": 2000})

    assert len(posts) == 1
    post = posts[0]
    assert post.source_id == "samgov_abc123"
    assert post.title == "Bridge rehabilitation"
    assert "2027-01-20" in post.content
    assert post.metadata_extra["naics_code"] == "237310"


@pytest.mark.asyncio
async def test_collect_skips_without_api_key():
    posts = await SAMGovCollector().collect({"hot_limit": 10})
    assert posts == []
