from unittest.mock import AsyncMock, patch

import pytest

from app.collectors.worldbank_collector import WorldBankProcurementCollector


@pytest.mark.asyncio
async def test_collect_maps_world_bank_procurement_notice():
    response = AsyncMock()
    response.json.return_value = {
        "procnotices": {
            "procnotice": [{
                "id": "WB-123",
                "bid_description": "Supply of medical equipment",
                "project_ctry_name": "Kenya",
                "contact_organization": "Ministry of Health",
                "submission_date": "2027-02-01T00:00:00Z",
                "noticedate": "20-Dec-2026",
                "notice_type": "Invitation for Bids",
            }]
        }
    }
    response.raise_for_status = lambda: None
    client = AsyncMock()
    client.__aenter__.return_value.get.return_value = response

    with patch("app.collectors.worldbank_collector.httpx.AsyncClient", return_value=client):
        posts = await WorldBankProcurementCollector().collect({"hot_limit": 500})

    assert len(posts) == 1
    post = posts[0]
    assert post.source_id == "worldbank_WB-123"
    assert post.title == "Supply of medical equipment"
    assert post.metadata_extra["country"] == "Kenya"
    assert post.metadata_extra["deadline"] == "2027-02-01"
    assert "Ministry of Health" in post.content


@pytest.mark.asyncio
async def test_collect_handles_unexpected_world_bank_response_shape():
    response = AsyncMock()
    response.json.return_value = {"unexpected": []}
    response.raise_for_status = lambda: None
    client = AsyncMock()
    client.__aenter__.return_value.get.return_value = response

    with patch("app.collectors.worldbank_collector.httpx.AsyncClient", return_value=client):
        posts = await WorldBankProcurementCollector().collect({"hot_limit": 10})

    assert posts == []
