import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.api.deps import get_notification_repo
from app.auth import get_current_user_id

TEST_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


def _make_notification(**overrides):
    """Create a mock Notification object with realistic defaults."""
    notif = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "user_id": TEST_USER_ID,
        "type": "pipeline_complete",
        "title": "Analysis complete",
        "message": "Found 5 new opportunities",
        "data": {"report_id": str(uuid.uuid4())},
        "is_read": False,
        "created_at": datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(notif, k, v)
    return notif


@pytest.fixture
def mock_notification_repo():
    return AsyncMock()


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(mock_notification_repo):
    """Create a test client with auth and repo overrides."""
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_notification_repo] = lambda: mock_notification_repo

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_get_unread_count(client, mock_notification_repo):
    """GET /notifications/unread-count returns the unread count."""
    mock_notification_repo.get_unread_count.return_value = 3

    response = await client.get("/api/v1/notifications/unread-count")
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 3
    mock_notification_repo.get_unread_count.assert_called_once_with(TEST_USER_ID)


@pytest.mark.anyio
async def test_get_unread_count_zero(client, mock_notification_repo):
    """GET /notifications/unread-count returns 0 when no unread."""
    mock_notification_repo.get_unread_count.return_value = 0

    response = await client.get("/api/v1/notifications/unread-count")
    assert response.status_code == 200
    assert response.json()["count"] == 0


@pytest.mark.anyio
async def test_list_notifications_empty(client, mock_notification_repo):
    """GET /notifications returns empty items list when none exist."""
    mock_notification_repo.list_for_user.return_value = []

    response = await client.get("/api/v1/notifications")
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == []
    mock_notification_repo.list_for_user.assert_called_once_with(
        TEST_USER_ID, limit=20, offset=0
    )


@pytest.mark.anyio
async def test_list_notifications_with_items(client, mock_notification_repo):
    """GET /notifications returns serialized notification items."""
    notif_id = uuid.uuid4()
    notif = _make_notification(
        id=notif_id,
        type="pipeline_complete",
        title="Analysis done",
        message="Found 3 opportunities",
        is_read=False,
    )
    mock_notification_repo.list_for_user.return_value = [notif]

    response = await client.get("/api/v1/notifications")
    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) == 1
    item = data["items"][0]
    assert item["id"] == str(notif_id)
    assert item["type"] == "pipeline_complete"
    assert item["title"] == "Analysis done"
    assert item["message"] == "Found 3 opportunities"
    assert item["is_read"] is False
    assert "created_at" in item


@pytest.mark.anyio
async def test_list_notifications_custom_pagination(client, mock_notification_repo):
    """GET /notifications respects limit and offset query params."""
    mock_notification_repo.list_for_user.return_value = []

    response = await client.get("/api/v1/notifications?limit=5&offset=10")
    assert response.status_code == 200
    mock_notification_repo.list_for_user.assert_called_once_with(
        TEST_USER_ID, limit=5, offset=10
    )


@pytest.mark.anyio
async def test_mark_read_success(client, mock_notification_repo):
    """POST /notifications/{id}/read marks notification as read."""
    notif_id = uuid.uuid4()
    mock_notification_repo.mark_read.return_value = True

    response = await client.post(f"/api/v1/notifications/{notif_id}/read")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    mock_notification_repo.mark_read.assert_called_once_with(notif_id, TEST_USER_ID)


@pytest.mark.anyio
async def test_mark_read_not_found(client, mock_notification_repo):
    """POST /notifications/{id}/read returns 404 for non-existent notification."""
    notif_id = uuid.uuid4()
    mock_notification_repo.mark_read.return_value = False

    response = await client.post(f"/api/v1/notifications/{notif_id}/read")
    assert response.status_code == 404


@pytest.mark.anyio
async def test_mark_all_read(client, mock_notification_repo):
    """POST /notifications/read-all marks all unread as read and returns count."""
    mock_notification_repo.mark_all_read.return_value = 5

    response = await client.post("/api/v1/notifications/read-all")
    assert response.status_code == 200
    data = response.json()
    assert data["marked"] == 5
    mock_notification_repo.mark_all_read.assert_called_once_with(TEST_USER_ID)


@pytest.mark.anyio
async def test_mark_all_read_none_unread(client, mock_notification_repo):
    """POST /notifications/read-all returns 0 when nothing to mark."""
    mock_notification_repo.mark_all_read.return_value = 0

    response = await client.post("/api/v1/notifications/read-all")
    assert response.status_code == 200
    assert response.json()["marked"] == 0
