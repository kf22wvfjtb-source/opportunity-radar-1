import uuid
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_user_id
from app.api.deps import get_fact_repo
from app.models.database import get_db


TEST_USER_ID = uuid.uuid4()


def _make_fact(**overrides):
    fact = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "user_id": TEST_USER_ID,
        "fact": "Test fact",
        "source": "onboarding",
        "created_at": datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc),
        "last_reinforced_at": datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc),
        "evidence_count": 1,
        "contradict_count": 0,
        "evidence_refs": [],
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
def mock_db():
    return AsyncMock()


@pytest.fixture
def mock_user_repo():
    repo = AsyncMock()
    user = MagicMock()
    user.language = "en"
    user.onboarding_completed_at = None
    repo.get_by_id.return_value = user
    repo.update.return_value = None
    return repo


@pytest.fixture
async def client(mock_fact_repo, mock_db, mock_user_repo):
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_fact_repo] = lambda: mock_fact_repo
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch("app.api.v1.onboarding.UserRepo", return_value=mock_user_repo):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            yield ac

    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_complete_onboarding_full(client, mock_fact_repo):
    """All four question types produce English facts for EN user."""
    created = [
        _make_fact(fact="User is a solo developer looking for side project opportunities"),
        _make_fact(fact="User wants to quickly build and ship small projects"),
        _make_fact(fact="User is interested in developer tools, AI applications"),
        _make_fact(fact="I want to build something for small businesses", source="stated"),
    ]
    mock_fact_repo.create_many.return_value = created

    response = await client.post(
        "/api/v1/onboarding/complete",
        json={
            "situation": "solo_dev",
            "goal": "build_fast",
            "interests": ["devtools", "ai_app"],
            "freetext": "I want to build something for small businesses",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["facts_created"] == 4
    assert len(data["facts"]) == 4

    # Verify create_many was called with correct English text
    call_args = mock_fact_repo.create_many.call_args[0][0]
    assert len(call_args) == 4
    assert call_args[0]["fact"] == "User is a solo developer looking for side project opportunities"
    assert call_args[0]["source"] == "onboarding"
    assert call_args[0]["category"] == "background"
    assert call_args[1]["fact"] == "User wants to quickly build and ship small projects"
    assert call_args[1]["source"] == "onboarding"
    assert call_args[1]["category"] == "goal"
    assert call_args[2]["fact"] == "User is interested in developer tools, AI applications"
    assert call_args[2]["source"] == "onboarding"
    assert call_args[2]["category"] == "interest"
    assert call_args[3]["source"] == "stated"       # freetext


@pytest.mark.anyio
async def test_complete_onboarding_student_with_new_interests(client, mock_fact_repo):
    """Student situation with expanded interest options."""
    created = [
        _make_fact(fact="User is a student exploring the tech opportunity space"),
        _make_fact(fact="User is in exploration mode, open to discovering opportunities"),
        _make_fact(fact="User is interested in fintech products, education technology"),
    ]
    mock_fact_repo.create_many.return_value = created

    response = await client.post(
        "/api/v1/onboarding/complete",
        json={
            "situation": "student",
            "goal": "explore",
            "interests": ["fintech", "edtech"],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["facts_created"] == 3

    call_args = mock_fact_repo.create_many.call_args[0][0]
    assert "student" in call_args[0]["fact"]
    assert "exploration mode" in call_args[1]["fact"]
    assert "finance" in call_args[2]["fact"]


@pytest.mark.anyio
async def test_complete_onboarding_minimal(client, mock_fact_repo):
    """Only situation selected, no interests or freetext."""
    created = [_make_fact(fact="User is exploring the space out of curiosity")]
    mock_fact_repo.create_many.return_value = created

    response = await client.post(
        "/api/v1/onboarding/complete",
        json={"situation": "curious", "interests": []},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["facts_created"] == 1


@pytest.mark.anyio
async def test_complete_onboarding_open_to_anything(client, mock_fact_repo):
    """When user selects open_to_anything, no interest fact is created."""
    created = [_make_fact(fact="User is a full-time founder")]
    mock_fact_repo.create_many.return_value = created

    response = await client.post(
        "/api/v1/onboarding/complete",
        json={"situation": "founder", "interests": ["open_to_anything"]},
    )
    assert response.status_code == 200

    call_args = mock_fact_repo.create_many.call_args[0][0]
    # Only situation fact, no interest fact
    assert len(call_args) == 1
    assert "interested in" not in call_args[0]["fact"]


@pytest.mark.anyio
async def test_complete_onboarding_chinese_language(mock_fact_repo, mock_db):
    """Facts are generated in Chinese when user language is zh."""
    zh_user = MagicMock()
    zh_user.language = "zh"
    zh_user.onboarding_completed_at = None
    zh_user_repo = AsyncMock()
    zh_user_repo.get_by_id.return_value = zh_user
    zh_user_repo.update.return_value = None

    created = [
        _make_fact(fact="用户是独立开发者，寻找副业项目机会"),
        _make_fact(fact="用户想找能快速做出来的小项目"),
        _make_fact(fact="用户感兴趣的领域：开发者工具、AI 应用"),
    ]
    mock_fact_repo.create_many.return_value = created

    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_fact_repo] = lambda: mock_fact_repo
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch("app.api.v1.onboarding.UserRepo", return_value=zh_user_repo):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(
                "/api/v1/onboarding/complete",
                json={
                    "situation": "solo_dev",
                    "goal": "build_fast",
                    "interests": ["devtools", "ai_app"],
                },
            )
    app.dependency_overrides.clear()

    assert response.status_code == 200
    call_args = mock_fact_repo.create_many.call_args[0][0]
    assert call_args[0]["fact"] == "用户是独立开发者，寻找副业项目机会"
    assert call_args[1]["fact"] == "用户想找能快速做出来的小项目"
    assert "用户感兴趣的领域：" in call_args[2]["fact"]
    assert "开发者工具" in call_args[2]["fact"]
    assert "AI 应用" in call_args[2]["fact"]


@pytest.mark.anyio
async def test_complete_onboarding_falls_back_to_zh_when_user_not_found(mock_fact_repo, mock_db):
    """When user record is not found, facts default to Chinese."""
    missing_user_repo = AsyncMock()
    missing_user_repo.get_by_id.return_value = None
    missing_user_repo.update.return_value = None

    mock_fact_repo.create_many.return_value = [
        _make_fact(fact="用户是独立开发者，寻找副业项目机会"),
    ]

    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_fact_repo] = lambda: mock_fact_repo
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch("app.api.v1.onboarding.UserRepo", return_value=missing_user_repo):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(
                "/api/v1/onboarding/complete",
                json={"situation": "solo_dev", "interests": []},
            )
    app.dependency_overrides.clear()

    assert response.status_code == 200
    call_args = mock_fact_repo.create_many.call_args[0][0]
    assert call_args[0]["fact"] == "用户是独立开发者，寻找副业项目机会"


@pytest.mark.anyio
async def test_complete_onboarding_zh_interest_uses_chinese_joiner(mock_fact_repo, mock_db):
    """Chinese interest facts use 、as joiner, not comma."""
    zh_user = MagicMock()
    zh_user.language = "zh"
    zh_user_repo = AsyncMock()
    zh_user_repo.get_by_id.return_value = zh_user
    zh_user_repo.update.return_value = None

    mock_fact_repo.create_many.return_value = [
        _make_fact(fact="用户感兴趣的领域：餐饮美食、健康与养生、效率工具"),
    ]

    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_fact_repo] = lambda: mock_fact_repo
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch("app.api.v1.onboarding.UserRepo", return_value=zh_user_repo):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(
                "/api/v1/onboarding/complete",
                json={
                    "situation": "founder",
                    "interests": ["food_hospitality", "health_wellness", "productivity"],
                },
            )
    app.dependency_overrides.clear()

    assert response.status_code == 200
    call_args = mock_fact_repo.create_many.call_args[0][0]
    interest_fact = call_args[1]["fact"]  # [0] is situation, [1] is interest
    assert interest_fact == "用户感兴趣的领域：餐饮美食、健康与养生、效率工具"
    assert ", " not in interest_fact  # no English comma


@pytest.mark.anyio
async def test_onboarding_status_not_completed(client, mock_fact_repo, mock_user_repo):
    mock_fact_repo.count_active.return_value = 0
    user = MagicMock()
    user.onboarding_completed_at = None
    mock_user_repo.get_by_id.return_value = user

    response = await client.get("/api/v1/onboarding/status")
    assert response.status_code == 200
    data = response.json()
    assert data["completed"] is False
    assert data["fact_count"] == 0


@pytest.mark.anyio
async def test_onboarding_status_completed(client, mock_fact_repo):
    mock_fact_repo.count_active.return_value = 5

    response = await client.get("/api/v1/onboarding/status")
    assert response.status_code == 200
    data = response.json()
    assert data["completed"] is True
    assert data["fact_count"] == 5
