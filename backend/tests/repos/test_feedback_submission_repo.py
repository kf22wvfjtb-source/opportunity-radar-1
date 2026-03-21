import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.feedback_submission import FeedbackSubmission
from app.repos.feedback_submission_repo import FeedbackSubmissionRepo


def test_repo_instantiates():
    session = AsyncMock()
    repo = FeedbackSubmissionRepo(session)
    assert repo.session is session


@pytest.mark.anyio
async def test_create_adds_and_commits():
    session = AsyncMock()
    repo = FeedbackSubmissionRepo(session)
    user_id = uuid.uuid4()

    await repo.create(user_id=user_id, type="bug", title="Broken", content="Details")

    session.add.assert_called_once()
    added = session.add.call_args[0][0]
    assert isinstance(added, FeedbackSubmission)
    assert added.user_id == user_id
    assert added.type == "bug"
    assert added.title == "Broken"
    assert added.content == "Details"
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(added)


@pytest.mark.anyio
async def test_get_by_id_found():
    mock_fb = MagicMock(spec=FeedbackSubmission)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_fb

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.get_by_id(uuid.uuid4())
    assert result is mock_fb
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_get_by_id_not_found():
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.get_by_id(uuid.uuid4())
    assert result is None


@pytest.mark.anyio
async def test_list_executes_query():
    items = [MagicMock(), MagicMock()]
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = items

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.list(status="pending", type="bug", limit=10, offset=0)
    assert result == items
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_count_returns_scalar():
    mock_result = MagicMock()
    mock_result.scalar_one.return_value = 5

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.count(type="bug")
    assert result == 5
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_update_changes_fields():
    mock_fb = MagicMock(spec=FeedbackSubmission)
    mock_fb.status = "pending"
    mock_fb.admin_note = None
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_fb

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.update(uuid.uuid4(), status="read", admin_note="Noted")
    assert result is mock_fb
    assert mock_fb.status == "read"
    assert mock_fb.admin_note == "Noted"
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(mock_fb)


@pytest.mark.anyio
async def test_update_not_found():
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.update(uuid.uuid4(), status="read")
    assert result is None
    session.commit.assert_not_awaited()


@pytest.mark.anyio
async def test_list_with_users_executes_join_query():
    rows = [
        (MagicMock(spec=FeedbackSubmission), "user@test.com", "Test User"),
    ]
    mock_result = MagicMock()
    mock_result.all.return_value = rows

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.list_with_users(status="pending")
    assert len(result) == 1
    fb, email, name = result[0]
    assert email == "user@test.com"
    assert name == "Test User"
    session.execute.assert_awaited_once()
