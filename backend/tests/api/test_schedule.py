import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_user_id
from app.models.database import get_db

TEST_USER_ID = uuid.uuid4()


def _make_user(**overrides):
    """Create a mock User object with realistic defaults."""
    user = MagicMock()
    defaults = {
        "id": TEST_USER_ID,
        "email": "test@example.com",
        "display_name": "Test User",
        "notification_preferences": None,
        "is_active": True,
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(user, k, v)
    return user


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def mock_db():
    db = AsyncMock()
    return db


@pytest.fixture
async def client(mock_db):
    """Create a test client with auth and db overrides."""
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_db] = lambda: mock_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_get_schedule_returns_defaults(client, mock_db):
    """GET /schedule returns default config when user has no preferences."""
    user = _make_user(notification_preferences=None)

    with patch("app.api.v1.schedule.UserRepo") as MockRepo:
        MockRepo.return_value.get_by_id = AsyncMock(return_value=user)
        response = await client.get("/api/v1/schedule")

    assert response.status_code == 200
    data = response.json()
    assert data["schedule"]["enabled"] is False
    assert data["schedule"]["hour"] == 8
    assert data["schedule"]["minute"] == 0
    assert data["schedule"]["timezone"] == "Asia/Shanghai"
    assert data["notify"]["in_app"] is True
    assert data["notify"]["email"] is False


@pytest.mark.anyio
async def test_get_schedule_returns_saved_preferences(client, mock_db):
    """GET /schedule returns previously saved preferences."""
    saved_prefs = {
        "schedule": {
            "enabled": True,
            "hour": 10,
            "minute": 30,
            "timezone": "America/New_York",
        },
        "notify": {
            "in_app": True,
            "email": True,
        },
    }
    user = _make_user(notification_preferences=saved_prefs)

    with patch("app.api.v1.schedule.UserRepo") as MockRepo:
        MockRepo.return_value.get_by_id = AsyncMock(return_value=user)
        response = await client.get("/api/v1/schedule")

    assert response.status_code == 200
    data = response.json()
    assert data["schedule"]["enabled"] is True
    assert data["schedule"]["hour"] == 10
    assert data["schedule"]["minute"] == 30
    assert data["schedule"]["timezone"] == "America/New_York"
    assert data["notify"]["email"] is True


@pytest.mark.anyio
async def test_put_schedule_updates_successfully(client, mock_db):
    """PUT /schedule updates preferences and returns new config."""
    user = _make_user(notification_preferences=None)

    with patch("app.api.v1.schedule.UserRepo") as MockRepo:
        MockRepo.return_value.get_by_id = AsyncMock(return_value=user)
        response = await client.put(
            "/api/v1/schedule",
            json={
                "schedule": {
                    "enabled": True,
                    "hour": 9,
                    "minute": 15,
                    "timezone": "Europe/London",
                },
                "notify": {
                    "in_app": True,
                    "email": True,
                },
            },
        )

    assert response.status_code == 200
    data = response.json()
    assert data["schedule"]["enabled"] is True
    assert data["schedule"]["hour"] == 9
    assert data["schedule"]["minute"] == 15
    assert data["schedule"]["timezone"] == "Europe/London"
    assert data["notify"]["in_app"] is True
    assert data["notify"]["email"] is True

    # Verify db.commit was called
    mock_db.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_put_schedule_rejects_invalid_hour(client, mock_db):
    """PUT /schedule rejects hour > 23."""
    response = await client.put(
        "/api/v1/schedule",
        json={
            "schedule": {
                "enabled": True,
                "hour": 25,
                "minute": 0,
                "timezone": "Asia/Shanghai",
            },
            "notify": {
                "in_app": True,
                "email": False,
            },
        },
    )

    assert response.status_code == 422  # Pydantic validation error


@pytest.mark.anyio
async def test_put_schedule_rejects_invalid_minute(client, mock_db):
    """PUT /schedule rejects minute > 59."""
    response = await client.put(
        "/api/v1/schedule",
        json={
            "schedule": {
                "enabled": True,
                "hour": 8,
                "minute": 60,
                "timezone": "Asia/Shanghai",
            },
            "notify": {
                "in_app": True,
                "email": False,
            },
        },
    )

    assert response.status_code == 422


@pytest.mark.anyio
async def test_put_schedule_rejects_negative_hour(client, mock_db):
    """PUT /schedule rejects hour < 0."""
    response = await client.put(
        "/api/v1/schedule",
        json={
            "schedule": {
                "enabled": True,
                "hour": -1,
                "minute": 0,
                "timezone": "Asia/Shanghai",
            },
            "notify": {
                "in_app": True,
                "email": False,
            },
        },
    )

    assert response.status_code == 422
