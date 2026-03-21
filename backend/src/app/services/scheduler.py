import asyncio
import logging
import uuid
from datetime import date, datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings, beijing_now, beijing_today

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler()

JOB_ID_NIGHTLY = "nightly_pipeline"
JOB_ID_EMAIL = "morning_email_delivery"
JOB_ID_TRACKED_REFRESH = "tracked_opportunity_refresh"


# ── Admin alerting ────────────────────────────────────────────────────


async def _alert_admin(error: str):
    """Create pipeline_failed_alert notifications for all active admins."""
    from sqlalchemy import select
    from app.models.database import async_session
    from app.models.user import User
    from app.repos.notification_repo import NotificationRepo

    try:
        async with async_session() as db:
            result = await db.execute(
                select(User).where(
                    User.is_admin == True,  # noqa: E712
                    User.is_active == True,  # noqa: E712
                )
            )
            admins = result.scalars().all()

            if not admins:
                logger.warning("No active admin users found for pipeline failure alert")
                return

            repo = NotificationRepo(db)
            for admin in admins:
                await repo.create(
                    user_id=admin.id,
                    type="pipeline_failed_alert",
                    title="pipeline_failed_alert",
                    message=error[:500],
                    data={"date": str(beijing_today()), "error": error[:2000]},
                )

            logger.info(
                f"Pipeline failure alert sent to {len(admins)} admin(s)"
            )
    except Exception:
        logger.error("Failed to send admin alert notifications", exc_info=True)


# ── Nightly pipeline with retry ──────────────────────────────────────


async def _run_nightly_with_retry(
    max_retries: int = settings.nightly_max_retries,
    retry_interval: int = settings.nightly_retry_interval_minutes,
) -> dict | None:
    """Run the nightly pipeline with retry logic.

    - Wraps pipeline in total timeout (nightly_pipeline_timeout_minutes).
    - On TimeoutError: marks running run as failed, preserves resume_run_id.
    - On permanent errors: alerts admin immediately, no retry.
    - On recoverable/transient errors: retry after interval.
    """
    from app.services.pipeline_factory import run_nightly_pipeline

    total_attempts = 1 + max_retries
    resume_run_id = None
    last_error = None
    pipeline_timeout = settings.nightly_pipeline_timeout_minutes * 60

    for attempt in range(1, total_attempts + 1):
        try:
            logger.info(
                f"Nightly pipeline attempt {attempt}/{total_attempts}"
                + (f" (resuming run {resume_run_id})" if resume_run_id else "")
            )
            result = await asyncio.wait_for(
                run_nightly_pipeline(resume_run_id=resume_run_id),
                timeout=pipeline_timeout,
            )
            logger.info(f"Nightly pipeline completed on attempt {attempt}: {result}")
            return result

        except asyncio.TimeoutError:
            last_error = (
                f"Pipeline timed out after {settings.nightly_pipeline_timeout_minutes} minutes"
            )
            logger.error(
                f"Nightly pipeline attempt {attempt}/{total_attempts} timed out"
            )
            # CancelledError bypassed pipeline's mark_failed — do it from here
            resume_run_id = await _mark_running_run_as_failed(last_error)

            if attempt < total_attempts:
                logger.info(f"Retrying in {retry_interval} minutes...")
                await asyncio.sleep(retry_interval * 60)

        except Exception as e:
            last_error = str(e)
            logger.error(
                f"Nightly pipeline attempt {attempt}/{total_attempts} failed: {e}",
                exc_info=True,
            )

            resume_run_id = await _get_latest_failed_run_id()

            # Check error classification for smart retry
            error_class = await _get_run_error_class(resume_run_id)

            if error_class == "permanent":
                error_msg = (
                    f"Nightly pipeline permanent failure (no retry): {last_error}"
                )
                logger.error(error_msg)
                await _alert_admin(error_msg)
                return None

            if attempt < total_attempts:
                logger.info(
                    f"Retrying in {retry_interval} minutes... "
                    f"(error_class={error_class})"
                )
                await asyncio.sleep(retry_interval * 60)

    # All attempts exhausted
    error_msg = (
        f"Nightly pipeline failed after {total_attempts} attempts. "
        f"Last error: {last_error}"
    )
    logger.error(error_msg)
    await _alert_admin(error_msg)
    return None


async def _get_latest_failed_run_id():
    """Get the run_id of the latest failed PipelineRun for resume."""
    from app.models.database import async_session
    from app.repos.pipeline_run_repo import PipelineRunRepo

    try:
        async with async_session() as db:
            repo = PipelineRunRepo(db)
            run = await repo.get_latest_failed_run()
            if run:
                logger.info(f"Found failed run {run.id} for resume")
                return run.id
    except Exception:
        logger.debug("Could not fetch latest failed run for resume", exc_info=True)
    return None


async def _mark_running_run_as_failed(error: str) -> uuid.UUID | None:
    """Find today's running PipelineRun and mark it as failed.

    Used when asyncio.wait_for cancels the pipeline coroutine,
    bypassing the pipeline's own mark_failed logic.
    """
    from app.models.database import async_session
    from app.repos.pipeline_run_repo import PipelineRunRepo

    try:
        async with async_session() as db:
            repo = PipelineRunRepo(db)
            run_id = await repo.mark_running_as_failed(error, error_class="transient")
            if run_id:
                logger.info(f"Marked running run {run_id} as failed for resume")
            return run_id
    except Exception:
        logger.debug("Could not mark running run as failed", exc_info=True)
    return None


async def _get_run_error_class(run_id: uuid.UUID | None) -> str | None:
    """Get the error_class of a failed pipeline run."""
    if not run_id:
        return None

    from app.models.database import async_session
    from app.repos.pipeline_run_repo import PipelineRunRepo

    try:
        async with async_session() as db:
            repo = PipelineRunRepo(db)
            return await repo.get_run_error_class(run_id)
    except Exception:
        logger.debug("Could not fetch error class", exc_info=True)
    return None


# ── Email delivery ────────────────────────────────────────────────────


async def _deliver_pending_emails():
    """Send report emails for today's report_ready notifications.

    NOTE: Email delivery is temporarily disabled (feature coming soon).
    """
    logger.info("Email delivery is temporarily disabled — skipping")
    return


# ── Startup recovery ─────────────────────────────────────────────────


async def _check_incomplete_run():
    """On startup: clean up stale runs and resume today's failed run if found."""
    from sqlalchemy import select
    from app.models.database import async_session
    from app.models.pipeline_run import PipelineRun
    from app.repos.pipeline_run_repo import PipelineRunRepo

    today_start = datetime.combine(beijing_today(), datetime.min.time()).replace(
        tzinfo=timezone.utc
    )

    try:
        # 1. Mark any stale runs as failed (process died before cleanup)
        async with async_session() as db:
            repo = PipelineRunRepo(db)
            cleaned = await repo.mark_stale_runs_failed(
                timeout_minutes=settings.nightly_stale_timeout_minutes,
            )
            if cleaned:
                logger.info(f"Startup: cleaned up {cleaned} stale pipeline run(s)")

        # 2. Check for today's failed run that can be resumed
        async with async_session() as db:
            stmt = (
                select(PipelineRun)
                .where(
                    PipelineRun.status == "failed",
                    PipelineRun.started_at >= today_start,
                )
                .order_by(PipelineRun.started_at.desc())
                .limit(1)
            )
            result = await db.execute(stmt)
            run = result.scalar_one_or_none()

        if run:
            logger.info(
                f"Found failed pipeline run {run.id} "
                f"(failed_stage={run.failed_stage}, started={run.started_at}). "
                f"Scheduling resume..."
            )
            loop = asyncio.get_running_loop()
            loop.create_task(
                _run_nightly_with_retry(
                    max_retries=settings.nightly_max_retries,
                    retry_interval=settings.nightly_retry_interval_minutes,
                )
            )
        else:
            logger.info("No incomplete pipeline runs found for today")

    except Exception:
        logger.error("Failed to check for incomplete runs", exc_info=True)


# ── Job setup ─────────────────────────────────────────────────────────


def _add_nightly_job():
    """Add the nightly pipeline cron job."""
    trigger = CronTrigger(
        hour=settings.nightly_pipeline_hour,
        minute=settings.nightly_pipeline_minute,
        timezone=settings.nightly_pipeline_timezone,
    )
    scheduler.add_job(
        _run_nightly_with_retry,
        trigger=trigger,
        id=JOB_ID_NIGHTLY,
        replace_existing=True,
        misfire_grace_time=3600,
    )
    logger.info(
        f"Nightly pipeline job scheduled at "
        f"{settings.nightly_pipeline_hour:02d}:{settings.nightly_pipeline_minute:02d} "
        f"{settings.nightly_pipeline_timezone}"
    )


def _add_email_delivery_job():
    """Add the morning email delivery cron job."""
    trigger = CronTrigger(
        hour=settings.nightly_email_hour,
        minute=0,
        timezone=settings.nightly_pipeline_timezone,
    )
    scheduler.add_job(
        _deliver_pending_emails,
        trigger=trigger,
        id=JOB_ID_EMAIL,
        replace_existing=True,
        misfire_grace_time=3600,
    )
    logger.info(
        f"Email delivery job scheduled at "
        f"{settings.nightly_email_hour:02d}:00 "
        f"{settings.nightly_pipeline_timezone}"
    )


# ── Tracked opportunity refresh ───────────────────────────────────────


async def _run_tracked_refresh():
    """Worker for tracked opportunity refresh job."""
    from app.services.pipeline_factory import run_tracked_refresh

    logger.info("Starting tracked opportunity refresh")
    try:
        result = await run_tracked_refresh()
        logger.info("Tracked refresh completed: %s", result)
    except Exception:
        logger.exception("Tracked refresh failed")


def _add_tracked_refresh_job():
    """Add the tracked opportunity refresh cron job."""
    trigger = CronTrigger(
        hour=settings.tracked_refresh_hour,
        minute=settings.tracked_refresh_minute,
        timezone=settings.nightly_pipeline_timezone,
    )
    scheduler.add_job(
        _run_tracked_refresh,
        trigger=trigger,
        id=JOB_ID_TRACKED_REFRESH,
        replace_existing=True,
        misfire_grace_time=3600,
    )
    logger.info(
        "Tracked refresh job scheduled at %02d:%02d %s",
        settings.tracked_refresh_hour,
        settings.tracked_refresh_minute,
        settings.nightly_pipeline_timezone,
    )


# ── Public interface (called from main.py lifespan) ───────────────────


def init_scheduler():
    """Initialize and start the scheduler with nightly pipeline and email jobs."""
    scheduler.start()
    logger.info("Scheduler started")

    _add_nightly_job()
    _add_email_delivery_job()
    _add_tracked_refresh_job()

    # Check for incomplete runs from today and resume if needed
    loop = asyncio.get_running_loop()
    loop.create_task(_check_incomplete_run())


def shutdown_scheduler():
    """Shut down the scheduler gracefully."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler shut down")
