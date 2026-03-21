import uuid

import pytest

from tests.api.conftest import _make_opportunity


@pytest.mark.anyio
async def test_list_opportunities_empty(client, mock_opportunity_repo):
    mock_opportunity_repo.list_opportunities.return_value = []
    response = await client.get("/api/v1/opportunities")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.anyio
async def test_list_opportunities_with_results(client, mock_opportunity_repo):
    opp = _make_opportunity()
    mock_opportunity_repo.list_opportunities.return_value = [opp]

    response = await client.get("/api/v1/opportunities")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["title"] == "Test Opportunity"
    assert data[0]["overall_score"] == 7.4
    assert data[0]["status"] == "new"


@pytest.mark.anyio
async def test_list_opportunities_with_filters(client, mock_opportunity_repo):
    mock_opportunity_repo.list_opportunities.return_value = []

    response = await client.get(
        "/api/v1/opportunities?category=SaaS&status=new&min_score=5.0&sort_by=pain_score&sort_desc=false&limit=10&offset=5"
    )
    assert response.status_code == 200
    from tests.api.conftest import TEST_USER_ID
    mock_opportunity_repo.list_opportunities.assert_called_once_with(
        user_id=TEST_USER_ID,
        category="SaaS",
        status="new",
        min_score=5.0,
        pain_type=None,
        platform=None,
        trend_direction=None,
        sort_by="pain_score",
        sort_desc=False,
        limit=10,
        offset=5,
    )


@pytest.mark.anyio
async def test_get_opportunity_not_found(client, mock_opportunity_repo):
    mock_opportunity_repo.get_by_id_for_user.return_value = None
    opp_id = uuid.uuid4()

    response = await client.get(f"/api/v1/opportunities/{opp_id}")
    assert response.status_code == 404


@pytest.mark.anyio
async def test_get_opportunity_success(client, mock_opportunity_repo):
    opp = _make_opportunity()
    mock_opportunity_repo.get_by_id_for_user.return_value = opp

    response = await client.get(f"/api/v1/opportunities/{opp.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(opp.id)
    assert data["category"] == "SaaS"
    assert data["pain_score"] == 8.0


@pytest.mark.anyio
async def test_update_opportunity_status_interested(
    client, mock_opportunity_repo, mock_feedback_repo
):
    from tests.api.conftest import TEST_USER_ID
    opp = _make_opportunity(status="interested")
    mock_opportunity_repo.update_status.return_value = opp

    response = await client.patch(
        f"/api/v1/opportunities/{opp.id}",
        json={"status": "interested", "reason": "Looks promising"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interested"
    # Verify feedback was created
    mock_feedback_repo.create.assert_called_once_with(
        opportunity_id=opp.id,
        action="interested",
        reason="Looks promising",
        user_id=TEST_USER_ID,
    )


@pytest.mark.anyio
async def test_update_opportunity_status_dismissed(
    client, mock_opportunity_repo, mock_feedback_repo
):
    opp = _make_opportunity(status="dismissed")
    mock_opportunity_repo.update_status.return_value = opp

    response = await client.patch(
        f"/api/v1/opportunities/{opp.id}",
        json={"status": "dismissed"},
    )
    assert response.status_code == 200
    mock_feedback_repo.create.assert_called_once()


@pytest.mark.anyio
async def test_update_opportunity_status_building_no_feedback(
    client, mock_opportunity_repo, mock_feedback_repo
):
    opp = _make_opportunity(status="building")
    mock_opportunity_repo.update_status.return_value = opp

    response = await client.patch(
        f"/api/v1/opportunities/{opp.id}",
        json={"status": "building"},
    )
    assert response.status_code == 200
    # No feedback for "building" status
    mock_feedback_repo.create.assert_not_called()


@pytest.mark.anyio
async def test_update_opportunity_not_found(client, mock_opportunity_repo):
    mock_opportunity_repo.update_status.return_value = None
    opp_id = uuid.uuid4()

    response = await client.patch(
        f"/api/v1/opportunities/{opp_id}",
        json={"status": "interested"},
    )
    assert response.status_code == 404
