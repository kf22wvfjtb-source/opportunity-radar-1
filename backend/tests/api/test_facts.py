import uuid
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_user_id, get_current_active_user
from app.api.deps import get_fact_repo, get_preference_repo


TEST_USER_ID = uuid.uuid4()


def _make_mock_user():
    """Create a mock User object for get_current_active_user override."""
    user = MagicMock()
    user.id = TEST_USER_ID
    user.language = "en"
    user.is_active = True
    return user


MOCK_USER = _make_mock_user()


def _make_fact(**overrides):
    """Create a mock UserFact object."""
    fact = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "user_id": TEST_USER_ID,
        "fact": "User prefers developer tools",
        "source": "learned",
        "category": None,
        "created_at": datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc),
        "last_reinforced_at": datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc),
        "evidence_count": 3,
        "contradict_count": 0,
        "evidence_refs": [{"action": "interested", "opportunity_title": "DevTool X"}],
        "is_active": True,
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(fact, k, v)
    return fact


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def mock_fact_repo():
    return AsyncMock()


@pytest.fixture
def mock_preference_repo():
    return AsyncMock()


@pytest.fixture
async def client(mock_fact_repo, mock_preference_repo):
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_current_active_user] = lambda: MOCK_USER
    app.dependency_overrides[get_fact_repo] = lambda: mock_fact_repo
    app.dependency_overrides[get_preference_repo] = lambda: mock_preference_repo

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_facts_empty(client, mock_fact_repo):
    mock_fact_repo.get_active_facts.return_value = []

    response = await client.get("/api/v1/facts")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.anyio
async def test_list_facts_returns_active_facts(client, mock_fact_repo):
    fact1 = _make_fact(fact="Likes SaaS products", evidence_count=5)
    fact2 = _make_fact(fact="Avoids crypto projects", source="stated", evidence_count=1)
    mock_fact_repo.get_active_facts.return_value = [fact1, fact2]

    response = await client.get("/api/v1/facts")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["fact"] == "Likes SaaS products"
    assert data[0]["evidence_count"] == 5
    assert data[0]["source"] == "learned"
    assert data[1]["fact"] == "Avoids crypto projects"
    assert data[1]["source"] == "stated"


@pytest.mark.anyio
async def test_create_facts(client, mock_fact_repo):
    created_facts = [
        _make_fact(fact="Solo developer looking for side projects", source="onboarding"),
        _make_fact(fact="Interested in AI applications", source="onboarding"),
    ]
    mock_fact_repo.create_many.return_value = created_facts

    response = await client.post(
        "/api/v1/facts",
        json={"facts": ["Solo developer looking for side projects", "Interested in AI applications"], "source": "onboarding"},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["fact"] == "Solo developer looking for side projects"

    # Verify create_many called with correct structure
    call_args = mock_fact_repo.create_many.call_args[0][0]
    assert len(call_args) == 2
    assert call_args[0]["user_id"] == TEST_USER_ID
    assert call_args[0]["source"] == "onboarding"


@pytest.mark.anyio
async def test_create_facts_strips_empty(client, mock_fact_repo):
    """Empty/whitespace-only facts should be filtered out."""
    mock_fact_repo.create_many.return_value = []

    response = await client.post(
        "/api/v1/facts",
        json={"facts": ["", "  ", "   "]},
    )
    assert response.status_code == 200
    assert response.json() == []
    mock_fact_repo.create_many.assert_not_called()


@pytest.mark.anyio
async def test_delete_fact_success(client, mock_fact_repo):
    fact_id = uuid.uuid4()
    mock_fact_repo.deactivate.return_value = True

    response = await client.delete(f"/api/v1/facts/{fact_id}")
    assert response.status_code == 200
    assert response.json() == {"status": "deleted"}
    mock_fact_repo.deactivate.assert_called_once_with(fact_id, TEST_USER_ID)


@pytest.mark.anyio
async def test_delete_fact_not_found(client, mock_fact_repo):
    fact_id = uuid.uuid4()
    mock_fact_repo.deactivate.return_value = False

    response = await client.delete(f"/api/v1/facts/{fact_id}")
    assert response.status_code == 404
