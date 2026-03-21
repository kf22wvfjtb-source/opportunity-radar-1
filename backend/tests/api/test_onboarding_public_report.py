import uuid
from datetime import date

import pytest

from tests.api.conftest import _make_report, _make_opportunity


@pytest.mark.anyio
async def test_public_report_returns_latest(client, mock_report_repo, mock_opportunity_repo):
    """GET /onboarding/public-report returns the latest public report."""
    opp = _make_opportunity(title="Test Public Opportunity")
    report = _make_report(
        report_date=date.today(),
        briefing="Today's market overview",
        high_priority_ids=[str(opp.id)],
        notable_ids=[],
        low_priority_ids=[],
    )
    mock_report_repo.get_latest_public_report.return_value = report
    mock_opportunity_repo.get_by_ids.return_value = [opp]

    response = await client.get("/api/v1/onboarding/public-report")
    assert response.status_code == 200
    data = response.json()
    assert data["report_date"] == str(date.today())
    assert len(data["high_priority"]) == 1
    assert data["high_priority"][0]["title"] == "Test Public Opportunity"
    assert data["is_public"] is True


@pytest.mark.anyio
async def test_public_report_falls_back_to_any_report(client, mock_report_repo, mock_opportunity_repo):
    """GET /onboarding/public-report falls back to latest any-user report."""
    opp = _make_opportunity(title="User Opportunity")
    report = _make_report(
        high_priority_ids=[str(opp.id)],
        notable_ids=[],
        low_priority_ids=[],
    )
    mock_report_repo.get_latest_public_report.return_value = None
    mock_report_repo.list_reports.return_value = [report]
    mock_opportunity_repo.get_by_ids.return_value = [opp]

    response = await client.get("/api/v1/onboarding/public-report")
    assert response.status_code == 200
    data = response.json()
    assert data["is_public"] is True


@pytest.mark.anyio
async def test_public_report_404_when_none(client, mock_report_repo):
    """GET /onboarding/public-report returns 404 when no reports exist."""
    mock_report_repo.get_latest_public_report.return_value = None
    mock_report_repo.list_reports.return_value = []

    response = await client.get("/api/v1/onboarding/public-report")
    assert response.status_code == 404
