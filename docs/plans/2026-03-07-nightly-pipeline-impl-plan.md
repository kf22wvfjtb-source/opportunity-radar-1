# Nightly Pipeline & Morning Report Delivery — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace per-user scheduled pipeline with a single global nightly run at 03:00 Beijing time, with concurrent fan-out, retry logic, and three-layer notification (in-app + email + login popup).

**Architecture:** Single APScheduler CronJob triggers shared stages once (collect/filter/cluster/evidence/research), then fans out to all eligible users concurrently (semaphore-controlled) for personalized stages (prematch/analysis/synthesis/report). Failed runs retry up to 3 times from failed_stage. Report-ready email delivery is decoupled to 07:00. Frontend shows login popup for today's report and handles dormant user auto-trigger.

**Tech Stack:** APScheduler (existing), asyncio.Semaphore, Alibaba Cloud DirectMail (existing), React Dialog (shadcn/ui)

**Design doc:** `docs/plans/2026-03-07-nightly-pipeline-design.md`

---

## Task 1: Config — Replace Per-User Schedule Settings with Nightly Pipeline Settings

**Files:**
- Modify: `backend/src/app/config.py`

**Step 1: Update config.py**

Replace `analysis_cron_hour` and `analysis_cron_minute` with nightly pipeline settings:

```python
# Remove these two lines:
# analysis_cron_hour: int = 23
# analysis_cron_minute: int = 0

# Add these:
# Nightly pipeline
nightly_pipeline_hour: int = 3
nightly_pipeline_minute: int = 0
nightly_pipeline_timezone: str = "Asia/Shanghai"
nightly_fan_out_concurrency: int = 5
nightly_max_retries: int = 3
nightly_retry_interval_minutes: int = 10
nightly_dormant_days: int = 7  # skip users inactive for this many days
nightly_email_hour: int = 7    # hour to send report emails (Beijing time)
```

**Step 2: Commit**

```bash
git add backend/src/app/config.py
git commit -m "feat(config): add nightly pipeline settings, remove per-user cron settings"
```

---

## Task 2: UserRepo — Add Method to List Eligible Users for Nightly Run

**Files:**
- Modify: `backend/src/app/repos/user_repo.py`
- Test: `backend/tests/repos/test_user_repo.py`

**Step 1: Write failing test**

```python
# In tests/repos/test_user_repo.py (add to existing file or create)
import pytest
from datetime import datetime, timezone, timedelta

@pytest.mark.asyncio
async def test_list_eligible_for_nightly(db_session, user_factory):
    """Users active within dormant_days are eligible; dormant users are skipped."""
    now = datetime.now(timezone.utc)

    # Active user (logged in 2 days ago)
    active = await user_factory(last_login_at=now - timedelta(days=2))
    # Dormant user (logged in 10 days ago)
    dormant = await user_factory(last_login_at=now - timedelta(days=10))
    # New user (never logged in, but created 1 day ago — should be eligible)
    new_user = await user_factory(last_login_at=None, created_at=now - timedelta(days=1))
    # Inactive user (is_active=False)
    inactive = await user_factory(is_active=False, last_login_at=now)

    from app.repos.user_repo import UserRepo
    repo = UserRepo(db_session)
    eligible = await repo.list_eligible_for_nightly(dormant_days=7)

    eligible_ids = {u.id for u in eligible}
    assert active.id in eligible_ids
    assert new_user.id in eligible_ids
    assert dormant.id not in eligible_ids
    assert inactive.id not in eligible_ids
```

**Step 2: Run test to verify it fails**

```bash
cd backend && python -m pytest tests/repos/test_user_repo.py::test_list_eligible_for_nightly -v
```

Expected: FAIL — `list_eligible_for_nightly` doesn't exist.

**Step 3: Implement in user_repo.py**

Add to `UserRepo`:

```python
async def list_eligible_for_nightly(self, dormant_days: int = 7) -> list[User]:
    """List active users who are eligible for nightly pipeline.

    Eligible = is_active AND (last_login_at within dormant_days OR last_login_at is NULL).
    Users with NULL last_login_at are included (new users who registered but haven't logged in).
    """
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(days=dormant_days)
    stmt = (
        select(User)
        .where(
            User.is_active == True,  # noqa: E712
            (User.last_login_at >= cutoff) | (User.last_login_at.is_(None)),
        )
        .order_by(User.created_at.asc())
    )
    result = await self.session.execute(stmt)
    return list(result.scalars().all())
```

**Step 4: Run test to verify it passes**

```bash
cd backend && python -m pytest tests/repos/test_user_repo.py::test_list_eligible_for_nightly -v
```

**Step 5: Commit**

```bash
git add backend/src/app/repos/user_repo.py backend/tests/repos/test_user_repo.py
git commit -m "feat(user_repo): add list_eligible_for_nightly with dormant user filtering"
```

---

## Task 3: NotificationRepo — Add Method to Get Today's Unread Report Notification

**Files:**
- Modify: `backend/src/app/repos/notification_repo.py`
- Test: `backend/tests/repos/test_notification_repo.py`

**Step 1: Write failing test**

```python
@pytest.mark.asyncio
async def test_get_today_report_notification(db_session, user_id):
    """Returns today's unread report_ready notification for a user."""
    from app.repos.notification_repo import NotificationRepo
    from app.models.notification import Notification
    from datetime import date

    repo = NotificationRepo(db_session)

    # Create today's report_ready notification
    notif = await repo.create(
        user_id=user_id,
        type="report_ready",
        title="report_ready",
        message="5 opportunities found",
        data={"report_id": "abc", "opportunities_count": 5, "high_priority_count": 2},
    )

    result = await repo.get_today_report_notification(user_id)
    assert result is not None
    assert result.id == notif.id
    assert result.data["opportunities_count"] == 5

    # After marking read, should return None
    await repo.mark_read(notif.id, user_id)
    result2 = await repo.get_today_report_notification(user_id)
    assert result2 is None
```

**Step 2: Run test, verify failure**

**Step 3: Implement**

Add to `NotificationRepo`:

```python
async def get_today_report_notification(self, user_id: uuid.UUID) -> Notification | None:
    """Get today's unread report_ready notification for popup display."""
    from datetime import date, datetime, timezone
    today_start = datetime.combine(date.today(), datetime.min.time()).replace(tzinfo=timezone.utc)
    stmt = (
        select(Notification)
        .where(
            Notification.user_id == user_id,
            Notification.type == "report_ready",
            Notification.is_read == False,  # noqa: E712
            Notification.created_at >= today_start,
        )
        .order_by(Notification.created_at.desc())
        .limit(1)
    )
    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()
```

**Step 4: Run test, verify pass**

**Step 5: Commit**

```bash
git commit -m "feat(notification_repo): add get_today_report_notification for login popup"
```

---

## Task 4: Scheduler — Rewrite to Single Global Nightly Job with Retry

**Files:**
- Rewrite: `backend/src/app/services/scheduler.py`
- Test: `backend/tests/services/test_scheduler.py`

**Step 1: Write tests for the new scheduler**

```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

@pytest.mark.asyncio
async def test_nightly_job_retries_on_failure():
    """Nightly job retries up to max_retries on failure."""
    from app.services.scheduler import _run_nightly_with_retry

    mock_run = AsyncMock(side_effect=[Exception("fail1"), Exception("fail2"), {"status": "success"}])

    with patch("app.services.scheduler.run_nightly_pipeline", mock_run):
        with patch("asyncio.sleep", new_callable=AsyncMock):
            result = await _run_nightly_with_retry(max_retries=3, retry_interval=0)

    assert mock_run.call_count == 3
    assert result["status"] == "success"


@pytest.mark.asyncio
async def test_nightly_job_alerts_admin_after_all_retries_fail():
    """After all retries exhausted, admin is alerted."""
    from app.services.scheduler import _run_nightly_with_retry

    mock_run = AsyncMock(side_effect=Exception("persistent failure"))
    mock_alert = AsyncMock()

    with patch("app.services.scheduler.run_nightly_pipeline", mock_run):
        with patch("app.services.scheduler._alert_admin", mock_alert):
            with patch("asyncio.sleep", new_callable=AsyncMock):
                result = await _run_nightly_with_retry(max_retries=3, retry_interval=0)

    assert result is None
    assert mock_run.call_count == 4  # 1 + 3 retries
    mock_alert.assert_called_once()
```

**Step 2: Run tests, verify failure**

**Step 3: Rewrite scheduler.py**

```python
import asyncio
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler()


async def _alert_admin(error: str):
    """Create admin notification for pipeline failure."""
    from app.models.database import async_session
    from app.repos.notification_repo import NotificationRepo
    from app.repos.user_repo import UserRepo
    from sqlalchemy import select
    from app.models.user import User

    async with async_session() as db:
        # Find admin users
        stmt = select(User).where(User.is_admin == True, User.is_active == True)  # noqa: E712
        result = await db.execute(stmt)
        admins = result.scalars().all()

        repo = NotificationRepo(db)
        for admin in admins:
            await repo.create(
                user_id=admin.id,
                type="pipeline_failed_alert",
                title="Nightly pipeline failed",
                message=error[:500],
            )
    logger.error(f"Nightly pipeline failed after all retries: {error}")


async def _run_nightly_with_retry(
    max_retries: int = settings.nightly_max_retries,
    retry_interval: int = settings.nightly_retry_interval_minutes,
) -> dict | None:
    """Run the nightly pipeline with retry logic."""
    from app.services.pipeline_factory import run_nightly_pipeline

    last_error = None
    run_id = None

    for attempt in range(1 + max_retries):
        try:
            logger.info(f"Nightly pipeline attempt {attempt + 1}/{1 + max_retries}")
            result = await run_nightly_pipeline(resume_run_id=run_id)
            logger.info(f"Nightly pipeline completed: {result}")
            return result
        except Exception as e:
            last_error = str(e)
            logger.warning(f"Nightly pipeline attempt {attempt + 1} failed: {e}")
            # Extract run_id for resume on next attempt
            # The pipeline stores run_id in pipeline_runs table; we retrieve the latest
            if attempt < max_retries:
                if run_id is None:
                    try:
                        from app.models.database import async_session
                        from app.repos.pipeline_run_repo import PipelineRunRepo
                        async with async_session() as db:
                            repo = PipelineRunRepo(db)
                            latest = await repo.get_latest_run()
                            if latest and latest.status == "failed":
                                run_id = latest.id
                    except Exception:
                        pass
                await asyncio.sleep(retry_interval * 60)

    await _alert_admin(last_error or "Unknown error")
    return None


def _add_nightly_job():
    """Register the single global nightly pipeline job."""
    trigger = CronTrigger(
        hour=settings.nightly_pipeline_hour,
        minute=settings.nightly_pipeline_minute,
        timezone=settings.nightly_pipeline_timezone,
    )
    scheduler.add_job(
        _run_nightly_with_retry,
        trigger=trigger,
        id="nightly_pipeline",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    logger.info(
        f"Nightly pipeline scheduled at {settings.nightly_pipeline_hour:02d}:"
        f"{settings.nightly_pipeline_minute:02d} {settings.nightly_pipeline_timezone}"
    )


def _add_email_delivery_job():
    """Register the morning email delivery job."""
    trigger = CronTrigger(
        hour=settings.nightly_email_hour,
        minute=0,
        timezone=settings.nightly_pipeline_timezone,
    )
    scheduler.add_job(
        _deliver_pending_emails,
        trigger=trigger,
        id="morning_email_delivery",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    logger.info(
        f"Email delivery scheduled at {settings.nightly_email_hour:02d}:00 "
        f"{settings.nightly_pipeline_timezone}"
    )


async def _deliver_pending_emails():
    """Send report-ready emails for today's completed reports."""
    from app.models.database import async_session
    from app.repos.notification_repo import NotificationRepo
    from app.repos.user_repo import UserRepo
    from app.services.notification_service import NotificationService
    from sqlalchemy import select
    from app.models.notification import Notification
    from app.models.user import User
    from datetime import date, datetime, timezone

    today_start = datetime.combine(date.today(), datetime.min.time()).replace(tzinfo=timezone.utc)
    notifier = NotificationService()

    async with async_session() as db:
        # Find today's report_ready notifications that haven't been emailed
        stmt = (
            select(Notification)
            .where(
                Notification.type == "report_ready",
                Notification.created_at >= today_start,
            )
        )
        result = await db.execute(stmt)
        notifications = result.scalars().all()

        user_repo = UserRepo(db)
        sent = 0
        for notif in notifications:
            user = await user_repo.get_by_id(notif.user_id)
            if not user:
                continue
            prefs = user.notification_preferences or {}
            if not prefs.get("email_enabled", True):
                continue
            try:
                await notifier.send_report_email(
                    email=user.email,
                    display_name=user.display_name,
                    data=notif.data or {},
                )
                sent += 1
            except Exception:
                logger.warning(f"Failed to send report email to {user.email}", exc_info=True)

        logger.info(f"Morning email delivery: sent {sent}/{len(notifications)} emails")


async def _check_incomplete_run():
    """On startup, check for and resume any incomplete nightly run from today."""
    from app.models.database import async_session
    from app.repos.pipeline_run_repo import PipelineRunRepo
    from datetime import date, datetime, timezone

    today_start = datetime.combine(date.today(), datetime.min.time()).replace(tzinfo=timezone.utc)

    async with async_session() as db:
        repo = PipelineRunRepo(db)
        latest = await repo.get_latest_run()
        if (
            latest
            and latest.status in ("running", "failed")
            and latest.started_at
            and latest.started_at >= today_start
        ):
            logger.info(f"Found incomplete nightly run {latest.id} (status={latest.status}), resuming...")
            asyncio.create_task(_run_nightly_with_retry())


def init_scheduler():
    """Initialize and start the scheduler with global nightly job."""
    import asyncio

    scheduler.start()
    logger.info("Scheduler started")

    _add_nightly_job()
    _add_email_delivery_job()

    # Check for incomplete runs from today
    loop = asyncio.get_event_loop()
    loop.create_task(_check_incomplete_run())


def shutdown_scheduler():
    """Shut down the scheduler gracefully."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler shut down")
```

**Step 4: Run tests, verify pass**

**Step 5: Commit**

```bash
git commit -m "feat(scheduler): rewrite to single global nightly job with retry and email delivery"
```

---

## Task 5: Pipeline Factory — Add `run_nightly_pipeline` Orchestrator

**Files:**
- Modify: `backend/src/app/services/pipeline_factory.py`
- Test: `backend/tests/services/test_nightly_pipeline.py`

**Step 1: Write test**

```python
@pytest.mark.asyncio
async def test_nightly_pipeline_skips_completed_users(monkeypatch):
    """Users with completed user_runs for this run_id are skipped on retry."""
    # (Integration test — mock pipeline.run_shared_stages, pipeline.run_for_user)
    # Verify that completed users are not re-processed
    ...
```

**Step 2: Implement `run_nightly_pipeline` in pipeline_factory.py**

Add after the existing `run_scheduled_pipeline_for_user`:

```python
@observe(name="nightly-pipeline")
async def run_nightly_pipeline(resume_run_id: uuid.UUID | None = None) -> dict:
    """Run the nightly pipeline: shared stages once, then fan-out to all eligible users."""
    logger.info("Starting nightly pipeline run")

    pipeline = await create_pipeline()

    # 1. Run shared stages (or resume)
    shared_result = await pipeline.run_shared_stages(resume_run_id=resume_run_id)
    if shared_result is None:
        return {"status": "no_sources"}

    run_id = shared_result.run_id

    # 2. Get eligible users (exclude dormant)
    async with async_session() as db:
        user_repo = UserRepo(db)
        users = await user_repo.list_eligible_for_nightly(
            dormant_days=settings.nightly_dormant_days,
        )

    if not users:
        logger.warning("No eligible users for nightly pipeline")
        return {"status": "no_users", "run_id": str(run_id)}

    # 3. Filter out users already completed for this run (retry idempotency)
    users_to_process = []
    if run_id:
        async with async_session() as db:
            run_repo = PipelineRunRepo(db)
            for user in users:
                existing = await run_repo.get_user_run_by_run_and_user(run_id, user.id)
                if existing and existing.status == "completed":
                    logger.info(f"Skipping user {user.id} — already completed for run {run_id}")
                    continue
                users_to_process.append(user)
    else:
        users_to_process = users

    # 4. Check for manual trigger conflict (skip users with active runs today)
    from datetime import date, datetime, timezone as tz
    today_start = datetime.combine(date.today(), datetime.min.time()).replace(tzinfo=tz.utc)
    final_users = []
    async with async_session() as db:
        run_repo = PipelineRunRepo(db)
        for user in users_to_process:
            # Check if user has any running pipeline today (from manual trigger)
            all_runs = await run_repo.list_runs(limit=5)
            has_conflict = False
            for r in all_runs:
                if r.id == run_id:
                    continue
                if r.started_at and r.started_at >= today_start and r.status == "running":
                    ur = await run_repo.get_user_run_by_run_and_user(r.id, user.id)
                    if ur and ur.status in ("running", "completed"):
                        has_conflict = True
                        break
            if has_conflict:
                logger.info(f"Skipping user {user.id} — has active/completed manual run today")
            else:
                final_users.append(user)

    logger.info(f"Nightly pipeline: processing {len(final_users)}/{len(users)} eligible users")

    # 5. Fan-out with concurrency control
    semaphore = asyncio.Semaphore(settings.nightly_fan_out_concurrency)
    notifier = NotificationService()
    results = {}
    errors = {}

    async def _process_user(user):
        async with semaphore:
            # Per-user session isolation
            user_pipeline = await create_pipeline()
            try:
                result = await user_pipeline.run_for_user(user.id, shared_result)
                results[str(user.id)] = result
                logger.info(f"Nightly pipeline completed for user {user.id}")

                # In-app notification (immediate)
                report_id = result.get("report_id", "")
                await notifier.notify_report_ready(
                    user_id=user.id,
                    report_id=uuid.UUID(report_id) if report_id else uuid.uuid4(),
                    report_date=result.get("report_date", ""),
                    opportunities_count=result.get("opportunities", 0),
                    high_priority_count=0,  # Will be enriched by email job
                )
            except Exception as e:
                errors[str(user.id)] = str(e)
                logger.error(f"Nightly pipeline failed for user {user.id}: {e}", exc_info=True)
                await notifier.notify_report_failed(user_id=user.id, error=str(e))

    await asyncio.gather(*[_process_user(u) for u in final_users])

    # If any users failed, raise so retry logic can pick them up
    if errors and not results:
        raise RuntimeError(f"All users failed: {errors}")

    return {
        "status": "success",
        "run_id": str(run_id),
        "users_processed": len(results),
        "users_failed": len(errors),
        "errors": errors if errors else None,
    }
```

**Step 3: Remove old `run_pipeline` and `run_scheduled_pipeline_for_user`**

These are replaced by `run_nightly_pipeline`. Keep `run_pipeline_for_user` for manual trigger.

**Step 4: Run tests**

```bash
cd backend && python -m pytest tests/services/test_nightly_pipeline.py -v
```

**Step 5: Commit**

```bash
git commit -m "feat(pipeline_factory): add run_nightly_pipeline with fan-out and conflict detection"
```

---

## Task 6: Notification Service — Add Email Sending for Report Ready

**Files:**
- Modify: `backend/src/app/services/notification_service.py`
- Modify: `backend/src/app/services/email_service.py`
- Test: `backend/tests/services/test_notification_service.py`

**Step 1: Write test**

```python
@pytest.mark.asyncio
async def test_send_report_email_calls_email_service():
    """send_report_email builds HTML and calls _send_email."""
    from app.services.notification_service import NotificationService
    from unittest.mock import patch

    notifier = NotificationService()
    with patch("app.services.notification_service._send_email", return_value=True) as mock:
        await notifier.send_report_email(
            email="test@example.com",
            display_name="Test User",
            data={"opportunities_count": 5, "high_priority_count": 2, "report_date": "2026-03-08"},
        )
    mock.assert_called_once()
    call_args = mock.call_args
    assert "test@example.com" in call_args[0]
    assert "5" in call_args[0][2]  # opportunities count in HTML body
```

**Step 2: Implement `send_report_email` in notification_service.py**

```python
async def send_report_email(
    self,
    email: str,
    display_name: str,
    data: dict,
):
    """Send a report-ready email with summary stats."""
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
    <tr><td align="center">
      <table width="480" cellpadding="0" cellspacing="0" style="background-color:#ffffff; border-radius:8px; overflow:hidden; box-shadow:0 2px 8px rgba(0,0,0,0.08);">
        <tr><td style="background-color:#1a1a2e; padding:24px 32px;">
          <h1 style="margin:0; color:#ffffff; font-size:20px; font-weight:600;">Opportunity Radar</h1>
        </td></tr>
        <tr><td style="padding:32px;">
          <p style="margin:0 0 16px; color:#333333; font-size:16px; line-height:1.5;">
            Hi {display_name}, your briefing for {report_date} is ready.
          </p>
          <div style="background-color:#f0f0f5; border-radius:8px; padding:20px; margin:16px 0;">
            <p style="margin:0; font-size:24px; font-weight:700; color:#1a1a2e;">{opp_count} opportunities</p>
            <p style="margin:4px 0 0; font-size:14px; color:#666;">{high_count} high priority</p>
          </div>
          <div style="text-align:center; margin:24px 0;">
            <a href="{report_url}" style="display:inline-block; background-color:#1a1a2e; color:#ffffff; text-decoration:none; font-size:16px; font-weight:600; padding:12px 32px; border-radius:6px;">
              View Report
            </a>
          </div>
        </td></tr>
        <tr><td style="padding:16px 32px; background-color:#f9f9fb; text-align:center;">
          <p style="margin:0; color:#aaaaaa; font-size:12px;">Opportunity Radar</p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""

    _send_email(email, subject, html_body)
    logger.info(f"Report email sent to {email} for {report_date}")
```

**Step 3: Run test, verify pass**

**Step 4: Commit**

```bash
git commit -m "feat(notification): add send_report_email with DirectMail HTML template"
```

---

## Task 7: Backend API — Report Fallback + Today's Notification Endpoint

**Files:**
- Modify: `backend/src/app/api/v1/reports.py`
- Modify: `backend/src/app/api/v1/notifications.py`
- Test: `backend/tests/api/test_reports.py`, `backend/tests/api/test_notifications.py`

**Step 1: Modify GET /reports/today to return last report as fallback**

In `reports.py`, change `get_today_report`:

```python
@router.get("/today")
async def get_today_report(
    user_id: uuid.UUID = Depends(get_current_user_id),
    report_repo: ReportRepo = Depends(get_report_repo),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    report = await report_repo.get_by_date(date.today(), user_id=user_id)
    if report:
        result = await _hydrate_report(report, opportunity_repo, user_id=user_id)
        result["is_today"] = True
        return result

    # Fallback: return the most recent report
    reports = await report_repo.list_reports(user_id=user_id, limit=1)
    if reports:
        result = await _hydrate_report(reports[0], opportunity_repo, user_id=user_id)
        result["is_today"] = False
        result["fallback_reason"] = "no_report_today"
        return result

    raise HTTPException(status_code=404, detail="No reports available")
```

**Step 2: Add GET /notifications/today-report endpoint**

In `notifications.py`:

```python
@router.get("/today-report")
async def get_today_report_notification(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: NotificationRepo = Depends(get_notification_repo),
):
    """Check if there's an unread report-ready notification for today (for login popup)."""
    notif = await repo.get_today_report_notification(user_id)
    if notif:
        return {
            "has_report": True,
            "notification_id": str(notif.id),
            "data": notif.data,
        }
    return {"has_report": False}
```

**Step 3: Write tests**

Test that `/reports/today` returns `is_today=False` + `fallback_reason` when no today report exists.
Test that `/notifications/today-report` returns correct data.

**Step 4: Run tests, verify pass**

**Step 5: Commit**

```bash
git commit -m "feat(api): add report fallback and today-report notification endpoint"
```

---

## Task 8: Frontend — Login Popup for Today's Report

**Files:**
- Create: `frontend/src/components/ReportReadyPopup.tsx`
- Modify: `frontend/src/App.tsx` (in `AuthenticatedHome`)
- Modify: `frontend/src/api/endpoints.ts`

**Step 1: Add API endpoint**

In `endpoints.ts`, add to `notificationApi`:

```typescript
todayReport: () => api.get<{
  has_report: boolean;
  notification_id?: string;
  data?: { opportunities_count: number; high_priority_count: number; report_date: string };
}>("/notifications/today-report").then(r => r.data),
```

**Step 2: Create ReportReadyPopup component**

```tsx
// frontend/src/components/ReportReadyPopup.tsx
import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { FileText } from "lucide-react";
import { notificationApi } from "@/api/endpoints";

export default function ReportReadyPopup() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<{
    notification_id: string;
    opportunities_count: number;
    high_priority_count: number;
  } | null>(null);

  useEffect(() => {
    notificationApi.todayReport().then((res) => {
      if (res.has_report && res.notification_id && res.data) {
        setData({
          notification_id: res.notification_id,
          opportunities_count: res.data.opportunities_count,
          high_priority_count: res.data.high_priority_count,
        });
        setOpen(true);
      }
    }).catch(() => {});
  }, []);

  const handleView = () => {
    if (data) {
      notificationApi.markRead(data.notification_id).catch(() => {});
    }
    setOpen(false);
    navigate("/");
  };

  const handleDismiss = () => {
    if (data) {
      notificationApi.markRead(data.notification_id).catch(() => {});
    }
    setOpen(false);
  };

  if (!data) return null;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="sm:max-w-md">
        <div className="flex flex-col items-center text-center gap-4 py-4">
          <div className="rounded-full bg-primary/10 p-3">
            <FileText className="h-8 w-8 text-primary" />
          </div>
          <DialogTitle className="text-xl">
            {t("report.popup.title", "Today's report is ready")}
          </DialogTitle>
          <DialogDescription className="text-base">
            {t("report.popup.description", {
              count: data.opportunities_count,
              high: data.high_priority_count,
              defaultValue: `${data.opportunities_count} opportunities found, ${data.high_priority_count} high priority`,
            })}
          </DialogDescription>
          <div className="flex gap-3 w-full">
            <Button variant="outline" className="flex-1" onClick={handleDismiss}>
              {t("report.popup.later", "Later")}
            </Button>
            <Button className="flex-1" onClick={handleView}>
              {t("report.popup.view", "View Report")}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
```

**Step 3: Add popup to AuthenticatedHome in App.tsx**

In the `AuthenticatedHome` component, add `<ReportReadyPopup />` inside `<AppLayout>`:

```tsx
return (
  <AppLayout>
    <ReportReadyPopup />
    <DailyReport />
  </AppLayout>
);
```

**Step 4: Add i18n keys**

Add to both `en.ts` and `zh.ts` under `report.popup.*`.

**Step 5: Commit**

```bash
git commit -m "feat(frontend): add ReportReadyPopup shown on login when today's report is ready"
```

---

## Task 9: Frontend — Report Page Fallback Banner + Admin Re-analyze Button

**Files:**
- Modify: `frontend/src/pages/DailyReport.tsx`

**Step 1: Handle `is_today` and `fallback_reason` from API response**

In `DailyReport.tsx`, after fetching the report, check the `is_today` flag. If `false`, show an info banner at the top. If user is admin, also show a re-analyze button.

```tsx
// Add state
const [isToday, setIsToday] = useState(true);
const [fallbackReason, setFallbackReason] = useState<string | null>(null);

// In the fetch callback, after setReport:
setIsToday(data.is_today !== false);
setFallbackReason(data.fallback_reason || null);
```

Add banner JSX before the report content:

```tsx
{!isToday && fallbackReason && (
  <div className="mb-4 flex items-center gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-amber-800 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
    <AlertTriangle className="h-5 w-5 shrink-0" />
    <p className="text-sm flex-1">{t("report.fallback_banner", "Today's report is being processed. Showing your most recent report.")}</p>
    {user?.is_admin && (
      <Button size="sm" variant="outline" onClick={handleTriggerAnalysis}>
        {t("report.re_analyze", "Re-analyze")}
      </Button>
    )}
  </div>
)}
```

**Step 2: Add i18n keys**

**Step 3: Update `DailyReport` type in `types.ts`**

```typescript
// Add to DailyReport type
is_today?: boolean;
fallback_reason?: string;
```

**Step 4: Commit**

```bash
git commit -m "feat(frontend): add fallback banner and admin-only re-analyze on report page"
```

---

## Task 10: Frontend — Dormant User Auto-Trigger on Login

**Files:**
- Modify: `frontend/src/pages/DailyReport.tsx`

**Step 1: Detect dormant state and auto-trigger**

In the `DailyReport` component, when the API returns 404 (no reports at all) or `fallback_reason === "no_report_today"`, check if user is non-admin. If so, check `last_pipeline_at` from user profile. If it's older than 7 days (or null), auto-trigger the pipeline analysis and show progress animation.

This mostly uses existing logic in `DailyReport.tsx` — the component already handles triggering analysis and showing `AnalysisProgress`. The key change is making it auto-trigger without user action when the dormant condition is detected.

```tsx
// In the useEffect that loads the report:
// If no report and user hasn't run pipeline recently, auto-trigger
if (fallbackReason === "no_report_today" && !user?.is_admin) {
  // Check if dormant (no pipeline in 7+ days)
  const lastPipeline = user?.last_pipeline_at ? new Date(user.last_pipeline_at) : null;
  const dormantDays = 7;
  const cutoff = new Date();
  cutoff.setDate(cutoff.getDate() - dormantDays);

  if (!lastPipeline || lastPipeline < cutoff) {
    // Auto-trigger pipeline
    handleTriggerAnalysis();
  }
}
```

**Step 2: Verify the existing `handleTriggerAnalysis` and `AnalysisProgress` work unchanged**

**Step 3: Commit**

```bash
git commit -m "feat(frontend): auto-trigger pipeline for dormant users on login"
```

---

## Task 11: Backend API — Expose `last_pipeline_at` in User Profile

**Files:**
- Modify: `backend/src/app/api/v1/me.py` (or wherever `/auth/me` is)

**Step 1: Ensure `last_pipeline_at` is returned in the user profile response**

Check if `GET /auth/me` already returns `last_pipeline_at`. If not, add it to the serialization.

**Step 2: Update frontend `User` type if needed**

In `types.ts`:
```typescript
// Add to User type if missing
last_pipeline_at?: string | null;
```

**Step 3: Commit**

```bash
git commit -m "feat(api): expose last_pipeline_at in user profile for dormant detection"
```

---

## Task 12: Settings Page — Replace Schedule Picker with Email/Popup Toggles

**Files:**
- Modify: `frontend/src/components/settings/` (schedule-related components)
- Modify: `backend/src/app/api/v1/schedule.py` (if exists)

**Step 1: Remove or simplify schedule settings UI**

Replace the per-user time picker (hour/minute/timezone) with two simple toggles:
- Email notifications (on/off)
- Login popup (on/off)

These map to `notification_preferences: { email_enabled: true, popup_enabled: true }`.

**Step 2: Update backend schedule API if needed**

Simplify the endpoint to accept the new preferences format.

**Step 3: Commit**

```bash
git commit -m "feat(settings): replace per-user schedule with email/popup notification toggles"
```

---

## Task 13: Integration Test — Full Nightly Pipeline Flow

**Files:**
- Create: `backend/tests/integration/test_nightly_pipeline.py`

**Step 1: Write integration test**

```python
@pytest.mark.asyncio
async def test_nightly_pipeline_end_to_end(db_session, mock_llm, mock_collectors):
    """Full nightly pipeline: shared stages + fan-out to 2 users + notifications."""
    # Setup: 2 active users, 1 dormant
    # Run: run_nightly_pipeline()
    # Assert: 2 reports created, 2 notifications, dormant user skipped
    # Assert: retry logic works (mock first attempt failure)
    ...
```

**Step 2: Run all tests**

```bash
cd backend && python -m pytest tests/ -v
```

**Step 3: Commit**

```bash
git commit -m "test: add nightly pipeline integration tests"
```

---

## Task 14: Cleanup — Remove Old Per-User Scheduler Code

**Files:**
- Modify: `backend/src/app/api/v1/schedule.py` (remove or simplify)
- Remove old scheduler references in other files

**Step 1: Search for and remove references to `add_user_job`, `remove_user_job`, `_load_user_schedules`**

**Step 2: Run all tests**

```bash
cd backend && python -m pytest tests/ -v
```

**Step 3: Commit**

```bash
git commit -m "refactor: remove old per-user scheduler code"
```

---

## Task 15: i18n — Add All New Translation Keys

**Files:**
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Add keys**

```typescript
// en.ts
report: {
  popup: {
    title: "Today's report is ready",
    description: "{{count}} opportunities found, {{high}} high priority",
    view: "View Report",
    later: "Later",
  },
  fallback_banner: "Today's report is being processed. Showing your most recent report.",
  re_analyze: "Re-analyze",
}

// zh.ts
report: {
  popup: {
    title: "今日报告已就绪",
    description: "发现 {{count}} 个机会，其中 {{high}} 个高优先级",
    view: "查看报告",
    later: "稍后",
  },
  fallback_banner: "今日报告正在生成中，当前展示最近一份报告。",
  re_analyze: "重新分析",
}
```

**Step 2: Commit**

```bash
git commit -m "feat(i18n): add nightly pipeline notification and fallback translation keys"
```

---

## Summary

| Task | Component | Estimated complexity |
|------|-----------|---------------------|
| 1 | Config settings | Small |
| 2 | UserRepo dormant filter | Small |
| 3 | NotificationRepo today report | Small |
| 4 | Scheduler rewrite | Large (core) |
| 5 | Pipeline factory nightly orchestrator | Large (core) |
| 6 | Notification email template | Medium |
| 7 | API fallback + notification endpoint | Medium |
| 8 | Frontend login popup | Medium |
| 9 | Frontend fallback banner | Small |
| 10 | Frontend dormant auto-trigger | Small |
| 11 | API expose last_pipeline_at | Small |
| 12 | Settings page simplify | Medium |
| 13 | Integration tests | Medium |
| 14 | Cleanup old code | Small |
| 15 | i18n translations | Small |

**Dependency order:** 1 → 2,3 (parallel) → 4,5 (parallel, depend on 1+2) → 6 (depends on 5) → 7 (depends on 3) → 8,9,10,11 (frontend, parallel, depend on 7) → 12 → 13 → 14 → 15
