"""Tests for admin invite code management API."""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_admin_user

TEST_ADMIN_USER_ID = uuid.uuid4()


def _make_admin_user():
    user = MagicMock()
    user.id = TEST_ADMIN_USER_ID
    user.is_active = True
    user.is_admin = True
    return user


def _make_invite_code(**overrides):
    ic = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "code": "V2EX_LAUNCH",
        "channel": "V2EX March",
        "max_uses": 50,
        "used_count": 5,
        "is_active": True,
        "expires_at": None,
        "created_by": TEST_ADMIN_USER_ID,
        "created_at": datetime(2026, 3, 12, 10, 0, 0, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 3, 12, 10, 0, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(ic, k, v)
    return ic


def _make_user(**overrides):
    user = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "email": "user@example.com",
        "display_name": "Test User",
        "created_at": datetime(2026, 3, 12, 12, 0, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(user, k, v)
    return user


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def mock_ic_repo():
    return AsyncMock()


@pytest.fixture
def mock_user_repo():
    return AsyncMock()


@pytest.fixture
async def admin_client(mock_ic_repo, mock_user_repo):
    admin_user = _make_admin_user()
    app.dependency_overrides[get_current_admin_user] = lambda: admin_user

    with patch("app.api.v1.admin_invite_codes.InviteCodeRepo", return_value=mock_ic_repo), \
         patch("app.api.v1.admin_invite_codes.UserRepo", return_value=mock_user_repo):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            yield ac

    app.dependency_overrides.clear()


# ── POST /admin/invite-codes ────────────────────────────────────────


@pytest.mark.anyio
async def test_create_invite_code_custom(admin_client, mock_ic_repo):
    """Custom code string -> 201 with that code uppercased."""
    ic = _make_invite_code(code="PRODUCT_HUNT")
    mock_ic_repo.get_by_code.return_value = None  # no duplicate
    mock_ic_repo.create.return_value = ic

    response = await admin_client.post(
        "/api/v1/admin/invite-codes",
        json={"code": "product_hunt", "channel": "Product Hunt Launch"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["code"] == "PRODUCT_HUNT"
    assert data["channel"] == "V2EX March"  # from mock defaults
    mock_ic_repo.get_by_code.assert_called_once_with("PRODUCT_HUNT")
    mock_ic_repo.create.assert_called_once()


@pytest.mark.anyio
async def test_create_invite_code_random(admin_client, mock_ic_repo):
    """No code provided -> 201 with a random generated code."""
    ic = _make_invite_code(code="ABCD1234")
    mock_ic_repo.get_by_code.return_value = None  # no collision
    mock_ic_repo.create.return_value = ic

    response = await admin_client.post(
        "/api/v1/admin/invite-codes",
        json={"channel": "Twitter Campaign"},
    )
    assert response.status_code == 201
    data = response.json()
    assert "id" in data
    assert "code" in data
    mock_ic_repo.create.assert_called_once()


@pytest.mark.anyio
async def test_create_invite_code_duplicate(admin_client, mock_ic_repo):
    """Duplicate custom code -> 409."""
    existing = _make_invite_code(code="V2EX_LAUNCH")
    mock_ic_repo.get_by_code.return_value = existing

    response = await admin_client.post(
        "/api/v1/admin/invite-codes",
        json={"code": "V2EX_LAUNCH", "channel": "V2EX"},
    )
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]


# ── GET /admin/invite-codes ─────────────────────────────────────────


@pytest.mark.anyio
async def test_list_invite_codes(admin_client, mock_ic_repo):
    """List returns all codes with total."""
    codes = [_make_invite_code(), _make_invite_code(code="HN_LAUNCH")]
    mock_ic_repo.list_all.return_value = codes

    response = await admin_client.get("/api/v1/admin/invite-codes")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    assert len(data["invite_codes"]) == 2


@pytest.mark.anyio
async def test_list_invite_codes_filter_active(admin_client, mock_ic_repo):
    """is_active filter is passed through to repo."""
    mock_ic_repo.list_all.return_value = [_make_invite_code()]

    response = await admin_client.get(
        "/api/v1/admin/invite-codes", params={"is_active": "true"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    mock_ic_repo.list_all.assert_called_once_with(is_active=True)


# ── GET /admin/invite-codes/{code_id} ───────────────────────────────


@pytest.mark.anyio
async def test_get_invite_code_detail(admin_client, mock_ic_repo, mock_user_repo):
    """Returns code detail with users list."""
    ic = _make_invite_code()
    mock_ic_repo.get_by_id.return_value = ic

    users = [
        _make_user(email="alice@example.com", display_name="Alice"),
        _make_user(email="bob@example.com", display_name="Bob"),
    ]
    mock_user_repo.list_by_invite_code.return_value = users

    response = await admin_client.get(f"/api/v1/admin/invite-codes/{ic.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["invite_code"]["code"] == "V2EX_LAUNCH"
    assert len(data["users"]) == 2
    assert data["users"][0]["email"] == "alice@example.com"
    mock_user_repo.list_by_invite_code.assert_called_once_with(ic.id)


@pytest.mark.anyio
async def test_get_invite_code_not_found(admin_client, mock_ic_repo):
    """Non-existent code_id -> 404."""
    mock_ic_repo.get_by_id.return_value = None

    fake_id = uuid.uuid4()
    response = await admin_client.get(f"/api/v1/admin/invite-codes/{fake_id}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Invite code not found"


# ── PATCH /admin/invite-codes/{code_id} ─────────────────────────────


@pytest.mark.anyio
async def test_update_invite_code(admin_client, mock_ic_repo):
    """Partial update -> 200."""
    updated_ic = _make_invite_code(max_uses=100, is_active=False)
    mock_ic_repo.update.return_value = updated_ic

    fake_id = uuid.uuid4()
    response = await admin_client.patch(
        f"/api/v1/admin/invite-codes/{fake_id}",
        json={"max_uses": 100, "is_active": False},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["max_uses"] == 100
    assert data["is_active"] is False
    mock_ic_repo.update.assert_called_once_with(fake_id, max_uses=100, is_active=False)


@pytest.mark.anyio
async def test_update_invite_code_not_found(admin_client, mock_ic_repo):
    """Update non-existent -> 404."""
    mock_ic_repo.update.return_value = None

    fake_id = uuid.uuid4()
    response = await admin_client.patch(
        f"/api/v1/admin/invite-codes/{fake_id}",
        json={"channel": "Updated"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Invite code not found"


# ── Non-admin access ────────────────────────────────────────────────


@pytest.mark.anyio
async def test_non_admin_forbidden():
    """Non-admin user -> 403."""
    from fastapi import HTTPException

    def _deny():
        raise HTTPException(status_code=403, detail="Admin access required")

    app.dependency_overrides[get_current_admin_user] = _deny

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            response = await ac.get("/api/v1/admin/invite-codes")
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


# ── Computed fields ─────────────────────────────────────────────────


@pytest.mark.anyio
async def test_serialize_expired_code(admin_client, mock_ic_repo):
    """Expired code should have is_expired=True in response."""
    expired_ic = _make_invite_code(
        expires_at=datetime(2025, 1, 1, tzinfo=timezone.utc)
    )
    mock_ic_repo.list_all.return_value = [expired_ic]

    response = await admin_client.get("/api/v1/admin/invite-codes")
    assert response.status_code == 200
    code = response.json()["invite_codes"][0]
    assert code["is_expired"] is True


@pytest.mark.anyio
async def test_serialize_full_code(admin_client, mock_ic_repo):
    """Code at capacity should have is_full=True in response."""
    full_ic = _make_invite_code(max_uses=10, used_count=10)
    mock_ic_repo.list_all.return_value = [full_ic]

    response = await admin_client.get("/api/v1/admin/invite-codes")
    assert response.status_code == 200
    code = response.json()["invite_codes"][0]
    assert code["is_full"] is True
