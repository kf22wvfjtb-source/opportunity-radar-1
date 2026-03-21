"""Test for tracked refresh scheduler job registration."""
from unittest.mock import patch, MagicMock

from app.services.scheduler import _add_tracked_refresh_job


def test_add_tracked_refresh_job_registers_with_scheduler():
    with patch("app.services.scheduler.scheduler") as mock_scheduler:
        _add_tracked_refresh_job()

        mock_scheduler.add_job.assert_called_once()
        call_args = mock_scheduler.add_job.call_args
        # Check job ID
        assert call_args.kwargs.get("id") == "tracked_opportunity_refresh" or \
               (len(call_args.args) > 2 and call_args.args[2] == "tracked_opportunity_refresh")
