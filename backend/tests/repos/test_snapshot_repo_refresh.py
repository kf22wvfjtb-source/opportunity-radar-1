"""Tests for OpportunitySnapshotRepo methods used by tracked refresh."""
import uuid
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.opportunity_snapshot import OpportunitySnapshot
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo


@pytest.mark.asyncio
async def test_get_latest_returns_most_recent():
    session = AsyncMock()
    repo = OpportunitySnapshotRepo(session)

    opp_id = uuid.uuid4()
    snap = OpportunitySnapshot(
        opportunity_id=opp_id,
        run_id=uuid.uuid4(),
        snapshot_date=date(2026, 3, 9),
        post_count=5,
    )
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = snap
    session.execute.return_value = mock_result

    result = await repo.get_latest(opp_id)
    assert result is snap
    session.execute.assert_called_once()


@pytest.mark.asyncio
async def test_get_latest_returns_none_when_empty():
    session = AsyncMock()
    repo = OpportunitySnapshotRepo(session)

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    session.execute.return_value = mock_result

    result = await repo.get_latest(uuid.uuid4())
    assert result is None


@pytest.mark.asyncio
async def test_create_single_snapshot():
    session = AsyncMock()
    repo = OpportunitySnapshotRepo(session)

    snap = OpportunitySnapshot(
        opportunity_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        snapshot_date=date.today(),
        post_count=10,
    )

    await repo.create(snap)
    session.add.assert_called_once_with(snap)
    session.flush.assert_called_once()
