import uuid
from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_user_id
from app.api.deps import (
    get_opportunity_repo,
    get_opportunity_embedding_repo,
    get_embedding_provider,
)
from tests.api.conftest import _make_opportunity

TEST_USER_ID = uuid.uuid4()


@pytest.fixture
def mock_opportunity_repo():
    return AsyncMock()


@pytest.fixture
def mock_embedding_repo():
    return AsyncMock()


@pytest.fixture
def mock_embedding_provider():
    provider = MagicMock()
    provider.embed = AsyncMock(return_value=np.random.randn(1, 1024).astype(np.float32))
    return provider


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(mock_opportunity_repo, mock_embedding_repo, mock_embedding_provider):
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_opportunity_repo] = lambda: mock_opportunity_repo
    app.dependency_overrides[get_opportunity_embedding_repo] = lambda: mock_embedding_repo
    app.dependency_overrides[get_embedding_provider] = lambda: mock_embedding_provider

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_search_semantic(client, mock_embedding_repo, mock_opportunity_repo):
    """Semantic search returns opportunities ordered by similarity."""
    opp1 = _make_opportunity(id=uuid.uuid4(), title="AI Agent Builder", overall_score=90)
    opp2 = _make_opportunity(id=uuid.uuid4(), title="Invoice Tool", overall_score=70)

    mock_embedding_repo.search_similar.return_value = [
        (opp1.id, 0.15),
        (opp2.id, 0.45),
    ]
    mock_opportunity_repo.get_by_ids.return_value = [opp1, opp2]

    response = await client.get("/api/v1/opportunities/search?q=AI+Agent&limit=30")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    assert len(data["items"]) == 2
    assert data["items"][0]["title"] == "AI Agent Builder"
    assert "similarity_score" in data["items"][0]


@pytest.mark.anyio
async def test_search_empty_query(client, mock_opportunity_repo):
    """Empty query falls back to listing all opportunities."""
    opp = _make_opportunity()
    mock_opportunity_repo.list_opportunities.return_value = [opp]
    mock_opportunity_repo.count.return_value = 1

    response = await client.get("/api/v1/opportunities/search?limit=30&offset=0")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1


@pytest.mark.anyio
async def test_search_with_category_filter(client, mock_embedding_repo, mock_opportunity_repo):
    """Category filter is passed through to search_similar."""
    mock_embedding_repo.search_similar.return_value = []
    mock_opportunity_repo.get_by_ids.return_value = []

    response = await client.get("/api/v1/opportunities/search?q=test&category=SaaS")
    assert response.status_code == 200
    # Verify the first search_similar call (primary search) included category filter
    first_call = mock_embedding_repo.search_similar.call_args_list[0]
    assert first_call.kwargs.get("category") == "SaaS"


@pytest.mark.anyio
async def test_categories_endpoint(client, mock_opportunity_repo):
    """Categories endpoint returns sorted list."""
    mock_opportunity_repo.count_by_category.return_value = {"SaaS": 5, "API": 3, "Tool": 2}

    response = await client.get("/api/v1/opportunities/categories")
    assert response.status_code == 200
    assert response.json() == ["API", "SaaS", "Tool"]
