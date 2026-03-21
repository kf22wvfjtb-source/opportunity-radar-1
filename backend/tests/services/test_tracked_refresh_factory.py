"""Test for run_tracked_refresh factory function."""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock


@pytest.mark.asyncio
async def test_run_tracked_refresh_calls_refresher():
    mock_refresher_instance = AsyncMock()
    mock_refresher_instance.run = AsyncMock(return_value={"status": "completed", "users": 1})
    mock_refresher_cls = MagicMock(return_value=mock_refresher_instance)

    with patch("app.services.pipeline_factory.TrackedRefresher", mock_refresher_cls):
        from app.services.pipeline_factory import run_tracked_refresh
        fn = getattr(run_tracked_refresh, "__wrapped__", run_tracked_refresh)
        result = await fn()

    mock_refresher_cls.assert_called_once()
    # Verify session_factory is passed (not individual repos)
    call_kwargs = mock_refresher_cls.call_args.kwargs
    assert "session_factory" in call_kwargs
    assert "embedding_provider" in call_kwargs
    mock_refresher_instance.run.assert_called_once()
    assert result["status"] == "completed"
