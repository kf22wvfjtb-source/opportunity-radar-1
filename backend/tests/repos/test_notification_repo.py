import uuid
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

import pytest

from app.repos.notification_repo import NotificationRepo
from app.models.notification import Notification


def test_notification_repo_instantiates():
    session = AsyncMock()
    repo = NotificationRepo(session)
    assert repo is not None
    assert repo.session is session


def test_notification_repo_has_required_methods():
    repo = NotificationRepo(AsyncMock())
    assert hasattr(repo, "create")
    assert hasattr(repo, "get_unread_count")
    assert hasattr(repo, "list_for_user")
    assert hasattr(repo, "mark_read")
    assert hasattr(repo, "mark_all_read")


@pytest.mark.anyio
async def test_create_adds_and_commits():
    session = AsyncMock()
    repo = NotificationRepo(session)

    user_id = uuid.uuid4()
    result = await repo.create(
        user_id=user_id,
        type="report_ready",
        title="Your report is ready",
        message="Daily report for 2026-03-01",
        data={"report_id": str(uuid.uuid4())},
    )

    session.add.assert_called_once()
    added = session.add.call_args[0][0]
    assert isinstance(added, Notification)
    assert added.user_id == user_id
    assert added.type == "report_ready"
    assert added.title == "Your report is ready"
    assert added.message == "Daily report for 2026-03-01"
    assert added.data is not None
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(added)


@pytest.mark.anyio
async def test_create_with_defaults():
    session = AsyncMock()
    repo = NotificationRepo(session)

    user_id = uuid.uuid4()
    result = await repo.create(
        user_id=user_id,
        type="info",
        title="Hello",
    )

    added = session.add.call_args[0][0]
    assert added.message is None
    assert added.data is None


@pytest.mark.anyio
async def test_get_unread_count():
    session = AsyncMock()
    session.execute = AsyncMock(return_value=MagicMock(scalar_one=MagicMock(return_value=5)))
    repo = NotificationRepo(session)

    count = await repo.get_unread_count(uuid.uuid4())

    assert count == 5
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_list_for_user():
    notifications = [MagicMock(), MagicMock()]
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = notifications

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = NotificationRepo(session)

    result = await repo.list_for_user(uuid.uuid4(), limit=10, offset=0)

    assert result == notifications
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_mark_read_returns_true_when_found():
    mock_result = MagicMock()
    mock_result.rowcount = 1

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = NotificationRepo(session)

    result = await repo.mark_read(uuid.uuid4(), uuid.uuid4())

    assert result is True
    session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_mark_read_returns_false_when_not_found():
    mock_result = MagicMock()
    mock_result.rowcount = 0

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = NotificationRepo(session)

    result = await repo.mark_read(uuid.uuid4(), uuid.uuid4())

    assert result is False


@pytest.mark.anyio
async def test_mark_all_read():
    mock_result = MagicMock()
    mock_result.rowcount = 3

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = NotificationRepo(session)

    count = await repo.mark_all_read(uuid.uuid4())

    assert count == 3
    session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_mark_all_read_returns_zero_when_none():
    mock_result = MagicMock()
    mock_result.rowcount = 0

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = NotificationRepo(session)

    count = await repo.mark_all_read(uuid.uuid4())

    assert count == 0
