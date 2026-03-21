"""Tests for feedback submission API."""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_user_id, get_current_admin_user
from app.api.deps import get_feedback_submission_repo

TEST_USER_ID = uuid.uuid4()


def _make_admin_user():
    user = MagicMock()
    user.id = uuid.uuid4()
    user.is_active = True
    user.is_admin = True
    return user


def _make_feedback(**overrides):
    fb = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "user_id": TEST_USER_ID,
        "type": "bug",
        "title": "Test Bug",
        "content": "Something broken",
        "status": "pending",
        "admin_note": None,
        "created_at": datetime(2026, 3, 13, 10, 0, 0, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 3, 13, 10, 0, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(fb, k, v)
    return fb


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def mock_repo():
    return AsyncMock()


@pytest.fixture
async def auth_client(mock_repo):
    """Authenticated user client."""
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_feedback_submission_repo] = lambda: mock_repo
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
async def admin_client(mock_repo):
    """Admin user client."""
    admin_user = _make_admin_user()
    app.dependency_overrides[get_current_admin_user] = lambda: admin_user
    app.dependency_overrides[get_feedback_submission_repo] = lambda: mock_repo
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac
    app.dependency_overrides.clear()


# ── POST /api/v1/feedback ──────────────────────────────────────


@pytest.mark.anyio
async def test_submit_feedback(auth_client, mock_repo):
    fb = _make_feedback()
    mock_repo.create.return_value = fb

    resp = await auth_client.post("/api/v1/feedback", json={
        "type": "bug",
        "title": "Login broken",
        "content": "Cannot log in on mobile",
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["type"] == "bug"
    assert "id" in data
    mock_repo.create.assert_called_once()


@pytest.mark.anyio
async def test_submit_feedback_invalid_type(auth_client, mock_repo):
    resp = await auth_client.post("/api/v1/feedback", json={
        "type": "invalid",
        "title": "Test",
        "content": "Test content",
    })
    assert resp.status_code == 422


@pytest.mark.anyio
async def test_submit_feedback_missing_title(auth_client, mock_repo):
    resp = await auth_client.post("/api/v1/feedback", json={
        "type": "bug",
        "content": "No title given",
    })
    assert resp.status_code == 422


@pytest.mark.anyio
async def test_submit_feedback_unauthenticated():
    """No auth override -> 401/403."""
    app.dependency_overrides.clear()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            resp = await ac.post("/api/v1/feedback", json={
                "type": "bug", "title": "Test", "content": "Test",
            })
        assert resp.status_code in (401, 403)
    finally:
        app.dependency_overrides.clear()


# ── GET /api/v1/admin/feedback ─────────────────────────────────


@pytest.mark.anyio
async def test_admin_list_feedback(admin_client, mock_repo):
    fb = _make_feedback()
    mock_repo.list_with_users.return_value = [
        (fb, "user@test.com", "Test User"),
    ]
    mock_repo.count.return_value = 1

    resp = await admin_client.get("/api/v1/admin/feedback")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["user_email"] == "user@test.com"
    assert data["items"][0]["user_display_name"] == "Test User"


@pytest.mark.anyio
async def test_admin_list_feedback_with_filters(admin_client, mock_repo):
    mock_repo.list_with_users.return_value = []
    mock_repo.count.return_value = 0

    resp = await admin_client.get("/api/v1/admin/feedback?type=bug&status=pending")
    assert resp.status_code == 200
    mock_repo.list_with_users.assert_called_once_with(
        status="pending", type="bug", limit=20, offset=0
    )


# ── PATCH /api/v1/admin/feedback/{id} ─────────────────────────


@pytest.mark.anyio
async def test_admin_update_feedback(admin_client, mock_repo):
    fb = _make_feedback(status="read", admin_note="Looking into it")
    mock_repo.update.return_value = fb

    resp = await admin_client.patch(
        f"/api/v1/admin/feedback/{fb.id}",
        json={"status": "read", "admin_note": "Looking into it"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "read"
    assert resp.json()["admin_note"] == "Looking into it"


@pytest.mark.anyio
async def test_admin_update_feedback_not_found(admin_client, mock_repo):
    mock_repo.update.return_value = None

    resp = await admin_client.patch(
        f"/api/v1/admin/feedback/{uuid.uuid4()}",
        json={"status": "read"},
    )
    assert resp.status_code == 404


# ── Non-admin access ───────────────────────────────────────────


@pytest.mark.anyio
async def test_non_admin_cannot_list_feedback(mock_repo):
    from fastapi import HTTPException

    def _deny():
        raise HTTPException(status_code=403, detail="Admin access required")

    app.dependency_overrides[get_current_admin_user] = _deny
    app.dependency_overrides[get_feedback_submission_repo] = lambda: mock_repo

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            resp = await ac.get("/api/v1/admin/feedback")
        assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()
