import logging

from alibabacloud_dm20151123.client import Client as DmClient
from alibabacloud_dm20151123.models import SingleSendMailRequest
from alibabacloud_tea_openapi.models import Config as OpenApiConfig

from app.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Alibaba Cloud DirectMail transactional email helpers
# ---------------------------------------------------------------------------

def _create_dm_client() -> DmClient | None:
    """Create a DirectMail SDK client. Returns None if not configured."""
    if not settings.aliyun_dm_access_key_id:
        logger.warning("Alibaba Cloud DirectMail not configured — email will not be sent")
        return None

    config = OpenApiConfig(
        access_key_id=settings.aliyun_dm_access_key_id,
        access_key_secret=settings.aliyun_dm_access_key_secret,
        endpoint="dm.aliyuncs.com",
    )
    return DmClient(config)


def _send_email(to_email: str, subject: str, html_body: str) -> bool:
    """Send a single transactional email via Alibaba Cloud DirectMail.

    Returns True on success, False on failure or if not configured.
    This is a synchronous call — the SDK itself is synchronous.
    """
    client = _create_dm_client()
    if client is None:
        return False

    request = SingleSendMailRequest(
        account_name=settings.aliyun_dm_sender,
        from_alias=settings.aliyun_dm_sender_name,
        address_type=1,  # 1 = use account_name as sender
        reply_to_address=False,
        to_address=to_email,
        subject=subject,
        html_body=html_body,
    )

    try:
        client.single_send_mail(request)
        logger.info(f"Email sent to {to_email}: {subject}")
        return True
    except Exception:
        logger.exception(f"Failed to send email to {to_email}: {subject}")
        return False
