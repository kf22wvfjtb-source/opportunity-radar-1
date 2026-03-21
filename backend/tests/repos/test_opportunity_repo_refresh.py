"""Tests for OpportunityRepo methods used by tracked refresh."""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repos.opportunity_repo import OpportunityRepo


@pytest.mark.asyncio
async def test_get_users_with_starred_returns_distinct_user_ids():
    session = AsyncMock()
    repo = OpportunityRepo(session)

    uid1, uid2 = uuid.uuid4(), uuid.uuid4()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [uid1, uid2]
    session.execute.return_value = mock_result

    result = await repo.get_users_with_starred()
    assert result == [uid1, uid2]
    session.execute.assert_called_once()


@pytest.mark.asyncio
async def test_get_users_with_starred_empty():
    session = AsyncMock()
    repo = OpportunityRepo(session)

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    session.execute.return_value = mock_result

    result = await repo.get_users_with_starred()
    assert result == []


@pytest.mark.asyncio
async def test_update_tracked_refresh_fields():
    session = AsyncMock()
    repo = OpportunityRepo(session)

    opp_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    await repo.update_tracked_refresh(
        opp_id=opp_id,
        source_posts=["post_1", "post_2", "post_3"],
        data_signals={"post_count": 3, "total_upvotes": 100},
        source_platforms={"reddit": 2, "hn": 1},
        occurrence_count=3,
        trend_direction="stable",
        cross_platform_count=2,
        last_seen_at=now,
    )

    session.execute.assert_called_once()
    session.flush.assert_called_once()
