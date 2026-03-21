"""Tests for the interactions API implicit learning integration."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.mark.asyncio
async def test_click_source_triggers_realtime_reinforcement():
    """POST /interactions with click_source should add reinforcement background task."""
    from app.api.v1.interactions import record_interaction, RecordInteractionRequest

    opp = MagicMock()
    opp.category = "AI Tools"
    opp.title = "AI Bot"

    opp_repo = AsyncMock()
    opp_repo.get_by_id_for_user.return_value = opp

    interaction_repo = AsyncMock()
    interaction_repo.create.return_value = MagicMock(
        id=uuid.uuid4(), action="click_source"
    )

    bg_tasks = MagicMock()

    body = RecordInteractionRequest(
        opportunity_id=uuid.uuid4(),
        action="click_source",
        metadata={"source_url": "https://example.com"},
    )

    result = await record_interaction(
        body=body,
        background_tasks=bg_tasks,
        user_id=uuid.uuid4(),
        repo=interaction_repo,
        opportunity_repo=opp_repo,
    )

    assert result["action"] == "click_source"
    # Should have 2 background tasks: reinforce + batch check
    assert bg_tasks.add_task.call_count == 2
    task_funcs = [call[0][0].__name__ for call in bg_tasks.add_task.call_args_list]
    assert "_reinforce_from_action" in task_funcs
    assert "_check_batch_threshold" in task_funcs


@pytest.mark.asyncio
async def test_view_does_not_trigger_realtime_reinforcement():
    """POST /interactions with view should NOT trigger real-time reinforcement."""
    from app.api.v1.interactions import record_interaction, RecordInteractionRequest

    opp = MagicMock()
    opp.category = "AI"
    opp.title = "Bot"

    opp_repo = AsyncMock()
    opp_repo.get_by_id_for_user.return_value = opp

    interaction_repo = AsyncMock()
    interaction_repo.create.return_value = MagicMock(id=uuid.uuid4(), action="view")

    bg_tasks = MagicMock()

    body = RecordInteractionRequest(
        opportunity_id=uuid.uuid4(), action="view"
    )

    await record_interaction(
        body=body,
        background_tasks=bg_tasks,
        user_id=uuid.uuid4(),
        repo=interaction_repo,
        opportunity_repo=opp_repo,
    )

    # Only batch check, no reinforce
    assert bg_tasks.add_task.call_count == 1
    task_func = bg_tasks.add_task.call_args_list[0][0][0].__name__
    assert task_func == "_check_batch_threshold"


@pytest.mark.asyncio
async def test_invalid_action_returns_400():
    """POST /interactions with invalid action should return 400."""
    from app.api.v1.interactions import record_interaction, RecordInteractionRequest
    from fastapi import HTTPException

    body = RecordInteractionRequest(
        opportunity_id=uuid.uuid4(), action="invalid_action"
    )

    with pytest.raises(HTTPException) as exc_info:
        await record_interaction(
            body=body,
            background_tasks=MagicMock(),
            user_id=uuid.uuid4(),
            repo=AsyncMock(),
            opportunity_repo=AsyncMock(),
        )
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_opportunity_not_found_returns_404():
    """POST /interactions for non-existent opportunity should return 404."""
    from app.api.v1.interactions import record_interaction, RecordInteractionRequest
    from fastapi import HTTPException

    opp_repo = AsyncMock()
    opp_repo.get_by_id_for_user.return_value = None

    body = RecordInteractionRequest(
        opportunity_id=uuid.uuid4(), action="view"
    )

    with pytest.raises(HTTPException) as exc_info:
        await record_interaction(
            body=body,
            background_tasks=MagicMock(),
            user_id=uuid.uuid4(),
            repo=AsyncMock(),
            opportunity_repo=opp_repo,
        )
    assert exc_info.value.status_code == 404
