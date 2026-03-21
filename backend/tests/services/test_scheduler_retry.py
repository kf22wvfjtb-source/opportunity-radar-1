"""Tests for scheduler retry logic with error classification."""
import asyncio
import uuid

import pytest
from unittest.mock import AsyncMock, patch


@pytest.mark.asyncio
async def test_timeout_marks_running_run_as_failed():
    """When pipeline times out, scheduler marks the running run as failed."""
    fake_run_id = uuid.uuid4()

    async def hang_forever(resume_run_id=None):
        await asyncio.sleep(9999)

    with patch("app.services.scheduler.settings") as mock_settings, \
         patch("app.services.scheduler._mark_running_run_as_failed",
               new_callable=AsyncMock, return_value=fake_run_id) as mock_mark, \
         patch("app.services.scheduler._alert_admin", new_callable=AsyncMock), \
         patch("app.services.pipeline_factory.run_nightly_pipeline",
               side_effect=hang_forever):

        mock_settings.nightly_pipeline_timeout_minutes = 0.001  # ~60ms
        mock_settings.nightly_max_retries = 0
        mock_settings.nightly_retry_interval_minutes = 0

        from app.services.scheduler import _run_nightly_with_retry

        result = await _run_nightly_with_retry(max_retries=0, retry_interval=0)

    assert result is None
    mock_mark.assert_called_once()


@pytest.mark.asyncio
async def test_permanent_error_skips_retry():
    """Permanent errors alert admin and do not retry."""
    fake_run_id = uuid.uuid4()

    mock_pipeline = AsyncMock(side_effect=RuntimeError("TypeError in stage"))

    with patch("app.services.scheduler.settings") as mock_settings, \
         patch("app.services.scheduler._get_latest_failed_run_id",
               new_callable=AsyncMock, return_value=fake_run_id), \
         patch("app.services.scheduler._get_run_error_class",
               new_callable=AsyncMock, return_value="permanent"), \
         patch("app.services.scheduler._alert_admin",
               new_callable=AsyncMock) as mock_alert, \
         patch("app.services.pipeline_factory.run_nightly_pipeline",
               mock_pipeline):

        mock_settings.nightly_pipeline_timeout_minutes = 240
        mock_settings.nightly_max_retries = 3
        mock_settings.nightly_retry_interval_minutes = 0

        from app.services.scheduler import _run_nightly_with_retry

        result = await _run_nightly_with_retry(max_retries=3, retry_interval=0)

    assert result is None
    # Should only be called once (permanent = no retry)
    assert mock_pipeline.call_count == 1
    mock_alert.assert_called_once()


@pytest.mark.asyncio
async def test_transient_error_retries():
    """Transient errors should retry up to max_retries."""
    fake_run_id = uuid.uuid4()

    mock_pipeline = AsyncMock(side_effect=RuntimeError("connection refused"))

    with patch("app.services.scheduler.settings") as mock_settings, \
         patch("app.services.scheduler._get_latest_failed_run_id",
               new_callable=AsyncMock, return_value=fake_run_id), \
         patch("app.services.scheduler._get_run_error_class",
               new_callable=AsyncMock, return_value="transient"), \
         patch("app.services.scheduler._alert_admin",
               new_callable=AsyncMock) as mock_alert, \
         patch("app.services.pipeline_factory.run_nightly_pipeline",
               mock_pipeline):

        mock_settings.nightly_pipeline_timeout_minutes = 240
        mock_settings.nightly_max_retries = 2
        mock_settings.nightly_retry_interval_minutes = 0

        from app.services.scheduler import _run_nightly_with_retry

        result = await _run_nightly_with_retry(max_retries=2, retry_interval=0)

    assert result is None
    # 1 initial + 2 retries = 3 total
    assert mock_pipeline.call_count == 3
    mock_alert.assert_called_once()


@pytest.mark.asyncio
async def test_success_on_retry():
    """Pipeline succeeds on second attempt after transient failure."""
    fake_run_id = uuid.uuid4()
    call_count = 0

    async def fail_then_succeed(resume_run_id=None):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("connection refused")
        return {"status": "completed", "run_id": str(fake_run_id)}

    with patch("app.services.scheduler.settings") as mock_settings, \
         patch("app.services.scheduler._get_latest_failed_run_id",
               new_callable=AsyncMock, return_value=fake_run_id), \
         patch("app.services.scheduler._get_run_error_class",
               new_callable=AsyncMock, return_value="transient"), \
         patch("app.services.scheduler._alert_admin", new_callable=AsyncMock), \
         patch("app.services.pipeline_factory.run_nightly_pipeline",
               side_effect=fail_then_succeed):

        mock_settings.nightly_pipeline_timeout_minutes = 240
        mock_settings.nightly_max_retries = 2
        mock_settings.nightly_retry_interval_minutes = 0

        from app.services.scheduler import _run_nightly_with_retry

        result = await _run_nightly_with_retry(max_retries=2, retry_interval=0)

    assert result is not None
    assert result["status"] == "completed"
    assert call_count == 2
