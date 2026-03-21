from datetime import date

import pytest
from unittest.mock import MagicMock

from tests.api.conftest import TEST_USER_ID


@pytest.mark.anyio
async def test_get_stats(
    client, mock_opportunity_repo, mock_feedback_repo, mock_report_repo
):
    # count is called 5 times with user_id kwarg:
    # total, interested, starred, building, dismissed, skipped
    mock_opportunity_repo.count.side_effect = [100, 10, 5, 5, 8, 2]
    mock_opportunity_repo.count_by_platform.return_value = {"reddit": 80, "hn": 15, "v2ex": 5}
    mock_feedback_repo.count_total.return_value = 25
    report = MagicMock()
    report.report_date = date(2026, 2, 27)
    mock_report_repo.list_reports.return_value = [report]

    response = await client.get("/api/v1/stats")
    assert response.status_code == 200
    data = response.json()
    assert data["total_opportunities"] == 100
    assert data["interested"] == 15  # 10 + 5 (interested + starred)
    assert data["building"] == 5
    assert data["dismissed"] == 10  # 8 + 2 (dismissed + skipped)
    assert data["total_feedback"] == 25
    assert data["latest_report_date"] == "2026-02-27"
    assert data["by_platform"] == {"reddit": 80, "hn": 15, "v2ex": 5}


@pytest.mark.anyio
async def test_get_stats_no_reports(
    client, mock_opportunity_repo, mock_feedback_repo, mock_report_repo
):
    mock_opportunity_repo.count.side_effect = [0, 0, 0, 0, 0, 0]
    mock_opportunity_repo.count_by_platform.return_value = {}
    mock_feedback_repo.count_total.return_value = 0
    mock_report_repo.list_reports.return_value = []

    response = await client.get("/api/v1/stats")
    assert response.status_code == 200
    data = response.json()
    assert data["total_opportunities"] == 0
    assert data["latest_report_date"] is None
    assert data["by_platform"] == {}
