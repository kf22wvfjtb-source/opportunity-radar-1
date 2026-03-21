import pytest

from tests.api.conftest import _make_opportunity


@pytest.mark.anyio
async def test_list_trends_default(client, mock_opportunity_repo):
    """Default trends query should pass days=7, no direction filter."""
    opp = _make_opportunity(
        title="Trending Opp",
        trend_direction="rising",
        occurrence_count=5,
    )
    mock_opportunity_repo.list_trending.return_value = [opp]

    response = await client.get("/api/v1/trends")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["title"] == "Trending Opp"
    assert data[0]["trend_direction"] == "rising"

    from tests.api.conftest import TEST_USER_ID
    mock_opportunity_repo.list_trending.assert_called_once_with(
        user_id=TEST_USER_ID, days=7, direction=None, limit=20
    )


@pytest.mark.anyio
async def test_list_trends_with_direction_filter(client, mock_opportunity_repo):
    """Direction filter should be passed to repo."""
    mock_opportunity_repo.list_trending.return_value = []

    response = await client.get("/api/v1/trends?direction=rising")
    assert response.status_code == 200
    assert response.json() == []

    from tests.api.conftest import TEST_USER_ID
    mock_opportunity_repo.list_trending.assert_called_once_with(
        user_id=TEST_USER_ID, days=7, direction="rising", limit=20
    )


@pytest.mark.anyio
async def test_list_trends_custom_days_and_limit(client, mock_opportunity_repo):
    """Custom days and limit should be passed through."""
    mock_opportunity_repo.list_trending.return_value = []

    response = await client.get("/api/v1/trends?days=30&limit=5")
    assert response.status_code == 200

    from tests.api.conftest import TEST_USER_ID
    mock_opportunity_repo.list_trending.assert_called_once_with(
        user_id=TEST_USER_ID, days=30, direction=None, limit=5
    )


@pytest.mark.anyio
async def test_list_trends_empty(client, mock_opportunity_repo):
    """No trending opportunities should return empty list."""
    mock_opportunity_repo.list_trending.return_value = []

    response = await client.get("/api/v1/trends")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.anyio
async def test_list_trends_serialization(client, mock_opportunity_repo):
    """Response should contain serialized opportunity fields."""
    opp = _make_opportunity(
        overall_score=8.5,
        occurrence_count=3,
        source_platforms={"reddit": 2, "hn": 1},
    )
    mock_opportunity_repo.list_trending.return_value = [opp]

    response = await client.get("/api/v1/trends")
    data = response.json()

    assert len(data) == 1
    item = data[0]
    assert "id" in item
    assert "title" in item
    assert "overall_score" in item
    assert "occurrence_count" in item
    assert "trend_direction" in item
    assert "source_platforms" in item
