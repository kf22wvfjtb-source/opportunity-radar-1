"""Tests for invite code validation in the registration endpoint (multi-code system)."""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import hash_password
from app.config import settings


# Disable slowapi rate limiter for all tests in this module
@pytest.fixture(autouse=True)
def disable_slowapi():
    """Disable the slowapi limiter to avoid 429 in tests."""
    from app.api.v1.auth import limiter
    original = limiter.enabled
    limiter.enabled = False
    yield
    limiter.enabled = original


TEST_USER_ID = uuid.uuid4()


def _make_user(**overrides):
    """Create a mock User object."""
    user = MagicMock()
    defaults = {
        "id": TEST_USER_ID,
        "email": "newuser@example.com",
        "password_hash": hash_password("Testpass123"),
        "display_name": "New User",
        "language": "en",
        "avatar_url": None,
        "is_active": True,
        "is_admin": False,
        "is_email_verified": True,
        "notification_preferences": None,
        "tos_accepted_at": None,
        "tos_version": None,
        "created_at": None,
        "last_pipeline_at": None,
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(user, k, v)
    return user


def _make_invite_code(**overrides):
    """Create a mock InviteCode object."""
    ic = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "code": "TESTCODE",
        "channel": "twitter",
        "max_uses": 100,
        "used_count": 5,
        "is_active": True,
        "expires_at": None,
        "created_by": uuid.uuid4(),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(ic, k, v)
    return ic


def _mock_redis():
    """Create a mock Redis with pipeline support for rate limiting."""
    r = AsyncMock()
    r.set = AsyncMock()
    r.get = AsyncMock(return_value=None)
    mock_pipe = MagicMock()
    mock_pipe.zremrangebyscore = MagicMock(return_value=mock_pipe)
    mock_pipe.zadd = MagicMock(return_value=mock_pipe)
    mock_pipe.zcard = MagicMock(return_value=mock_pipe)
    mock_pipe.expire = MagicMock(return_value=mock_pipe)
    mock_pipe.execute = AsyncMock(return_value=[0, 1, 1, True])
    r.pipeline = MagicMock(return_value=mock_pipe)
    return r


@pytest.fixture
def anyio_backend():
    return "asyncio"


REGISTER_URL = "/api/v1/auth/register"
REGISTER_BODY = {
    "email": "newuser@example.com",
    "password": "Testpass123",
    "display_name": "New User",
}


# --- Test: register-config endpoint ---


@pytest.mark.anyio
async def test_register_config_returns_setting():
    """GET /auth/register-config should return the require_invite_code setting."""
    with patch.object(settings, "require_invite_code", False):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.get("/api/v1/auth/register-config")
    assert response.status_code == 200
    assert response.json() == {"require_invite_code": False}


# --- Test: Valid multi-code invite code ---


@pytest.mark.anyio
async def test_register_valid_multi_code():
    """Valid invite code from DB should allow registration."""
    mock_user_repo = AsyncMock()
    mock_user_repo.get_by_email = AsyncMock(return_value=None)
    mock_user_repo.create = AsyncMock(return_value=_make_user())

    mock_ic = _make_invite_code()
    mock_ic_repo = AsyncMock()
    mock_ic_repo.get_by_code = AsyncMock(return_value=mock_ic)
    mock_ic_repo.try_use = AsyncMock(return_value=True)
    mock_ic_repo.has_any_codes = AsyncMock(return_value=True)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "TESTCODE"})

    assert response.status_code == 201
    mock_ic_repo.get_by_code.assert_awaited_once_with("TESTCODE")
    mock_ic_repo.try_use.assert_awaited_once_with(mock_ic.id)
    # User creation should include invite_code_id
    mock_user_repo.create.assert_called_once()
    create_kwargs = mock_user_repo.create.call_args[1]
    assert create_kwargs["invite_code_id"] == mock_ic.id


# --- Test: Invalid code (not found in DB) ---


@pytest.mark.anyio
async def test_register_invalid_multi_code():
    """Non-existent invite code should return 403."""
    mock_user_repo = AsyncMock()
    mock_ic_repo = AsyncMock()
    mock_ic_repo.get_by_code = AsyncMock(return_value=None)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "BADCODE"})

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid invite code"
    mock_user_repo.create.assert_not_called()


# --- Test: Disabled code ---


@pytest.mark.anyio
async def test_register_disabled_code():
    """Inactive invite code should return 403."""
    mock_user_repo = AsyncMock()
    mock_ic = _make_invite_code(is_active=False)
    mock_ic_repo = AsyncMock()
    mock_ic_repo.get_by_code = AsyncMock(return_value=mock_ic)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "TESTCODE"})

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid invite code"
    mock_user_repo.create.assert_not_called()


# --- Test: Expired code ---


@pytest.mark.anyio
async def test_register_expired_code():
    """Expired invite code should return 403."""
    mock_user_repo = AsyncMock()
    mock_ic = _make_invite_code(
        expires_at=datetime.now(timezone.utc) - timedelta(days=1)
    )
    mock_ic_repo = AsyncMock()
    mock_ic_repo.get_by_code = AsyncMock(return_value=mock_ic)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "TESTCODE"})

    assert response.status_code == 403
    assert response.json()["detail"] == "Invite code has expired"
    mock_user_repo.create.assert_not_called()


# --- Test: Full code (capacity reached via pre-check) ---


@pytest.mark.anyio
async def test_register_full_code_precheck():
    """Code at capacity (used_count >= max_uses) should return 403."""
    mock_user_repo = AsyncMock()
    mock_ic = _make_invite_code(max_uses=10, used_count=10)
    mock_ic_repo = AsyncMock()
    mock_ic_repo.get_by_code = AsyncMock(return_value=mock_ic)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "TESTCODE"})

    assert response.status_code == 403
    assert response.json()["detail"] == "Invite code capacity reached"
    mock_user_repo.create.assert_not_called()


# --- Test: Full code (try_use returns False — race condition) ---


@pytest.mark.anyio
async def test_register_full_code_try_use_race():
    """If try_use returns False (race condition), should return 403."""
    mock_user_repo = AsyncMock()
    mock_ic = _make_invite_code(max_uses=10, used_count=9)  # passes pre-check
    mock_ic_repo = AsyncMock()
    mock_ic_repo.get_by_code = AsyncMock(return_value=mock_ic)
    mock_ic_repo.try_use = AsyncMock(return_value=False)  # but atomic check fails

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "TESTCODE"})

    assert response.status_code == 403
    assert response.json()["detail"] == "Invite code capacity reached"
    mock_user_repo.create.assert_not_called()


# --- Test: Case insensitive (lowercase input) ---


@pytest.mark.anyio
async def test_register_case_insensitive_code():
    """Lowercase input should match uppercase code in DB."""
    mock_user_repo = AsyncMock()
    mock_user_repo.get_by_email = AsyncMock(return_value=None)
    mock_user_repo.create = AsyncMock(return_value=_make_user())

    mock_ic = _make_invite_code()
    mock_ic_repo = AsyncMock()
    mock_ic_repo.get_by_code = AsyncMock(return_value=mock_ic)
    mock_ic_repo.try_use = AsyncMock(return_value=True)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "testcode"})

    assert response.status_code == 201
    # Should have uppercased the code before lookup
    mock_ic_repo.get_by_code.assert_awaited_once_with("TESTCODE")


# --- Test: Open registration (no env var, no codes in DB, empty invite_code) ---


@pytest.mark.anyio
async def test_register_open_no_codes_in_system():
    """When no env var and no codes in DB, empty invite_code should allow registration."""
    mock_user_repo = AsyncMock()
    mock_user_repo.get_by_email = AsyncMock(return_value=None)
    mock_user_repo.create = AsyncMock(return_value=_make_user())

    mock_ic_repo = AsyncMock()
    mock_ic_repo.has_any_codes = AsyncMock(return_value=False)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json=REGISTER_BODY)  # no invite_code

    assert response.status_code == 201
    mock_user_repo.create.assert_called_once()
    # invite_code_id should be None
    create_kwargs = mock_user_repo.create.call_args[1]
    assert create_kwargs.get("invite_code_id") is None


# --- Test: Non-empty code but no codes in system ---


@pytest.mark.anyio
async def test_register_nonempty_code_but_none_in_system():
    """When no codes exist in DB but user provides a code, should reject (code not found)."""
    mock_user_repo = AsyncMock()
    mock_ic_repo = AsyncMock()
    mock_ic_repo.get_by_code = AsyncMock(return_value=None)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "RANDOM"})

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid invite code"


# --- Test: Empty code when codes exist in system ---


@pytest.mark.anyio
async def test_register_empty_code_when_codes_exist():
    """When codes exist in DB but user provides empty code, should reject."""
    mock_user_repo = AsyncMock()
    mock_ic_repo = AsyncMock()
    mock_ic_repo.has_any_codes = AsyncMock(return_value=True)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json=REGISTER_BODY)  # no invite_code

    assert response.status_code == 403
    assert response.json()["detail"] == "Invite code is required"
    mock_user_repo.create.assert_not_called()


# --- Test: require_invite_code=False allows open registration ---


@pytest.mark.anyio
async def test_register_open_when_require_invite_code_false():
    """When require_invite_code=False, empty code should allow registration even if codes exist in DB."""
    mock_user_repo = AsyncMock()
    mock_user_repo.get_by_email = AsyncMock(return_value=None)
    mock_user_repo.create = AsyncMock(return_value=_make_user())

    mock_ic_repo = AsyncMock()
    mock_ic_repo.has_any_codes = AsyncMock(return_value=True)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""), \
         patch.object(settings, "require_invite_code", False):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json=REGISTER_BODY)  # no invite_code

    assert response.status_code == 201
    mock_user_repo.create.assert_called_once()
    create_kwargs = mock_user_repo.create.call_args[1]
    assert create_kwargs.get("invite_code_id") is None


@pytest.mark.anyio
async def test_register_with_code_still_tracked_when_not_required():
    """When require_invite_code=False, providing a valid code should still track it."""
    mock_user_repo = AsyncMock()
    mock_user_repo.get_by_email = AsyncMock(return_value=None)
    mock_user_repo.create = AsyncMock(return_value=_make_user())

    mock_ic = _make_invite_code()
    mock_ic_repo = AsyncMock()
    mock_ic_repo.get_by_code = AsyncMock(return_value=mock_ic)
    mock_ic_repo.try_use = AsyncMock(return_value=True)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""), \
         patch.object(settings, "require_invite_code", False):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "TESTCODE"})

    assert response.status_code == 201
    mock_ic_repo.get_by_code.assert_awaited_once_with("TESTCODE")
    mock_ic_repo.try_use.assert_awaited_once_with(mock_ic.id)
    create_kwargs = mock_user_repo.create.call_args[1]
    assert create_kwargs["invite_code_id"] == mock_ic.id


# --- Test: Backward compatibility — env var still works ---


@pytest.mark.anyio
async def test_register_env_var_backward_compat_valid():
    """When settings.invite_code is set, it takes priority (backward compat)."""
    mock_user_repo = AsyncMock()
    mock_user_repo.get_by_email = AsyncMock(return_value=None)
    mock_user_repo.create = AsyncMock(return_value=_make_user())

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", "BETA2026"):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "BETA2026"})

    assert response.status_code == 201
    mock_user_repo.create.assert_called_once()


@pytest.mark.anyio
async def test_register_env_var_backward_compat_invalid():
    """When settings.invite_code is set, wrong code should return 403."""
    mock_user_repo = AsyncMock()
    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", "BETA2026"):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "WRONG"})

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid invite code"
    mock_user_repo.create.assert_not_called()


# --- Test: Unlimited code (max_uses is None) ---


@pytest.mark.anyio
async def test_register_unlimited_code():
    """Code with max_uses=None should always allow usage."""
    mock_user_repo = AsyncMock()
    mock_user_repo.get_by_email = AsyncMock(return_value=None)
    mock_user_repo.create = AsyncMock(return_value=_make_user())

    mock_ic = _make_invite_code(max_uses=None, used_count=999)
    mock_ic_repo = AsyncMock()
    mock_ic_repo.get_by_code = AsyncMock(return_value=mock_ic)
    mock_ic_repo.try_use = AsyncMock(return_value=True)

    mock_redis = _mock_redis()

    with patch("app.api.v1.auth.UserRepo", return_value=mock_user_repo), \
         patch("app.api.v1.auth.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.auth.get_redis", return_value=mock_redis), \
         patch.object(settings, "invite_code", ""):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.post(REGISTER_URL, json={**REGISTER_BODY, "invite_code": "TESTCODE"})

    assert response.status_code == 201
