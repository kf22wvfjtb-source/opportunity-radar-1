import uuid
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime, timezone

import pytest

from app.repos.interaction_repo import InteractionRepo
from app.models.user_interaction import UserInteraction


def test_action_weights_has_correct_values():
    weights = InteractionRepo.ACTION_WEIGHTS
    assert weights["view"] == 0.3
    assert weights["dwell"] == 0.7
    assert weights["click_source"] == 0.7
    assert weights["star"] == 1.0
    assert weights["dismiss"] == -1.0
    assert len(weights) == 5


def test_interaction_repo_instantiates():
    session = AsyncMock()
    repo = InteractionRepo(session)
    assert repo is not None
    assert repo.session is session


def test_interaction_repo_has_required_methods():
    repo = InteractionRepo(AsyncMock())
    assert hasattr(repo, "create")
    assert hasattr(repo, "get_since")
    assert hasattr(repo, "aggregate_category_signals")


@pytest.mark.anyio
async def test_create_adds_and_commits():
    session = AsyncMock()
    repo = InteractionRepo(session)

    user_id = uuid.uuid4()
    opp_id = uuid.uuid4()
    meta = {"duration_ms": 5000}

    await repo.create(
        user_id=user_id,
        opportunity_id=opp_id,
        action="view",
        metadata=meta,
    )

    session.add.assert_called_once()
    added = session.add.call_args[0][0]
    assert isinstance(added, UserInteraction)
    assert added.user_id == user_id
    assert added.opportunity_id == opp_id
    assert added.action == "view"
    assert added.metadata_ == meta
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(added)


@pytest.mark.anyio
async def test_create_with_no_metadata():
    session = AsyncMock()
    repo = InteractionRepo(session)

    await repo.create(
        user_id=uuid.uuid4(),
        opportunity_id=uuid.uuid4(),
        action="star",
    )

    added = session.add.call_args[0][0]
    assert added.metadata_ is None
    assert added.action == "star"


@pytest.mark.anyio
async def test_get_since_executes_query():
    interactions = [MagicMock(), MagicMock()]
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = interactions

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    since = datetime(2026, 3, 1, tzinfo=timezone.utc)
    result = await repo.get_since(uuid.uuid4(), since)

    assert result == interactions
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_aggregate_category_signals_caps_at_positive_2():
    """Scores should be capped at +2.0 even with many positive interactions."""
    # Simulate 5 star interactions on "SaaS" category (5 * 1.0 = 5.0, capped to 2.0)
    rows = [("SaaS", "star")] * 5
    mock_result = MagicMock()
    mock_result.__iter__ = MagicMock(return_value=iter(rows))

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    since = datetime(2026, 3, 1, tzinfo=timezone.utc)
    result = await repo.aggregate_category_signals(uuid.uuid4(), since)

    assert result["SaaS"] == 2.0


@pytest.mark.anyio
async def test_aggregate_category_signals_caps_at_negative_2():
    """Scores should be capped at -2.0 even with many dismiss interactions."""
    # Simulate 5 dismiss interactions on "AI" category (5 * -1.0 = -5.0, capped to -2.0)
    rows = [("AI", "dismiss")] * 5
    mock_result = MagicMock()
    mock_result.__iter__ = MagicMock(return_value=iter(rows))

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    since = datetime(2026, 3, 1, tzinfo=timezone.utc)
    result = await repo.aggregate_category_signals(uuid.uuid4(), since)

    assert result["AI"] == -2.0


@pytest.mark.anyio
async def test_aggregate_category_signals_skips_null_category():
    """Rows with None category should be ignored."""
    rows = [(None, "star"), ("DevTools", "view")]
    mock_result = MagicMock()
    mock_result.__iter__ = MagicMock(return_value=iter(rows))

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    since = datetime(2026, 3, 1, tzinfo=timezone.utc)
    result = await repo.aggregate_category_signals(uuid.uuid4(), since)

    assert None not in result
    assert "DevTools" in result
    assert result["DevTools"] == pytest.approx(0.3)


@pytest.mark.anyio
async def test_aggregate_category_signals_mixed_actions():
    """Mixed positive and negative signals should net out correctly."""
    rows = [
        ("SaaS", "star"),       # +1.0
        ("SaaS", "view"),       # +0.3
        ("SaaS", "dismiss"),    # -1.0
        ("AI", "dwell"),        # +0.7
        ("AI", "click_source"), # +0.7
    ]
    mock_result = MagicMock()
    mock_result.__iter__ = MagicMock(return_value=iter(rows))

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    since = datetime(2026, 3, 1, tzinfo=timezone.utc)
    result = await repo.aggregate_category_signals(uuid.uuid4(), since)

    assert result["SaaS"] == pytest.approx(0.3)  # 1.0 + 0.3 - 1.0 = 0.3
    assert result["AI"] == pytest.approx(1.4)     # 0.7 + 0.7 = 1.4


@pytest.mark.anyio
async def test_aggregate_category_signals_unknown_action_ignored():
    """Unknown actions should have zero weight."""
    rows = [("API", "unknown_action")]
    mock_result = MagicMock()
    mock_result.__iter__ = MagicMock(return_value=iter(rows))

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    since = datetime(2026, 3, 1, tzinfo=timezone.utc)
    result = await repo.aggregate_category_signals(uuid.uuid4(), since)

    assert result["API"] == 0.0


@pytest.mark.anyio
async def test_count_unprocessed_for_learning():
    """Count interactions where learning_processed_at is NULL."""
    mock_result = MagicMock()
    mock_result.scalar_one.return_value = 5

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    count = await repo.count_unprocessed_for_learning(uuid.uuid4())
    assert count == 5
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_get_unprocessed_for_learning():
    """Fetch interactions where learning_processed_at is NULL, ordered by created_at."""
    interactions = [MagicMock(), MagicMock()]
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = interactions

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    result = await repo.get_unprocessed_for_learning(uuid.uuid4())
    assert result == interactions
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_mark_processed_for_learning():
    """Mark interaction IDs as processed by setting learning_processed_at."""
    session = AsyncMock()
    repo = InteractionRepo(session)

    ids = [uuid.uuid4(), uuid.uuid4()]
    await repo.mark_processed_for_learning(ids)

    session.execute.assert_awaited_once()
    session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_mark_processed_for_learning_empty_list():
    """Empty list should return immediately without executing."""
    session = AsyncMock()
    repo = InteractionRepo(session)

    await repo.mark_processed_for_learning([])
    session.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_get_unprocessed_with_opportunity_context():
    """Fetch unprocessed interactions joined with opportunity category and title."""
    rows = [
        (MagicMock(action="view", id=uuid.uuid4()), "AI Tools", "AI Code Bot"),
        (MagicMock(action="dwell", id=uuid.uuid4()), "SaaS", "Dashboard Builder"),
    ]
    mock_result = MagicMock()
    mock_result.all.return_value = rows

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    result = await repo.get_unprocessed_with_opportunity_context(uuid.uuid4())
    assert len(result) == 2
    session.execute.assert_awaited_once()
