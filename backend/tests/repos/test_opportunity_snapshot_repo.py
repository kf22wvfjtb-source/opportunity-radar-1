import uuid
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.opportunity_snapshot import OpportunitySnapshot
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo


def test_opportunity_snapshot_repo_instantiates():
    session = AsyncMock()
    repo = OpportunitySnapshotRepo(session)
    assert repo is not None
    assert repo.session is session


def test_opportunity_snapshot_repo_has_required_methods():
    repo = OpportunitySnapshotRepo(AsyncMock())
    assert hasattr(repo, "bulk_create")
    assert hasattr(repo, "list_by_opportunity")
    assert hasattr(repo, "list_recent_for_opportunities")


@pytest.mark.anyio
async def test_bulk_create_adds_and_flushes():
    session = AsyncMock()
    repo = OpportunitySnapshotRepo(session)

    opp_id = uuid.uuid4()
    run_id = uuid.uuid4()
    snap1 = OpportunitySnapshot(
        opportunity_id=opp_id,
        run_id=run_id,
        snapshot_date=date(2026, 3, 1),
        overall_score=7.5,
        post_count=3,
        total_upvotes=42,
        total_comments=10,
        platform_count=2,
    )
    snap2 = OpportunitySnapshot(
        opportunity_id=opp_id,
        run_id=uuid.uuid4(),
        snapshot_date=date(2026, 3, 2),
        overall_score=8.0,
        post_count=5,
        total_upvotes=60,
        total_comments=15,
        platform_count=3,
    )

    await repo.bulk_create([snap1, snap2])

    session.add_all.assert_called_once_with([snap1, snap2])
    session.flush.assert_awaited_once()


@pytest.mark.anyio
async def test_list_by_opportunity_executes_query():
    snap1 = MagicMock(spec=OpportunitySnapshot)
    snap2 = MagicMock(spec=OpportunitySnapshot)
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [snap1, snap2]

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunitySnapshotRepo(session)

    opp_id = uuid.uuid4()
    result = await repo.list_by_opportunity(opp_id, days=30)

    assert result == [snap1, snap2]
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_list_by_opportunity_returns_empty_when_no_results():
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunitySnapshotRepo(session)

    result = await repo.list_by_opportunity(uuid.uuid4(), days=7)

    assert result == []
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_list_recent_for_opportunities_returns_empty_for_empty_input():
    session = AsyncMock()
    repo = OpportunitySnapshotRepo(session)

    result = await repo.list_recent_for_opportunities([])

    assert result == {}
    session.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_list_recent_for_opportunities_groups_by_opportunity_id():
    opp_id_1 = uuid.uuid4()
    opp_id_2 = uuid.uuid4()

    snap_a = MagicMock(spec=OpportunitySnapshot)
    snap_a.opportunity_id = opp_id_1
    snap_b = MagicMock(spec=OpportunitySnapshot)
    snap_b.opportunity_id = opp_id_1
    snap_c = MagicMock(spec=OpportunitySnapshot)
    snap_c.opportunity_id = opp_id_2

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [snap_a, snap_b, snap_c]

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunitySnapshotRepo(session)

    result = await repo.list_recent_for_opportunities([opp_id_1, opp_id_2])

    assert opp_id_1 in result
    assert opp_id_2 in result
    assert result[opp_id_1] == [snap_a, snap_b]
    assert result[opp_id_2] == [snap_c]


@pytest.mark.anyio
async def test_list_recent_for_opportunities_respects_limit_per_opp():
    opp_id = uuid.uuid4()

    snaps = []
    for i in range(10):
        s = MagicMock(spec=OpportunitySnapshot)
        s.opportunity_id = opp_id
        snaps.append(s)

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = snaps

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunitySnapshotRepo(session)

    result = await repo.list_recent_for_opportunities([opp_id], limit_per_opp=5)

    assert len(result[opp_id]) == 5
    # Should keep only the first 5 (earliest by date, since query orders asc)
    assert result[opp_id] == snaps[:5]
