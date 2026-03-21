import uuid
from datetime import date

import pytest

from tests.api.conftest import _make_report, _make_opportunity


@pytest.mark.anyio
async def test_list_reports_empty(client, mock_report_repo):
    mock_report_repo.list_reports.return_value = []
    response = await client.get("/api/v1/reports")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.anyio
async def test_list_reports_returns_summaries(client, mock_report_repo):
    report = _make_report()
    mock_report_repo.list_reports.return_value = [report]

    response = await client.get("/api/v1/reports")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == str(report.id)
    assert data[0]["report_date"] == str(report.report_date)
    assert "briefing" in data[0]
    assert "stats" in data[0]


@pytest.mark.anyio
async def test_list_reports_truncates_long_summary(client, mock_report_repo):
    long_summary = "A" * 300
    report = _make_report(briefing=long_summary)
    mock_report_repo.list_reports.return_value = [report]

    response = await client.get("/api/v1/reports")
    data = response.json()
    assert data[0]["briefing"].endswith("...")
    assert len(data[0]["briefing"]) == 203  # 200 chars + "..."


@pytest.mark.anyio
async def test_get_today_report_not_found(client, mock_report_repo):
    mock_report_repo.get_by_date.return_value = None
    mock_report_repo.list_reports.return_value = []

    response = await client.get("/api/v1/reports/today")
    assert response.status_code == 404
    assert "No reports available" in response.json()["detail"]


@pytest.mark.anyio
async def test_get_today_report_success(client, mock_report_repo, mock_opportunity_repo):
    opp = _make_opportunity()
    report = _make_report(high_priority_ids=[str(opp.id)], notable_ids=[], low_priority_ids=[])
    mock_report_repo.get_by_date.return_value = report
    mock_opportunity_repo.get_by_ids.return_value = [opp]

    response = await client.get("/api/v1/reports/today")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(report.id)
    assert data["briefing"] == report.briefing
    assert len(data["high_priority"]) == 1
    assert data["high_priority"][0]["title"] == "Test Opportunity"
    assert data["notable"] == []
    assert data["low_priority"] == []


@pytest.mark.anyio
async def test_get_report_by_date_success(client, mock_report_repo, mock_opportunity_repo):
    report = _make_report(
        report_date=date(2026, 2, 25),
        high_priority_ids=[],
        notable_ids=[],
        low_priority_ids=[],
    )
    mock_report_repo.get_by_date.return_value = report

    response = await client.get("/api/v1/reports/2026-02-25")
    assert response.status_code == 200
    data = response.json()
    assert data["report_date"] == "2026-02-25"


@pytest.mark.anyio
async def test_get_report_by_date_not_found(client, mock_report_repo):
    mock_report_repo.get_by_date.return_value = None

    response = await client.get("/api/v1/reports/2026-01-01")
    assert response.status_code == 404
