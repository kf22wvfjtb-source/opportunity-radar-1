import uuid
import logging
from app.models.database import async_session
from app.repos.notification_repo import NotificationRepo

logger = logging.getLogger(__name__)


class NotificationService:
    """Creates notifications for pipeline events."""

    async def notify_report_ready(
        self,
        user_id: uuid.UUID,
        report_id: uuid.UUID,
        report_date: str,
        opportunities_count: int,
        high_priority_count: int,
    ):
        async with async_session() as db:
            repo = NotificationRepo(db)
            await repo.create(
                user_id=user_id,
                type="report_ready",
                title="report_ready",
                message=f"{opportunities_count} opportunities found, {high_priority_count} high priority",
                data={
                    "report_id": str(report_id),
                    "report_date": report_date,
                    "opportunities_count": opportunities_count,
                    "high_priority_count": high_priority_count,
                },
            )
        logger.info(f"Notification created for user {user_id}: report ready")

    async def send_report_email(
        self,
        email: str,
        display_name: str,
        data: dict,
    ):
        """Send a report-ready email with summary stats via DirectMail."""
        from app.services.email_service import _send_email
        from app.config import settings

        opp_count = data.get("opportunities_count", 0)
        high_count = data.get("high_priority_count", 0)
        report_date = data.get("report_date", "today")
        report_url = f"{settings.frontend_url}/"

        subject = f"Your daily briefing is ready — {opp_count} opportunities found"
        html_body = f"""\
<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"></head>
<body style="margin:0; padding:0; background-color:#f4f4f7; font-family:-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background-color:#f4f4f7; padding:40px 0;">
    <tr>
      <td align="center">
        <table width="480" cellpadding="0" cellspacing="0" style="background-color:#ffffff; border-radius:8px; overflow:hidden; box-shadow:0 2px 8px rgba(0,0,0,0.08);">
          <tr>
            <td style="background-color:#1a1a2e; padding:24px 32px;">
              <h1 style="margin:0; color:#ffffff; font-size:20px; font-weight:600;">Opportunity Radar</h1>
            </td>
          </tr>
          <tr>
            <td style="padding:32px;">
              <p style="margin:0 0 16px; color:#333333; font-size:16px; line-height:1.5;">
                Hi {display_name}, your briefing for {report_date} is ready.
              </p>
              <div style="text-align:center; margin:24px 0; background-color:#f0f0f5; border-radius:8px; padding:24px;">
                <p style="margin:0; font-size:36px; font-weight:700; color:#1a1a2e;">{opp_count}</p>
                <p style="margin:4px 0 0; font-size:14px; color:#555555;">opportunities discovered</p>
                <p style="margin:12px 0 0; font-size:20px; font-weight:600; color:#e74c3c;">{high_count}</p>
                <p style="margin:4px 0 0; font-size:13px; color:#888888;">high priority</p>
              </div>
              <div style="text-align:center; margin:24px 0;">
                <a href="{report_url}" style="display:inline-block; background-color:#1a1a2e; color:#ffffff; text-decoration:none; font-size:16px; font-weight:600; padding:12px 32px; border-radius:6px;">
                  View Report
                </a>
              </div>
              <p style="margin:16px 0 0; color:#888888; font-size:13px; line-height:1.5;">
                This briefing was generated automatically based on your personalized profile.
              </p>
            </td>
          </tr>
          <tr>
            <td style="padding:16px 32px; background-color:#f9f9fb; text-align:center;">
              <p style="margin:0; color:#aaaaaa; font-size:12px;">Opportunity Radar</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

        success = _send_email(email, subject, html_body)
        if success:
            logger.info(f"Report email sent to {email} for {report_date}")
        else:
            logger.warning(f"Failed to send report email to {email} for {report_date}")

    async def notify_report_failed(
        self,
        user_id: uuid.UUID,
        error: str,
    ):
        async with async_session() as db:
            repo = NotificationRepo(db)
            await repo.create(
                user_id=user_id,
                type="report_failed",
                title="report_failed",
                message=error[:500],
                data=None,
            )
        logger.info(f"Notification created for user {user_id}: report failed")
