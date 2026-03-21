# Product Feedback Channel

## Overview

Add a product-level feedback channel so users can report bugs, suggest features, or send general messages. Feedback is stored in the database and reviewed by admins via a dedicated management page.

## Data Model

New `feedback_submissions` table:

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | UUID | PK, default gen | Primary key |
| user_id | UUID | FK → users.id, NOT NULL, ON DELETE CASCADE | Submitter |
| type | VARCHAR | NOT NULL | `bug`, `suggestion`, `other` |
| title | VARCHAR | NOT NULL | Brief summary |
| content | TEXT | NOT NULL | Detailed description |
| status | VARCHAR | NOT NULL, default `pending` | `pending` → `read` → `resolved` / `dismissed` |
| admin_note | TEXT | nullable | Admin's internal note |
| created_at | TIMESTAMP | NOT NULL, default now | Submission time |
| updated_at | TIMESTAMP | NOT NULL, default now, onupdate now | Last status change |

Index: `(status, created_at DESC)` for admin listing queries.

Model name: `FeedbackSubmission` (avoids conflict with existing `OpportunityFeedback` model).

## Backend API

### User Endpoints

**`POST /api/v1/feedback`** — Submit feedback

- Auth: `get_current_user_id` (Bearer JWT)
- Rate limit: 5 requests per hour per user (via existing `slowapi` Limiter)
- Request body:
  ```json
  {
    "type": "bug" | "suggestion" | "other",
    "title": "string (required, max 200)",
    "content": "string (required, max 5000)"
  }
  ```
- Response: `201 Created` with `{ id, type, title, created_at }`

### Admin Endpoints

**`GET /api/v1/admin/feedback`** — List feedback

- Auth: admin-only
- Query params: `?status=pending&type=bug&page=1&page_size=20`
- Response: paginated list sorted by `created_at DESC`
  ```json
  {
    "items": [{ "id", "user_id", "user_email", "user_display_name", "type", "title", "content", "status", "admin_note", "created_at", "updated_at" }],
    "total": 42,
    "page": 1,
    "page_size": 20
  }
  ```

**`PATCH /api/v1/admin/feedback/{id}`** — Update feedback status/note

- Auth: admin-only
- Request body:
  ```json
  {
    "status?": "read" | "resolved" | "dismissed",
    "admin_note?": "string"
  }
  ```
- Response: updated feedback object

### Backend Layer Structure

```
models/feedback_submission.py      → SQLAlchemy model
repos/feedback_submission_repo.py  → Repository (create, list with filters + user JOIN, get_by_id, update)
api/v1/feedback_submission.py       → Router with user + admin endpoints
```

Repository registered in `api/deps.py` via `get_feedback_submission_repo` dependency.

Router registered in `main.py` via `include_router` following existing pattern.

## Frontend — User Feedback Dialog

### Entry Point

Sidebar footer (`app-sidebar.tsx`): add a `MessageSquarePlus` icon button between NotificationBell and Settings. Clicking opens `FeedbackDialog`.

### Component: `components/feedback-dialog.tsx`

- **Type selector**: 3 toggle buttons — Bug (🐛), Suggestion (💡), Other (💬). Default: none selected (required).
- **Title**: `Input` component, required, placeholder "Brief summary".
- **Content**: `Textarea` component, required, placeholder "Describe in detail...".
- **Footer**: Cancel + Submit buttons.
- **On submit**: Call `POST /api/v1/feedback`, show success toast ("Thanks for your feedback!"), close dialog, reset form.
- **Validation**: All fields required. Submit button disabled until form is valid.

### API Layer

Add `feedbackApi` to `api/endpoints.ts`:
- `submit(data: { type, title, content })` → POST `/feedback`

### TypeScript Types (`api/types.ts`)

```typescript
interface FeedbackSubmissionRequest {
  type: "bug" | "suggestion" | "other"
  title: string
  content: string
}

interface FeedbackSubmissionResponse {
  id: string
  type: string
  title: string
  created_at: string
}

interface AdminFeedbackItem {
  id: string
  user_id: string
  user_email: string
  user_display_name: string
  type: string
  title: string
  content: string
  status: string
  admin_note: string | null
  created_at: string
  updated_at: string
}

interface AdminFeedbackListResponse {
  items: AdminFeedbackItem[]
  total: number
  page: number
  page_size: number
}

interface UpdateFeedbackRequest {
  status?: "read" | "resolved" | "dismissed"
  admin_note?: string
}
```

## Frontend — Admin Feedback Page

### Route

`/admin/feedback` — lazy-loaded `pages/AdminFeedback.tsx`. Add `<Route>` in `App.tsx` wrapped with `RequireAuth > RequireAdmin > AppLayout` following existing admin route pattern.

### Sidebar

Add to `adminNavItems` in `app-sidebar.tsx`:
```
{ path: "/admin/feedback", labelKey: "nav.adminFeedback", icon: Inbox }
```

### Page Layout

- **Header**: "Feedback" title with unread count badge.
- **Filter bar**: Type filter (All / Bug / Suggestion / Other) + Status filter (All / Pending / Read / Resolved / Dismissed).
- **Table/List**: Columns — Type (color-coded badge), Title, User, Time (relative), Status (badge).
- **Detail expansion**: Click a row to expand inline, showing full content. Actions: status dropdown + admin note textarea + save button.
- **Pagination**: Bottom pagination controls.

### API Layer

Add to `feedbackApi` in `api/endpoints.ts`:
- `list(params: { status?, type?, page?, page_size? })` → GET `/admin/feedback`
- `update(id, data: { status?, admin_note? })` → PATCH `/admin/feedback/{id}`

## i18n

Add `feedback` namespace to both `en.ts` and `zh.ts`:

```
feedback.title: "Feedback" / "反馈"
feedback.submit: "Send Feedback" / "发送反馈"
feedback.subtitle: "Tell us what you think" / "告诉我们你的想法"
feedback.typeBug: "Bug Report" / "Bug 报告"
feedback.typeSuggestion: "Suggestion" / "功能建议"
feedback.typeOther: "Other" / "其他"
feedback.titleLabel: "Title" / "标题"
feedback.titlePlaceholder: "Brief summary" / "简要描述"
feedback.contentLabel: "Description" / "详细描述"
feedback.contentPlaceholder: "Describe in detail..." / "详细说明..."
feedback.cancel: "Cancel" / "取消"
feedback.send: "Submit" / "提交"
feedback.success: "Thanks for your feedback!" / "感谢你的反馈！"
feedback.statusPending: "Pending" / "待处理"
feedback.statusRead: "Read" / "已读"
feedback.statusResolved: "Resolved" / "已解决"
feedback.statusDismissed: "Dismissed" / "已忽略"
nav.feedback: "Feedback" / "反馈"
nav.adminFeedback: "Feedback" / "用户反馈"
```

## Alembic Migration

New migration: `add_feedback_submissions_table`
- Create `feedback_submissions` table with all columns
- Add index on `(status, created_at)`
- Import model in `alembic/env.py`

## Scope Exclusions

- No email notification on new feedback (admin checks manually)
- No file/screenshot upload (text only for v1)
- No public feedback board or voting
- No user-facing feedback history (admin-only view)
