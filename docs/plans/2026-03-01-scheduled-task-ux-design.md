# Scheduled Task UX Design

## Problem

Users cannot configure when their daily analysis runs. The backend has a global APScheduler cron job (UTC 23:00) that runs for all users at the same time. There is no per-user scheduling, no execution history tracking, and no notification when analysis completes.

## Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Schedule granularity | 1x daily + manual trigger anytime | Cost control for SaaS; each run = multiple LLM calls |
| Scheduling approach | Per-user APScheduler jobs (Plan A) | Already using APScheduler; simple for <1000 users |
| Notification | In-app (nav badge + toast) + email (interface only) | Email service not ready yet, design interface first |
| Settings UI | New section in existing Settings page | Keep all configuration centralized |
| Execution history | Enhance existing "My Reports" page | Reports already map 1:1 to pipeline runs |
| New user default | Scheduled analysis OFF | User must opt-in |

## Design

### 1. Data Model Changes

#### User.notification_preferences JSONB structure

```json
{
  "schedule": {
    "enabled": false,
    "hour": 8,
    "minute": 0,
    "timezone": "Asia/Shanghai"
  },
  "notify": {
    "in_app": true,
    "email": false
  }
}
```

#### DailyReport — new columns

| Column | Type | Default | Description |
|--------|------|---------|-------------|
| `trigger_type` | String(20) | `null` | "scheduled" or "manual" |
| `started_at` | TIMESTAMP(tz) | `null` | Pipeline start time |
| `completed_at` | TIMESTAMP(tz) | `null` | Pipeline completion time |
| `status` | String(20) | `null` | "running", "completed", "failed" |
| `error_message` | Text | `null` | Error details on failure |

#### New table: notifications

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `user_id` | UUID FK → users | indexed |
| `type` | String(50) | "report_ready", "report_failed" |
| `title` | String(255) | Display title |
| `message` | Text | Detail message |
| `data` | JSONB | {"report_id": "...", "report_date": "..."} |
| `is_read` | Boolean | Default false |
| `created_at` | TIMESTAMP(tz) | |

### 2. API Endpoints

#### Schedule

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/schedule` | Get user's schedule config |
| `PUT` | `/api/v1/schedule` | Update schedule config |

#### Notifications

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/notifications` | List notifications (paginated) |
| `GET` | `/api/v1/notifications/unread-count` | Get unread count |
| `POST` | `/api/v1/notifications/{id}/read` | Mark as read |
| `POST` | `/api/v1/notifications/read-all` | Mark all as read |

#### Existing endpoints modified

- `POST /api/v1/analyze/trigger` — records `trigger_type=manual` on the DailyReport
- `GET /api/v1/reports/today` — includes new execution metadata fields

### 3. Backend Scheduler Changes

**Startup:**
1. Query all users with `schedule.enabled = true`
2. For each user, add an APScheduler cron job: `run_scheduled_pipeline(user_id)` at their configured time
3. Job ID format: `user_daily_{user_id}`

**When user updates schedule:**
1. `PUT /schedule` handler validates input
2. Updates `notification_preferences` in DB
3. If enabled: add/modify APScheduler job
4. If disabled: remove APScheduler job

**Pipeline completion hook:**
1. Update DailyReport with `completed_at`, `status`
2. Create Notification record
3. If user has `notify.email = true`: call `EmailService.send_report_ready(user, report)` (noop for now)

### 4. Email Service Interface

```python
class EmailService(ABC):
    @abstractmethod
    async def send_report_ready(self, user: User, report: DailyReport) -> None: ...

    @abstractmethod
    async def send_report_failed(self, user: User, error: str) -> None: ...

class NoopEmailService(EmailService):
    """Placeholder until email service is integrated."""
    async def send_report_ready(self, user, report):
        logger.info(f"Email not configured: would notify {user.email} about report {report.id}")

    async def send_report_failed(self, user, error):
        logger.info(f"Email not configured: would notify {user.email} about failure")
```

### 5. Frontend Changes

#### Settings page — two new sections

**Scheduled Analysis section:**
- Toggle: enable/disable daily analysis
- Time picker: hour and minute selectors
- Timezone selector (default from browser)
- Status line: "Next run: tomorrow 08:00 CST" (when enabled)

**Notification Preferences section:**
- Toggle: in-app notifications (default ON)
- Toggle: email notifications (disabled state, "Coming soon" label)

#### Navigation bar

- Bell icon next to user avatar area
- Red badge with unread count (hidden when 0)
- Click opens dropdown with recent notifications
- Each notification item: icon + title + relative time + click to navigate

#### "My Reports" page enhancements

- Report cards show: trigger type badge (scheduled/manual), duration, status indicator
- Failed runs show with red status + error summary
- Running state shows with spinner + progress

### 6. i18n Keys (zh + en)

Schedule and notification related strings for both languages.
