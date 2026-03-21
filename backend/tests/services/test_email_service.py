from unittest.mock import MagicMock, patch

from app.services.email_service import _send_email


class TestSendEmail:
    """Tests for the low-level _send_email helper."""

    def test_returns_false_when_not_configured(self):
        """When access key is empty, _send_email should log a warning and return False."""
        with patch("app.services.email_service.settings") as mock_settings:
            mock_settings.aliyun_dm_access_key_id = ""
            result = _send_email("user@example.com", "Subject", "<p>Body</p>")

        assert result is False

    def test_calls_directmail_client_when_configured(self):
        """When configured, _send_email should create a client and send the mail."""
        mock_client_instance = MagicMock()

        with (
            patch("app.services.email_service.settings") as mock_settings,
            patch("app.services.email_service.DmClient", return_value=mock_client_instance) as mock_client_cls,
            patch("app.services.email_service.OpenApiConfig") as mock_config_cls,
        ):
            mock_settings.aliyun_dm_access_key_id = "test-key-id"
            mock_settings.aliyun_dm_access_key_secret = "test-key-secret"
            mock_settings.aliyun_dm_sender = "noreply@example.com"
            mock_settings.aliyun_dm_sender_name = "Test Sender"

            result = _send_email("user@example.com", "Test Subject", "<p>Hello</p>")

        assert result is True
        mock_config_cls.assert_called_once_with(
            access_key_id="test-key-id",
            access_key_secret="test-key-secret",
            endpoint="dm.aliyuncs.com",
        )
        mock_client_cls.assert_called_once()
        mock_client_instance.single_send_mail.assert_called_once()

        # Verify the request payload
        request = mock_client_instance.single_send_mail.call_args[0][0]
        assert request.to_address == "user@example.com"
        assert request.subject == "Test Subject"
        assert request.html_body == "<p>Hello</p>"
        assert request.account_name == "noreply@example.com"
        assert request.from_alias == "Test Sender"

    def test_returns_false_on_sdk_exception(self):
        """When the SDK raises an exception, _send_email should catch it and return False."""
        mock_client_instance = MagicMock()
        mock_client_instance.single_send_mail.side_effect = Exception("API error")

        with (
            patch("app.services.email_service.settings") as mock_settings,
            patch("app.services.email_service.DmClient", return_value=mock_client_instance),
            patch("app.services.email_service.OpenApiConfig"),
        ):
            mock_settings.aliyun_dm_access_key_id = "test-key-id"
            mock_settings.aliyun_dm_access_key_secret = "test-key-secret"
            mock_settings.aliyun_dm_sender = "noreply@example.com"
            mock_settings.aliyun_dm_sender_name = "Test Sender"

            result = _send_email("user@example.com", "Subject", "<p>Body</p>")

        assert result is False
