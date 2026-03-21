import uuid
from unittest.mock import AsyncMock, patch

import pytest

from app.services.notification_service import NotificationService


@pytest.fixture
def notification_service():
    return NotificationService()


@pytest.fixture
def user_id():
    return uuid.uuid4()


@pytest.fixture
def report_id():
    return uuid.uuid4()


class TestNotifyReportReady:
    @pytest.mark.asyncio
    async def test_creates_report_ready_notification(
        self, notification_service, user_id, report_id
    ):
        mock_repo = AsyncMock()
        mock_session = AsyncMock()

        with patch(
            "app.services.notification_service.async_session"
        ) as mock_session_maker:
            mock_session_maker.return_value.__aenter__ = AsyncMock(
                return_value=mock_session
            )
            mock_session_maker.return_value.__aexit__ = AsyncMock(return_value=False)
            with patch(
                "app.services.notification_service.NotificationRepo",
                return_value=mock_repo,
            ):
                await notification_service.notify_report_ready(
                    user_id=user_id,
                    report_id=report_id,
                    report_date="2026-03-02",
                    opportunities_count=5,
                    high_priority_count=2,
                )

        mock_repo.create.assert_called_once_with(
            user_id=user_id,
            type="report_ready",
            title="report_ready",
            message="5 opportunities found, 2 high priority",
            data={
                "report_id": str(report_id),
                "report_date": "2026-03-02",
                "opportunities_count": 5,
                "high_priority_count": 2,
            },
        )

    @pytest.mark.asyncio
    async def test_report_ready_zero_opportunities(
        self, notification_service, user_id, report_id
    ):
        mock_repo = AsyncMock()
        mock_session = AsyncMock()

        with patch(
            "app.services.notification_service.async_session"
        ) as mock_session_maker:
            mock_session_maker.return_value.__aenter__ = AsyncMock(
                return_value=mock_session
            )
            mock_session_maker.return_value.__aexit__ = AsyncMock(return_value=False)
            with patch(
                "app.services.notification_service.NotificationRepo",
                return_value=mock_repo,
            ):
                await notification_service.notify_report_ready(
                    user_id=user_id,
                    report_id=report_id,
                    report_date="2026-03-02",
                    opportunities_count=0,
                    high_priority_count=0,
                )

        mock_repo.create.assert_called_once()
        call_kwargs = mock_repo.create.call_args.kwargs
        assert call_kwargs["type"] == "report_ready"
        assert call_kwargs["message"] == "0 opportunities found, 0 high priority"


class TestNotifyReportFailed:
    @pytest.mark.asyncio
    async def test_creates_report_failed_notification(
        self, notification_service, user_id
    ):
        mock_repo = AsyncMock()
        mock_session = AsyncMock()

        with patch(
            "app.services.notification_service.async_session"
        ) as mock_session_maker:
            mock_session_maker.return_value.__aenter__ = AsyncMock(
                return_value=mock_session
            )
            mock_session_maker.return_value.__aexit__ = AsyncMock(return_value=False)
            with patch(
                "app.services.notification_service.NotificationRepo",
                return_value=mock_repo,
            ):
                await notification_service.notify_report_failed(
                    user_id=user_id,
                    error="Connection timeout",
                )

        mock_repo.create.assert_called_once_with(
            user_id=user_id,
            type="report_failed",
            title="report_failed",
            message="Connection timeout",
            data=None,
        )

    @pytest.mark.asyncio
    async def test_truncates_long_error_message(
        self, notification_service, user_id
    ):
        mock_repo = AsyncMock()
        mock_session = AsyncMock()
        long_error = "x" * 1000

        with patch(
            "app.services.notification_service.async_session"
        ) as mock_session_maker:
            mock_session_maker.return_value.__aenter__ = AsyncMock(
                return_value=mock_session
            )
            mock_session_maker.return_value.__aexit__ = AsyncMock(return_value=False)
            with patch(
                "app.services.notification_service.NotificationRepo",
                return_value=mock_repo,
            ):
                await notification_service.notify_report_failed(
                    user_id=user_id,
                    error=long_error,
                )

        call_kwargs = mock_repo.create.call_args.kwargs
        assert len(call_kwargs["message"]) == 500


