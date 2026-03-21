# Nightly Pipeline & Morning Report Delivery Design

## Overview

Replace the current per-user scheduled pipeline with a single global nightly run. The system runs once at 03:00 Beijing time, generates personalized reports for all active users, and delivers them through three channels so users have fresh reports waiting each morning.

## Current State

- `scheduler.py`: APScheduler with per-user CronTrigger, each user gets an independent full pipeline run
- Pipeline already has shared/per-user split (Stages 1-2 shared, Stages 3-4 personalized) but scheduler doesn't leverage this — N users = N redundant collection + filter + cluster runs
- `NotificationService` exists with `notify_report_ready` / `notify_report_failed`
- `pipeline_runs` / `pipeline_user_runs` tables track shared and per-user stage status
- Resume from `failed_stage` is already implemented

## Design

### 1. Global Nightly Schedule

**Single CronJob** replaces all per-user jobs:
- **Time**: 03:00 Beijing (UTC 19:00)
- **Configurable via**: `NIGHTLY_PIPELINE_HOUR=3`, `NIGHTLY_PIPELINE_MINUTE=0`, `NIGHTLY_PIPELINE_TIMEZONE=Asia/Shanghai`

Scheduler changes:
- Remove `add_user_job` / `remove_user_job` / per-user schedule loading
- Add single `add_nightly_job()` on startup
- Keep `remove_user_job` for backwards compat during transition (no-op)

### 2. Execution Flow

```
03:00  Shared Stages (run once)
       Collect from all sources
       -> Stage 1: Filter
       -> Stage 2: Cluster + Evidence Extraction + Market Research

03:04  Per-User Fan-out (concurrent, max 5)
       For each active user (concurrency=5, configurable):
         -> Stage 2.7: Profile Pre-matching
         -> Stage 3: Deep Analysis + Synthesis
         -> Stage 4: Report Generation
         -> Notify (in-app + email)

03:05+ All done (typical case)
```

**Concurrency control**: `asyncio.Semaphore(settings.nightly_fan_out_concurrency)` (default: 5). Each user's Stage 3-4 runs independently; one user's failure does not affect others.

### 3. Retry Strategy

- **Max retries**: 3 (total 4 attempts)
- **Retry interval**: 10 minutes
- **Resume**: Retry from `failed_stage`, not from scratch (leverages existing `pipeline_runs` checkpointing)
- **Scope**: Shared stage failure retries the whole pipeline; per-user failure retries only that user's stages

```
03:00  Attempt 1
03:10  Attempt 2 (if failed, resume from failed_stage)
03:20  Attempt 3
03:30  Attempt 4
03:40  Give up -> alert admin, users fall back to last successful report
```

Worst case finishes at 03:40, well before morning.

### 4. Three-Layer Notification

After each user's report is generated:

#### 4a. In-App Notification
- Write to `notifications` table (existing `notify_report_ready`)
- No changes needed beyond current implementation

#### 4b. Email Push
- Send summary email via Alibaba Cloud DirectMail (infrastructure exists from account system)
- Content: brief summary (opportunity count, top 3 highlights), CTA button to open full report
- **User-controllable**: toggle in settings (`notification_preferences.email_enabled`, default: true)
- Only sent on successful report generation

#### 4c. Login Popup (New)
- When user opens the web app, check if there's an unread report-ready notification for today
- If yes: show a modal/dialog — "Today's report is ready: N opportunities found, M high priority"
- CTA button: "View Report" -> navigates to report page
- Dismiss marks the notification as read (popup won't show again)
- **Not shown** when pipeline failed (no today's report)

### 5. Report Page Display Logic

| Scenario | What user sees |
|----------|---------------|
| Today's report exists | Today's report, no extra UI |
| Today's report missing (pipeline failed/pending) | Last successful report + info banner: "Today's report is being processed" |
| Today's report missing + user is admin | Same as above + "Re-analyze" button (triggers manual pipeline via existing `/analyze/stream`) |
| No reports at all (new user) | Empty state with explanation |

**Key rules:**
- "Re-analyze" button is **admin-only** (check `user.is_admin` or equivalent role)
- Banner is informational and non-alarming
- Last successful report loads from most recent `daily_reports` entry with `status=completed`

### 6. Admin Alerting

When all 4 attempts fail:
- Log error with full traceback
- Create admin notification in `notifications` table (type: `pipeline_failed_alert`)
- Optionally send email to admin (reuse DirectMail)
- Store failure details in `pipeline_runs` table (already has `failed_stage`, `error_message`)

### 7. Configuration

New settings in `config.py`:

```python
# Nightly pipeline
nightly_pipeline_hour: int = 3          # Beijing time
nightly_pipeline_minute: int = 0
nightly_pipeline_timezone: str = "Asia/Shanghai"
nightly_fan_out_concurrency: int = 5
nightly_max_retries: int = 3
nightly_retry_interval_minutes: int = 10
```

Remove (or deprecate):
- `analysis_cron_hour` / `analysis_cron_minute` (replaced by nightly_pipeline_* settings)
- Per-user `notification_preferences.schedule.hour/minute/timezone` (keep `email_enabled` toggle)

### 8. Data Model Changes

**User model**: Add `is_admin: bool` field (default False) for admin-only features like re-analyze button.

**notification_preferences**: Simplify from per-user schedule to just delivery preferences:
```json
{
  "email_enabled": true,
  "popup_enabled": true
}
```

### 9. Files to Modify

**Backend:**
- `services/scheduler.py` — rewrite: single global job, retry loop, fan-out orchestration
- `services/pipeline_factory.py` — add `run_nightly_pipeline()` function (shared stages + fan-out)
- `services/pipeline.py` — add `run_shared_stages()` and `run_user_stages(shared_result)` methods
- `services/notification_service.py` — add `send_report_email()`, `notify_admin_pipeline_failed()`
- `config.py` — add nightly_pipeline_* settings, remove old cron settings
- `models/user.py` — add `is_admin` field
- `api/v1/reports.py` — add fallback-to-last-report logic
- `api/v1/notifications.py` — add endpoint for checking today's unread report notification

**Frontend:**
- New `ReportReadyPopup` component — modal shown on login when today's report is ready
- `App.tsx` or layout — check for unread report notification on mount, show popup
- Report page — add info banner + conditional admin re-analyze button
- Settings page — replace schedule time picker with email/popup toggles

### 10. Edge Cases & Architectural Notes

#### 10a. Manual Trigger vs Nightly Batch Conflict
If a user manually triggers analysis near 03:00 (or anytime), and the nightly batch also tries to run their per-user stages, duplicate reports could be created. **Solution**: Before running per-user stages, check `pipeline_user_runs` — if the user already has a running or recently completed run for today, skip them in the nightly batch.

#### 10b. Retry Idempotency
When retrying after partial failure, some users may have already received their reports. The retry must **only process users who failed or were not yet processed**. Check `pipeline_user_runs` status for the current `run_id` before fan-out: skip users with `status=completed`.

#### 10c. Per-User Database Session Isolation
Current `create_pipeline()` shares one `async_session()` across all repos. For nightly batch processing N users, a single long-lived session risks connection timeouts and transaction bloat. **Solution**: Create a fresh `async_session()` per user in the fan-out loop, close it when that user's stages complete.

#### 10d. Email Delivery Timing
Reports finish at ~03:05 but sending emails at 3am is poor UX and risks spam filtering for batch sends. **Solution**: Decouple report generation from email delivery. Generate reports at 03:00, queue emails, send them at 07:00-08:00 Beijing time via a separate scheduled job. In-app notifications and the login popup are immediate.

#### 10e. Process Restart Recovery
If the server restarts mid-pipeline (deploy, OOM, crash), in-memory state is lost. **Solution**: On startup, check `pipeline_runs` for any run with `status=running` and `started_at` today. If found, resume it automatically instead of waiting for the next 03:00 trigger.

#### 10f. Dormant User Optimization
Users who haven't logged in for 7+ days are skipped in the nightly batch to save LLM tokens. When a dormant user logs back in, the system **automatically triggers a pipeline run** (no button needed) — the frontend shows a progress animation identical to the onboarding first-run experience ("Generating your latest report..."). Once the report completes, the user lands on the fresh report page as normal.

This means the "Re-analyze" button logic is:
- **Normal user, today's report exists**: no button
- **Normal user, today's report missing (pipeline failed)**: no button, sees last report + info banner
- **Normal user, dormant returning**: no button, auto-triggered pipeline with progress animation
- **Admin, today's report missing**: "Re-analyze" button visible

#### 10g. Scaling Boundary (Known, Not Urgent)
At concurrency=5, each user's Stage 3-4 takes ~1 minute: 100 users = 20 min, 500 users = 100 min, 1000 users = 200 min. At ~500+ users the pipeline may not finish before the 07:00 email window. Mitigation when needed: increase concurrency, shard into parallel workers, or stagger fan-out. Not a concern for early stage.

#### 10h. Report Date Semantics
The report generated at 03:00 on March 8th is labeled as the **March 8th report** ("today's morning briefing"). It contains data collected from the past 24 hours. The date reflects when the user reads it, not when the data was posted.

### 11. Migration Path

1. Deploy new nightly scheduler alongside old per-user scheduler
2. Migrate `notification_preferences` to new format
3. Remove old per-user scheduler code
4. Alembic migration for `is_admin` field + preferences cleanup
