import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.scheduler import scheduler
from app.services.pipeline_factory import DEFAULT_POSITIVE_KEYWORDS, DEFAULT_NEGATIVE_KEYWORDS


def test_default_keywords_are_comprehensive():
    assert len(DEFAULT_POSITIVE_KEYWORDS) >= 15
    assert len(DEFAULT_NEGATIVE_KEYWORDS) >= 5
    assert "frustrated" in DEFAULT_POSITIVE_KEYWORDS
    assert "hiring" in DEFAULT_NEGATIVE_KEYWORDS


def test_scheduler_can_initialize():
    """Test scheduler initializes without error (doesn't actually start jobs in test)."""
    assert scheduler is not None


def test_keywords_no_duplicates():
    assert len(DEFAULT_POSITIVE_KEYWORDS) == len(set(DEFAULT_POSITIVE_KEYWORDS))
    assert len(DEFAULT_NEGATIVE_KEYWORDS) == len(set(DEFAULT_NEGATIVE_KEYWORDS))


# ── Nightly retry logic tests ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_nightly_retry_succeeds_first_attempt():
    """Pipeline succeeds on first attempt, no retry needed."""
    from app.services.scheduler import _run_nightly_with_retry

    mock_run = AsyncMock(return_value={"status": "completed", "run_id": "abc"})

    with patch("app.services.pipeline_factory.run_nightly_pipeline", mock_run):
        with patch("app.services.scheduler._get_latest_failed_run_id", new_callable=AsyncMock, return_value=None):
            result = await _run_nightly_with_retry(max_retries=3, retry_interval=0)

    assert result is not None
    assert result["status"] == "completed"
    assert mock_run.call_count == 1


@pytest.mark.asyncio
async def test_nightly_retry_succeeds_on_second_attempt():
    """Pipeline succeeds after one failure and one retry."""
    from app.services.scheduler import _run_nightly_with_retry

    mock_run = AsyncMock(side_effect=[Exception("transient"), {"status": "completed"}])

    with patch("app.services.pipeline_factory.run_nightly_pipeline", mock_run):
        with patch("app.services.scheduler._get_latest_failed_run_id", new_callable=AsyncMock, return_value=None):
            with patch("asyncio.sleep", new_callable=AsyncMock):
                result = await _run_nightly_with_retry(max_retries=3, retry_interval=0)

    assert result is not None
    assert result["status"] == "completed"
    assert mock_run.call_count == 2


@pytest.mark.asyncio
async def test_nightly_retry_alerts_admin_after_all_failures():
    """After all retries fail, _alert_admin is called."""
    from app.services.scheduler import _run_nightly_with_retry

    mock_run = AsyncMock(side_effect=Exception("persistent"))
    mock_alert = AsyncMock()

    with patch("app.services.pipeline_factory.run_nightly_pipeline", mock_run):
        with patch("app.services.scheduler._alert_admin", mock_alert):
            with patch("app.services.scheduler._get_latest_failed_run_id", new_callable=AsyncMock, return_value=None):
                with patch("asyncio.sleep", new_callable=AsyncMock):
                    result = await _run_nightly_with_retry(max_retries=3, retry_interval=0)

    assert result is None
    assert mock_run.call_count == 4  # 1 initial + 3 retries
    mock_alert.assert_called_once()
    # Alert message should contain the error
    alert_msg = mock_alert.call_args[0][0]
    assert "persistent" in alert_msg
    assert "4 attempts" in alert_msg


@pytest.mark.asyncio
async def test_nightly_retry_passes_resume_run_id():
    """On retry, the failed run_id is passed to run_nightly_pipeline for resume."""
    import uuid
    from app.services.scheduler import _run_nightly_with_retry

    failed_run_id = uuid.uuid4()

    mock_run = AsyncMock(side_effect=[Exception("first attempt fails"), {"status": "completed"}])

    with patch("app.services.pipeline_factory.run_nightly_pipeline", mock_run):
        with patch("app.services.scheduler._get_latest_failed_run_id", new_callable=AsyncMock, return_value=failed_run_id):
            with patch("asyncio.sleep", new_callable=AsyncMock):
                result = await _run_nightly_with_retry(max_retries=3, retry_interval=0)

    assert result is not None
    # First call: no resume_run_id
    first_call_kwargs = mock_run.call_args_list[0]
    assert first_call_kwargs.kwargs.get("resume_run_id") is None
    # Second call: should pass the failed run_id
    second_call_kwargs = mock_run.call_args_list[1]
    assert second_call_kwargs.kwargs.get("resume_run_id") == failed_run_id


@pytest.mark.asyncio
async def test_nightly_retry_zero_retries():
    """With max_retries=0, only one attempt is made."""
    from app.services.scheduler import _run_nightly_with_retry

    mock_run = AsyncMock(side_effect=Exception("fail"))
    mock_alert = AsyncMock()

    with patch("app.services.pipeline_factory.run_nightly_pipeline", mock_run):
        with patch("app.services.scheduler._alert_admin", mock_alert):
            with patch("app.services.scheduler._get_latest_failed_run_id", new_callable=AsyncMock, return_value=None):
                result = await _run_nightly_with_retry(max_retries=0, retry_interval=0)

    assert result is None
    assert mock_run.call_count == 1  # Only 1 initial attempt
    mock_alert.assert_called_once()
