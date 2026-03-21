"""Tests for PipelineRunRepo method used by tracked refresh."""
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repos.pipeline_run_repo import PipelineRunRepo


@pytest.mark.asyncio
async def test_get_latest_completed_today_returns_run():
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    mock_run = MagicMock()
    mock_run.id = uuid.uuid4()
    mock_run.status = "completed"

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_run
    session.execute.return_value = mock_result

    result = await repo.get_latest_completed_today()
    assert result is mock_run


@pytest.mark.asyncio
async def test_get_latest_completed_today_returns_none():
    session = AsyncMock()
    repo = PipelineRunRepo(session)

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    session.execute.return_value = mock_result

    result = await repo.get_latest_completed_today()
    assert result is None
