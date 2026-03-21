import pytest

from tests.api.conftest import _make_preference


@pytest.mark.anyio
async def test_get_preferences_empty(client, mock_preference_repo):
    mock_preference_repo.get_current.return_value = None

    response = await client.get("/api/v1/preferences")
    assert response.status_code == 200
    data = response.json()
    assert data["user_stated_profile"] is None
    assert data["narrative_summary"] is None
    assert data["narrative_generated_at"] is None
    assert data["version"] == 0
    assert data["sample_size"] == 0
    assert data["fact_count"] == 0


@pytest.mark.anyio
async def test_get_preferences_with_data(client, mock_preference_repo, mock_fact_repo):
    pref = _make_preference()
    mock_preference_repo.get_current.return_value = pref
    mock_fact_repo.get_active_facts.return_value = [1, 2, 3]  # 3 mock facts

    response = await client.get("/api/v1/preferences")
    assert response.status_code == 200
    data = response.json()
    assert data["user_stated_profile"] == "I build SaaS tools"
    assert data["version"] == 3
    assert data["sample_size"] == 25
    assert data["category_weights"] == {"SaaS": 1.5}
    assert data["narrative_summary"] == "You are a SaaS developer focused on B2B tools."
    assert data["narrative_generated_at"] is not None
    assert data["fact_count"] == 3


@pytest.mark.anyio
async def test_update_stated_profile(client, mock_preference_repo):
    pref = _make_preference(version=4, user_stated_profile="I build developer tools")
    mock_preference_repo.update_stated_profile.return_value = pref

    response = await client.put(
        "/api/v1/preferences/stated",
        json={"profile": "I build developer tools"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["version"] == 4
    assert data["user_stated_profile"] == "I build developer tools"


@pytest.mark.anyio
async def test_learning_status_no_feedback(
    client, mock_preference_repo, mock_feedback_repo
):
    mock_preference_repo.get_current.return_value = None
    mock_feedback_repo.count_total.return_value = 0

    response = await client.get("/api/v1/preferences/learning-status")
    assert response.status_code == 200
    data = response.json()
    assert data["total_feedback"] == 0
    assert data["threshold"] == 20
    assert data["learning_active"] is False
    assert data["current_version"] == 0


@pytest.mark.anyio
async def test_learning_status_active(
    client, mock_preference_repo, mock_feedback_repo
):
    pref = _make_preference(version=5, sample_size=30)
    mock_preference_repo.get_current.return_value = pref
    mock_feedback_repo.count_total.return_value = 30

    response = await client.get("/api/v1/preferences/learning-status")
    assert response.status_code == 200
    data = response.json()
    assert data["total_feedback"] == 30
    assert data["learning_active"] is True
    assert data["current_version"] == 5
    assert data["sample_size"] == 30
