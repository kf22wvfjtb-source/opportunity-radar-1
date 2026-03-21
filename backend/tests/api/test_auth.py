"""Tests for auth endpoints — change-password, password validation, logout, SSE tickets."""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_user_id, create_access_token, hash_password
from app.config import settings


TEST_USER_ID = uuid.uuid4()
CURRENT_PASSWORD = "Oldpass123"
CURRENT_HASH = hash_password(CURRENT_PASSWORD)


def _make_user(**overrides):
    """Create a mock User object."""
    user = MagicMock()
    defaults = {
        "id": TEST_USER_ID,
        "email": "test@example.com",
        "password_hash": CURRENT_HASH,
        "display_name": "Tester",
        "language": "en",
        "avatar_url": None,
        "is_active": True,
        "is_admin": False,
        "is_email_verified": False,
        "notification_preferences": None,
        "tos_accepted_at": None,
        "tos_version": None,
        "created_at": None,
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(user, k, v)
    return user


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def mock_user_repo():
    return AsyncMock()


@pytest.fixture
def mock_redis():
    """Mock Redis client for tests that trigger blacklist operations."""
    r = AsyncMock()
    r.set = AsyncMock()
    r.get = AsyncMock(return_value=None)
    # Pipeline mock for rate limiting (check_rate_limit uses sorted-set pipeline)
    mock_pipe = MagicMock()
    mock_pipe.zremrangebyscore = MagicMock(return_value=mock_pipe)
    mock_pipe.zadd = MagicMock(return_value=mock_pipe)
    mock_pipe.zcard = MagicMock(return_value=mock_pipe)
    mock_pipe.expire = MagicMock(return_value=mock_pipe)
    mock_pipe.execute = AsyncMock(return_value=[0, 1, 1, True])  # count=1 < max
    r.pipeline = MagicMock(return_value=mock_pipe)
    return r


@pytest.fixture
async def client(mock_user_repo, mock_redis):
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch("app.auth.get_redis", return_value=mock_redis):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            yield ac

    app.dependency_overrides.clear()


# --- Change password tests ---


@pytest.mark.anyio
async def test_change_password_success(client, mock_user_repo):
    user = _make_user()
    mock_user_repo.get_by_id.return_value = user
    mock_user_repo.update.return_value = user

    response = await client.put(
        "/api/v1/auth/change-password",
        json={"current_password": CURRENT_PASSWORD, "new_password": "Newpass456"},
    )
    assert response.status_code == 200
    assert response.json() == {"status": "password_changed"}

    # Verify repo.update was called with user_id and a new password_hash
    mock_user_repo.update.assert_called_once()
    call_args = mock_user_repo.update.call_args
    assert call_args[0][0] == TEST_USER_ID
    assert "password_hash" in call_args[1]
    # The new hash should differ from the old one (different password)
    assert call_args[1]["password_hash"] != CURRENT_HASH


@pytest.mark.anyio
async def test_change_password_wrong_current(client, mock_user_repo):
    user = _make_user()
    mock_user_repo.get_by_id.return_value = user

    response = await client.put(
        "/api/v1/auth/change-password",
        json={"current_password": "wrongpassword", "new_password": "Newpass456"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Current password is incorrect"

    # Should NOT have called update
    mock_user_repo.update.assert_not_called()


@pytest.mark.anyio
async def test_change_password_too_short(client, mock_user_repo):
    response = await client.put(
        "/api/v1/auth/change-password",
        json={"current_password": CURRENT_PASSWORD, "new_password": "short"},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Password must be at least 8 characters"

    # Should NOT have looked up the user or called update
    mock_user_repo.get_by_id.assert_not_called()
    mock_user_repo.update.assert_not_called()


@pytest.mark.anyio
async def test_change_password_no_variety(client, mock_user_repo):
    """Password with only one character category should be rejected."""
    response = await client.put(
        "/api/v1/auth/change-password",
        json={"current_password": CURRENT_PASSWORD, "new_password": "abcdefgh"},
    )
    assert response.status_code == 422
    assert "at least 2" in response.json()["detail"]

    mock_user_repo.get_by_id.assert_not_called()
    mock_user_repo.update.assert_not_called()


@pytest.mark.anyio
async def test_change_password_two_categories_enough(client, mock_user_repo):
    """Password with 2 character categories should be accepted."""
    user = _make_user()
    mock_user_repo.get_by_id.return_value = user
    mock_user_repo.update.return_value = user

    response = await client.put(
        "/api/v1/auth/change-password",
        json={"current_password": CURRENT_PASSWORD, "new_password": "abcdef12"},
    )
    assert response.status_code == 200
    assert response.json() == {"status": "password_changed"}


@pytest.mark.anyio
async def test_change_password_missing_fields(client, mock_user_repo):
    """Missing required fields should return 422 (Pydantic validation)."""
    response = await client.put(
        "/api/v1/auth/change-password",
        json={"current_password": CURRENT_PASSWORD},
    )
    assert response.status_code == 422

    response = await client.put(
        "/api/v1/auth/change-password",
        json={"new_password": "Newpass456"},
    )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_change_password_no_auth(mock_user_repo):
    """Request without auth token should be rejected."""
    saved = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    try:
        with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
                response = await ac.put(
                    "/api/v1/auth/change-password",
                    json={
                        "current_password": CURRENT_PASSWORD,
                        "new_password": "Newpass456",
                    },
                )
        assert response.status_code in (401, 403)
    finally:
        app.dependency_overrides.update(saved)


# --- Delete account tests ---


@pytest.mark.anyio
async def test_delete_account_success(client, mock_user_repo):
    user = _make_user()
    mock_user_repo.get_by_id.return_value = user
    mock_user_repo.delete_with_data.return_value = None

    response = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        json={"password": CURRENT_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json() == {"status": "account_deleted"}

    mock_user_repo.delete_with_data.assert_called_once_with(TEST_USER_ID)


@pytest.mark.anyio
async def test_delete_account_wrong_password(client, mock_user_repo):
    user = _make_user()
    mock_user_repo.get_by_id.return_value = user

    response = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        json={"password": "wrongpassword"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Password is incorrect"

    mock_user_repo.delete_with_data.assert_not_called()


@pytest.mark.anyio
async def test_delete_account_inactive_user(client, mock_user_repo):
    """Inactive user should get 404, same as change-password behavior."""
    user = _make_user(is_active=False)
    mock_user_repo.get_by_id.return_value = user

    response = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        json={"password": CURRENT_PASSWORD},
    )
    assert response.status_code == 404

    mock_user_repo.delete_with_data.assert_not_called()


@pytest.mark.anyio
async def test_delete_account_user_not_found(client, mock_user_repo):
    mock_user_repo.get_by_id.return_value = None

    response = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        json={"password": CURRENT_PASSWORD},
    )
    assert response.status_code == 404

    mock_user_repo.delete_with_data.assert_not_called()


@pytest.mark.anyio
async def test_delete_account_missing_password(client, mock_user_repo):
    """Missing password field should return 422 (Pydantic validation)."""
    response = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        json={},
    )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_delete_account_no_auth(mock_user_repo):
    """Request without auth token should be rejected."""
    saved = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    try:
        with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
                response = await ac.request(
                    "DELETE",
                    "/api/v1/auth/me",
                    json={"password": CURRENT_PASSWORD},
                )
        assert response.status_code in (401, 403)
    finally:
        app.dependency_overrides.update(saved)


# --- Password validation unit tests ---


def test_validate_password_too_short():
    from app.auth import validate_password
    assert validate_password("Ab1") is not None


def test_validate_password_no_variety():
    from app.auth import validate_password
    assert validate_password("abcdefgh") is not None


def test_validate_password_valid():
    from app.auth import validate_password
    assert validate_password("Abcdef1!") is None


def test_validate_password_two_categories_enough():
    from app.auth import validate_password
    assert validate_password("abcdef12") is None
    assert validate_password("ABCDEF12") is None
    assert validate_password("abcdEFGH") is None


# --- Logout tests ---


@pytest.fixture
async def logout_client(mock_redis):
    """Client that does NOT override get_current_user_id — uses real Bearer auth."""
    with patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch("app.auth.get_redis", return_value=mock_redis):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            yield ac


@pytest.mark.anyio
async def test_logout_success(logout_client, mock_redis):
    token = create_access_token(TEST_USER_ID)
    response = await logout_client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json() == {"status": "logged_out"}

    # Should have blacklisted the access token in Redis
    mock_redis.set.assert_called_once()
    call_args = mock_redis.set.call_args
    assert call_args[0][0].startswith("blacklist:token:")
    assert call_args[0][1] == "1"
    assert call_args[1]["ex"] > 0

    # Should clear the refresh cookie
    cookies = response.headers.get_list("set-cookie")
    assert any("refresh_token" in c and 'Max-Age=0' in c for c in cookies)


@pytest.mark.anyio
async def test_logout_clears_refresh_cookie(logout_client, mock_redis):
    token = create_access_token(TEST_USER_ID)
    response = await logout_client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    cookies = response.headers.get_list("set-cookie")
    # The refresh_token cookie should be deleted (set with max-age=0 or empty)
    refresh_cookies = [c for c in cookies if "refresh_token" in c]
    assert len(refresh_cookies) > 0


@pytest.mark.anyio
async def test_logout_no_auth():
    """Request without auth token should be rejected."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        response = await ac.post("/api/v1/auth/logout")
    assert response.status_code in (401, 403)


# --- SSE ticket tests ---


@pytest.mark.anyio
async def test_sse_ticket_create_and_validate():
    """Ticket is created, validated once, then rejected on reuse."""
    from app.auth import create_sse_ticket, validate_sse_ticket

    mock_redis = AsyncMock()
    stored = {}

    async def mock_set(key, value, ex=None):
        stored[key] = value

    async def mock_get(key):
        return stored.get(key)

    async def mock_delete(key):
        stored.pop(key, None)

    mock_redis.set = mock_set
    mock_redis.get = mock_get
    mock_redis.delete = mock_delete

    with patch("app.auth.get_redis", return_value=mock_redis):
        user_id = uuid.uuid4()
        ticket = await create_sse_ticket(user_id)
        assert ticket is not None

        # Validate consumes the ticket
        result = await validate_sse_ticket(ticket)
        assert result == user_id

        # Second use should fail
        with pytest.raises(HTTPException) as exc_info:
            await validate_sse_ticket(ticket)
        assert exc_info.value.status_code == 401


@pytest.mark.anyio
async def test_sse_ticket_invalid():
    """A completely bogus ticket should be rejected."""
    from app.auth import validate_sse_ticket

    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=None)

    with patch("app.auth.get_redis", return_value=mock_redis):
        with pytest.raises(HTTPException) as exc_info:
            await validate_sse_ticket("bogus-ticket-id")
        assert exc_info.value.status_code == 401
        assert "Invalid or expired" in exc_info.value.detail


@pytest.mark.anyio
async def test_sse_ticket_endpoint(client):
    """POST /auth/sse-ticket should return a ticket string."""
    response = await client.post("/api/v1/auth/sse-ticket")
    assert response.status_code == 200
    data = response.json()
    assert "ticket" in data
    assert isinstance(data["ticket"], str)
    assert len(data["ticket"]) > 0


# --- Invite code tests ---


@pytest.mark.anyio
async def test_register_with_valid_invite_code(mock_user_repo, mock_redis):
    mock_pipe = MagicMock()
    mock_pipe.zremrangebyscore = MagicMock(return_value=mock_pipe)
    mock_pipe.zadd = MagicMock(return_value=mock_pipe)
    mock_pipe.zcard = MagicMock(return_value=mock_pipe)
    mock_pipe.expire = MagicMock(return_value=mock_pipe)
    mock_pipe.execute = AsyncMock(return_value=[0, 1, 1, True])
    mock_redis.pipeline = MagicMock(return_value=mock_pipe)
    mock_user_repo.get_by_email = AsyncMock(return_value=None)
    mock_user_repo.create = AsyncMock(return_value=_make_user(is_email_verified=True))
    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, 'invite_code', 'BETA2026'):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post("/api/v1/auth/register", json={"email": "new@example.com", "password": "Testpass123", "display_name": "New User", "invite_code": "BETA2026"})
        assert response.status_code == 201
        assert response.json()["user"]["is_email_verified"] is True
    mock_user_repo.create.assert_called_once()

@pytest.mark.anyio
async def test_register_with_invalid_invite_code(mock_user_repo, mock_redis):
    mock_pipe = MagicMock()
    mock_pipe.zremrangebyscore = MagicMock(return_value=mock_pipe)
    mock_pipe.zadd = MagicMock(return_value=mock_pipe)
    mock_pipe.zcard = MagicMock(return_value=mock_pipe)
    mock_pipe.expire = MagicMock(return_value=mock_pipe)
    mock_pipe.execute = AsyncMock(return_value=[0, 1, 1, True])
    mock_redis.pipeline = MagicMock(return_value=mock_pipe)
    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, 'invite_code', 'BETA2026'):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post("/api/v1/auth/register", json={"email": "new@example.com", "password": "Testpass123", "display_name": "New User", "invite_code": "WRONG"})
        assert response.status_code == 403
    mock_user_repo.create.assert_not_called()

@pytest.mark.anyio
async def test_register_open_when_no_invite_code(mock_user_repo, mock_redis):
    mock_pipe = MagicMock()
    mock_pipe.zremrangebyscore = MagicMock(return_value=mock_pipe)
    mock_pipe.zadd = MagicMock(return_value=mock_pipe)
    mock_pipe.zcard = MagicMock(return_value=mock_pipe)
    mock_pipe.expire = MagicMock(return_value=mock_pipe)
    mock_pipe.execute = AsyncMock(return_value=[0, 1, 1, True])
    mock_redis.pipeline = MagicMock(return_value=mock_pipe)
    mock_user_repo.get_by_email = AsyncMock(return_value=None)
    mock_user_repo.create = AsyncMock(return_value=_make_user(is_email_verified=True))
    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, 'invite_code', ''):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post("/api/v1/auth/register", json={"email": "new@example.com", "password": "Testpass123", "display_name": "New User"})
        assert response.status_code == 201
    mock_user_repo.create.assert_called_once()
