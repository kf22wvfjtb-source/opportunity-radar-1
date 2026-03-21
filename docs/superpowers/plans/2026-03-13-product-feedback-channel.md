# Product Feedback Channel Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a product-level feedback channel with user submission dialog and admin management page.

**Architecture:** New `feedback_submissions` table with `FeedbackSubmissionRepo`. User submits via sidebar Dialog, admin manages via `/admin/feedback` page. Rate-limited POST endpoint, paginated admin listing with user JOIN.

**Tech Stack:** FastAPI + SQLAlchemy async + PostgreSQL (backend), React + shadcn/ui + Tailwind (frontend), slowapi rate limiting, Alembic migration.

**Spec:** `docs/superpowers/specs/2026-03-13-product-feedback-channel-design.md`

---

## Chunk 1: Backend (Model + Repo + API + Tests)

### Task 1: Model + Migration

**Files:**
- Create: `backend/src/app/models/feedback_submission.py`
- Modify: `backend/alembic/env.py`

- [ ] **Step 1: Create the FeedbackSubmission model**

```python
# backend/src/app/models/feedback_submission.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Text, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


class FeedbackSubmission(Base):
    __tablename__ = "feedback_submissions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(20), nullable=False)  # bug, suggestion, other
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )  # pending, read, resolved, dismissed
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        Index("idx_feedback_status_created", "status", "created_at"),
    )
```

- [ ] **Step 2: Add model import to alembic/env.py**

Add after the last model import in `backend/alembic/env.py`:

```python
from app.models.feedback_submission import FeedbackSubmission  # noqa: F401
```

- [ ] **Step 3: Generate Alembic migration**

Run: `cd backend && alembic revision --autogenerate -m "add feedback_submissions table"`

Expected: New migration file created in `backend/alembic/versions/`

- [ ] **Step 4: Apply migration**

Run: `cd backend && alembic upgrade head`

Expected: Migration applied successfully

- [ ] **Step 5: Commit**

```bash
git add backend/src/app/models/feedback_submission.py backend/alembic/env.py backend/alembic/versions/*feedback*
git commit -m "feat(feedback): add FeedbackSubmission model and migration"
```

---

### Task 2: Repository

**Files:**
- Create: `backend/src/app/repos/feedback_submission_repo.py`
- Create: `backend/tests/repos/test_feedback_submission_repo.py`
- Modify: `backend/src/app/api/deps.py`

- [ ] **Step 1: Write failing tests for the repo**

Tests use `AsyncMock` sessions following the existing `test_interaction_repo.py` pattern — no real database needed.

```python
# backend/tests/repos/test_feedback_submission_repo.py
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.feedback_submission import FeedbackSubmission
from app.repos.feedback_submission_repo import FeedbackSubmissionRepo


def test_repo_instantiates():
    session = AsyncMock()
    repo = FeedbackSubmissionRepo(session)
    assert repo.session is session


@pytest.mark.anyio
async def test_create_adds_and_commits():
    session = AsyncMock()
    repo = FeedbackSubmissionRepo(session)
    user_id = uuid.uuid4()

    await repo.create(user_id=user_id, type="bug", title="Broken", content="Details")

    session.add.assert_called_once()
    added = session.add.call_args[0][0]
    assert isinstance(added, FeedbackSubmission)
    assert added.user_id == user_id
    assert added.type == "bug"
    assert added.title == "Broken"
    assert added.content == "Details"
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(added)


@pytest.mark.anyio
async def test_get_by_id_found():
    mock_fb = MagicMock(spec=FeedbackSubmission)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_fb

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.get_by_id(uuid.uuid4())
    assert result is mock_fb
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_get_by_id_not_found():
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.get_by_id(uuid.uuid4())
    assert result is None


@pytest.mark.anyio
async def test_list_executes_query():
    items = [MagicMock(), MagicMock()]
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = items

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.list(status="pending", type="bug", limit=10, offset=0)
    assert result == items
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_count_returns_scalar():
    mock_result = MagicMock()
    mock_result.scalar_one.return_value = 5

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.count(type="bug")
    assert result == 5
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_update_changes_fields():
    mock_fb = MagicMock(spec=FeedbackSubmission)
    mock_fb.status = "pending"
    mock_fb.admin_note = None
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_fb

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.update(uuid.uuid4(), status="read", admin_note="Noted")
    assert result is mock_fb
    assert mock_fb.status == "read"
    assert mock_fb.admin_note == "Noted"
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(mock_fb)


@pytest.mark.anyio
async def test_update_not_found():
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.update(uuid.uuid4(), status="read")
    assert result is None
    session.commit.assert_not_awaited()


@pytest.mark.anyio
async def test_list_with_users_executes_join_query():
    rows = [
        (MagicMock(spec=FeedbackSubmission), "user@test.com", "Test User"),
    ]
    mock_result = MagicMock()
    mock_result.all.return_value = rows

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = FeedbackSubmissionRepo(session)

    result = await repo.list_with_users(status="pending")
    assert len(result) == 1
    fb, email, name = result[0]
    assert email == "user@test.com"
    assert name == "Test User"
    session.execute.assert_awaited_once()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/repos/test_feedback_submission_repo.py -v`

Expected: FAIL — `ModuleNotFoundError: No module named 'app.repos.feedback_submission_repo'`

- [ ] **Step 3: Implement the repository**

```python
# backend/src/app/repos/feedback_submission_repo.py
import uuid

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feedback_submission import FeedbackSubmission
from app.models.user import User


class FeedbackSubmissionRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: uuid.UUID,
        type: str,
        title: str,
        content: str,
    ) -> FeedbackSubmission:
        fb = FeedbackSubmission(
            user_id=user_id,
            type=type,
            title=title,
            content=content,
        )
        self.session.add(fb)
        await self.session.commit()
        await self.session.refresh(fb)
        return fb

    async def get_by_id(self, fb_id: uuid.UUID) -> FeedbackSubmission | None:
        result = await self.session.execute(
            select(FeedbackSubmission).where(FeedbackSubmission.id == fb_id)
        )
        return result.scalar_one_or_none()

    async def list(
        self,
        status: str | None = None,
        type: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[FeedbackSubmission]:
        stmt = select(FeedbackSubmission)
        if status:
            stmt = stmt.where(FeedbackSubmission.status == status)
        if type:
            stmt = stmt.where(FeedbackSubmission.type == type)
        stmt = stmt.order_by(FeedbackSubmission.created_at.desc())
        stmt = stmt.limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count(
        self,
        status: str | None = None,
        type: str | None = None,
    ) -> int:
        stmt = select(func.count(FeedbackSubmission.id))
        if status:
            stmt = stmt.where(FeedbackSubmission.status == status)
        if type:
            stmt = stmt.where(FeedbackSubmission.type == type)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def update(
        self,
        fb_id: uuid.UUID,
        status: str | None = None,
        admin_note: str | None = None,
    ) -> FeedbackSubmission | None:
        fb = await self.get_by_id(fb_id)
        if not fb:
            return None
        if status is not None:
            fb.status = status
        if admin_note is not None:
            fb.admin_note = admin_note
        await self.session.commit()
        await self.session.refresh(fb)
        return fb

    async def list_with_users(
        self,
        status: str | None = None,
        type: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[tuple[FeedbackSubmission, str, str]]:
        """List feedback with user email and display_name (for admin view)."""
        stmt = (
            select(FeedbackSubmission, User.email, User.display_name)
            .join(User, FeedbackSubmission.user_id == User.id)
        )
        if status:
            stmt = stmt.where(FeedbackSubmission.status == status)
        if type:
            stmt = stmt.where(FeedbackSubmission.type == type)
        stmt = stmt.order_by(FeedbackSubmission.created_at.desc())
        stmt = stmt.limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return result.all()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/repos/test_feedback_submission_repo.py -v`

Expected: All 9 tests PASS

- [ ] **Step 5: Register repo dependency in deps.py**

Add import at top of `backend/src/app/api/deps.py`:

```python
from app.repos.feedback_submission_repo import FeedbackSubmissionRepo
```

Add dependency function:

```python
async def get_feedback_submission_repo(db: AsyncSession = Depends(get_db)) -> FeedbackSubmissionRepo:
    return FeedbackSubmissionRepo(db)
```

- [ ] **Step 6: Commit**

```bash
git add backend/src/app/repos/feedback_submission_repo.py backend/tests/repos/test_feedback_submission_repo.py backend/src/app/api/deps.py
git commit -m "feat(feedback): add FeedbackSubmissionRepo with tests"
```

---

### Task 3: API Routes

**Files:**
- Create: `backend/src/app/api/v1/feedback_submission.py`
- Create: `backend/tests/api/test_feedback_submission.py`
- Modify: `backend/src/app/main.py`

- [ ] **Step 1: Write failing tests for the API**

Tests follow the `test_admin_invite_codes.py` pattern: local fixtures with `dependency_overrides` and `AsyncMock` repos. No shared `auth_client`/`admin_client` — each test file defines its own.

```python
# backend/tests/api/test_feedback_submission.py
"""Tests for feedback submission API."""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_user_id, get_current_admin_user
from app.api.deps import get_feedback_submission_repo

TEST_USER_ID = uuid.uuid4()


def _make_admin_user():
    user = MagicMock()
    user.id = uuid.uuid4()
    user.is_active = True
    user.is_admin = True
    return user


def _make_feedback(**overrides):
    fb = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "user_id": TEST_USER_ID,
        "type": "bug",
        "title": "Test Bug",
        "content": "Something broken",
        "status": "pending",
        "admin_note": None,
        "created_at": datetime(2026, 3, 13, 10, 0, 0, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 3, 13, 10, 0, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(fb, k, v)
    return fb


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def mock_repo():
    return AsyncMock()


@pytest.fixture
async def auth_client(mock_repo):
    """Authenticated user client."""
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_feedback_submission_repo] = lambda: mock_repo
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
async def admin_client(mock_repo):
    """Admin user client."""
    admin_user = _make_admin_user()
    app.dependency_overrides[get_current_admin_user] = lambda: admin_user
    app.dependency_overrides[get_feedback_submission_repo] = lambda: mock_repo
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac
    app.dependency_overrides.clear()


# ── POST /api/v1/feedback ──────────────────────────────────────


@pytest.mark.anyio
async def test_submit_feedback(auth_client, mock_repo):
    fb = _make_feedback()
    mock_repo.create.return_value = fb

    resp = await auth_client.post("/api/v1/feedback", json={
        "type": "bug",
        "title": "Login broken",
        "content": "Cannot log in on mobile",
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["type"] == "bug"
    assert "id" in data
    mock_repo.create.assert_called_once()


@pytest.mark.anyio
async def test_submit_feedback_invalid_type(auth_client, mock_repo):
    resp = await auth_client.post("/api/v1/feedback", json={
        "type": "invalid",
        "title": "Test",
        "content": "Test content",
    })
    assert resp.status_code == 422


@pytest.mark.anyio
async def test_submit_feedback_missing_title(auth_client, mock_repo):
    resp = await auth_client.post("/api/v1/feedback", json={
        "type": "bug",
        "content": "No title given",
    })
    assert resp.status_code == 422


@pytest.mark.anyio
async def test_submit_feedback_unauthenticated():
    """No auth override -> 401/403."""
    app.dependency_overrides.clear()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            resp = await ac.post("/api/v1/feedback", json={
                "type": "bug", "title": "Test", "content": "Test",
            })
        assert resp.status_code in (401, 403)
    finally:
        app.dependency_overrides.clear()


# ── GET /api/v1/admin/feedback ─────────────────────────────────


@pytest.mark.anyio
async def test_admin_list_feedback(admin_client, mock_repo):
    fb = _make_feedback()
    mock_repo.list_with_users.return_value = [
        (fb, "user@test.com", "Test User"),
    ]
    mock_repo.count.return_value = 1

    resp = await admin_client.get("/api/v1/admin/feedback")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["user_email"] == "user@test.com"
    assert data["items"][0]["user_display_name"] == "Test User"


@pytest.mark.anyio
async def test_admin_list_feedback_with_filters(admin_client, mock_repo):
    mock_repo.list_with_users.return_value = []
    mock_repo.count.return_value = 0

    resp = await admin_client.get("/api/v1/admin/feedback?type=bug&status=pending")
    assert resp.status_code == 200
    mock_repo.list_with_users.assert_called_once_with(
        status="pending", type="bug", limit=20, offset=0
    )


# ── PATCH /api/v1/admin/feedback/{id} ─────────────────────────


@pytest.mark.anyio
async def test_admin_update_feedback(admin_client, mock_repo):
    fb = _make_feedback(status="read", admin_note="Looking into it")
    mock_repo.update.return_value = fb

    resp = await admin_client.patch(
        f"/api/v1/admin/feedback/{fb.id}",
        json={"status": "read", "admin_note": "Looking into it"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "read"
    assert resp.json()["admin_note"] == "Looking into it"


@pytest.mark.anyio
async def test_admin_update_feedback_not_found(admin_client, mock_repo):
    mock_repo.update.return_value = None

    resp = await admin_client.patch(
        f"/api/v1/admin/feedback/{uuid.uuid4()}",
        json={"status": "read"},
    )
    assert resp.status_code == 404


# ── Non-admin access ───────────────────────────────────────────


@pytest.mark.anyio
async def test_non_admin_cannot_list_feedback(mock_repo):
    from fastapi import HTTPException

    def _deny():
        raise HTTPException(status_code=403, detail="Admin access required")

    app.dependency_overrides[get_current_admin_user] = _deny
    app.dependency_overrides[get_feedback_submission_repo] = lambda: mock_repo

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
            resp = await ac.get("/api/v1/admin/feedback")
        assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/api/test_feedback_submission.py -v`

Expected: FAIL — route not found (404) or import error

- [ ] **Step 3: Implement the API router**

Note: The limiter is instantiated per-router file following the pattern in `api/v1/auth.py` and `api/v1/xhs.py`. It connects to the app-level limiter via the `app.state.limiter` set in `main.py`.

```python
# backend/src/app/api/v1/feedback_submission.py
import uuid
from enum import Enum

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.auth import get_current_user_id, get_current_admin_user
from app.api.deps import get_feedback_submission_repo
from app.repos.feedback_submission_repo import FeedbackSubmissionRepo

router = APIRouter(tags=["feedback"])
limiter = Limiter(key_func=get_remote_address)


class FeedbackType(str, Enum):
    bug = "bug"
    suggestion = "suggestion"
    other = "other"


class FeedbackStatus(str, Enum):
    pending = "pending"
    read = "read"
    resolved = "resolved"
    dismissed = "dismissed"


class SubmitFeedbackRequest(BaseModel):
    type: FeedbackType
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=5000)


class UpdateFeedbackRequest(BaseModel):
    status: FeedbackStatus | None = None
    admin_note: str | None = None


# ── User endpoint ──────────────────────────────────────────────

@router.post("/feedback", status_code=201)
@limiter.limit("5/hour")
async def submit_feedback(
    request: Request,
    body: SubmitFeedbackRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: FeedbackSubmissionRepo = Depends(get_feedback_submission_repo),
):
    fb = await repo.create(
        user_id=user_id,
        type=body.type.value,
        title=body.title,
        content=body.content,
    )
    return {
        "id": str(fb.id),
        "type": fb.type,
        "title": fb.title,
        "created_at": fb.created_at.isoformat(),
    }


# ── Admin endpoints ────────────────────────────────────────────

@router.get("/admin/feedback")
async def list_feedback(
    status: str | None = None,
    type: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin_user=Depends(get_current_admin_user),
    repo: FeedbackSubmissionRepo = Depends(get_feedback_submission_repo),
):
    offset = (page - 1) * page_size
    items = await repo.list_with_users(
        status=status, type=type, limit=page_size, offset=offset
    )
    total = await repo.count(status=status, type=type)

    return {
        "items": [
            {
                "id": str(fb.id),
                "user_id": str(fb.user_id),
                "user_email": email,
                "user_display_name": display_name,
                "type": fb.type,
                "title": fb.title,
                "content": fb.content,
                "status": fb.status,
                "admin_note": fb.admin_note,
                "created_at": fb.created_at.isoformat(),
                "updated_at": fb.updated_at.isoformat(),
            }
            for fb, email, display_name in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.patch("/admin/feedback/{fb_id}")
async def update_feedback(
    fb_id: uuid.UUID,
    body: UpdateFeedbackRequest,
    admin_user=Depends(get_current_admin_user),
    repo: FeedbackSubmissionRepo = Depends(get_feedback_submission_repo),
):
    fb = await repo.update(
        fb_id,
        status=body.status.value if body.status else None,
        admin_note=body.admin_note,
    )
    if not fb:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return {
        "id": str(fb.id),
        "type": fb.type,
        "title": fb.title,
        "content": fb.content,
        "status": fb.status,
        "admin_note": fb.admin_note,
        "created_at": fb.created_at.isoformat(),
        "updated_at": fb.updated_at.isoformat(),
    }
```

- [ ] **Step 4: Register router in main.py**

In `backend/src/app/main.py`, add `feedback_submission` to the import block:

```python
from app.api.v1 import (
    ..., xhs, feedback_submission,
)
```

Add router registration after `xhs.router`:

```python
app.include_router(feedback_submission.router, prefix="/api/v1")
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/api/test_feedback_submission.py -v`

Expected: All 9 tests PASS

- [ ] **Step 6: Commit**

```bash
git add backend/src/app/api/v1/feedback_submission.py backend/tests/api/test_feedback_submission.py backend/src/app/main.py
git commit -m "feat(feedback): add submit and admin API endpoints with tests"
```

---

## Chunk 2: Frontend (Types + Dialog + Admin Page + i18n)

### Task 4: Frontend Types + API Layer

**Files:**
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/api/endpoints.ts`

- [ ] **Step 1: Add TypeScript types**

Add to `frontend/src/api/types.ts`:

```typescript
// Feedback Submissions
export interface FeedbackSubmissionRequest {
  type: "bug" | "suggestion" | "other"
  title: string
  content: string
}

export interface FeedbackSubmissionResponse {
  id: string
  type: string
  title: string
  created_at: string
}

export interface AdminFeedbackItem {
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

export interface AdminFeedbackListResponse {
  items: AdminFeedbackItem[]
  total: number
  page: number
  page_size: number
}

export interface UpdateFeedbackRequest {
  status?: "pending" | "read" | "resolved" | "dismissed"
  admin_note?: string
}
```

- [ ] **Step 2: Add feedbackApi to endpoints.ts**

Add to `frontend/src/api/endpoints.ts`:

```typescript
import type {
  FeedbackSubmissionRequest,
  FeedbackSubmissionResponse,
  AdminFeedbackListResponse,
  AdminFeedbackItem,
  UpdateFeedbackRequest,
} from "./types"

export const feedbackApi = {
  submit: (data: FeedbackSubmissionRequest) =>
    api.post<FeedbackSubmissionResponse>("/feedback", data),

  adminList: (params?: { status?: string; type?: string; page?: number; page_size?: number }) =>
    api.get<AdminFeedbackListResponse>("/admin/feedback", { params }),

  adminUpdate: (id: string, data: UpdateFeedbackRequest) =>
    api.patch<AdminFeedbackItem>(`/admin/feedback/${id}`, data),
}
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/api/types.ts frontend/src/api/endpoints.ts
git commit -m "feat(feedback): add frontend types and API layer"
```

---

### Task 5: Scaffold Toast Component + i18n

**Files:**
- Create: `frontend/src/components/ui/toast.tsx` (via shadcn CLI)
- Create: `frontend/src/components/ui/toaster.tsx` (via shadcn CLI)
- Create: `frontend/src/hooks/use-toast.ts` (via shadcn CLI)
- Modify: `frontend/src/App.tsx` (add `<Toaster />`)
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

Note: `@radix-ui/react-toast` is already installed. We just need to scaffold the shadcn/ui wrapper components.

- [ ] **Step 1: Add shadcn toast component**

Run: `cd frontend && npx shadcn@latest add toast`

Expected: Creates `components/ui/toast.tsx`, `components/ui/toaster.tsx`, and `hooks/use-toast.ts`

- [ ] **Step 2: Add `<Toaster />` to App.tsx**

In `frontend/src/App.tsx`, import and add the Toaster component inside the providers:

```typescript
import { Toaster } from "@/components/ui/toaster"
```

Add `<Toaster />` right before the closing `</TooltipProvider>`:

```tsx
<TooltipProvider>
  <AuthProvider>
    <AppRoutes />
  </AuthProvider>
  <Toaster />
</TooltipProvider>
```

- [ ] **Step 3: Add English translations**

Add `feedback` key to the translation object in `frontend/src/i18n/en.ts`:

```typescript
feedback: {
  title: "Feedback",
  submit: "Send Feedback",
  subtitle: "Tell us what you think",
  typeBug: "Bug Report",
  typeSuggestion: "Suggestion",
  typeOther: "Other",
  titleLabel: "Title",
  titlePlaceholder: "Brief summary",
  contentLabel: "Description",
  contentPlaceholder: "Describe in detail...",
  cancel: "Cancel",
  send: "Submit",
  success: "Thanks for your feedback!",
  statusPending: "Pending",
  statusRead: "Read",
  statusResolved: "Resolved",
  statusDismissed: "Dismissed",
  adminNote: "Admin Note",
  adminNotePlaceholder: "Internal note...",
  noFeedback: "No feedback yet",
  updateStatus: "Update Status",
  save: "Save",
  allTypes: "All Types",
  allStatuses: "All Status",
},
```

Also add to the `nav` section:

```typescript
feedback: "Feedback",
adminFeedback: "Feedback",
```

- [ ] **Step 4: Add Chinese translations**

Add `feedback` key to the translation object in `frontend/src/i18n/zh.ts`:

```typescript
feedback: {
  title: "反馈",
  submit: "发送反馈",
  subtitle: "告诉我们你的想法",
  typeBug: "Bug 报告",
  typeSuggestion: "功能建议",
  typeOther: "其他",
  titleLabel: "标题",
  titlePlaceholder: "简要描述",
  contentLabel: "详细描述",
  contentPlaceholder: "详细说明...",
  cancel: "取消",
  send: "提交",
  success: "感谢你的反馈！",
  statusPending: "待处理",
  statusRead: "已读",
  statusResolved: "已解决",
  statusDismissed: "已忽略",
  adminNote: "管理员备注",
  adminNotePlaceholder: "内部备注...",
  noFeedback: "暂无反馈",
  updateStatus: "更新状态",
  save: "保存",
  allTypes: "所有类型",
  allStatuses: "所有状态",
},
```

Also add to the `nav` section:

```typescript
feedback: "反馈",
adminFeedback: "用户反馈",
```

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/ui/toast.tsx frontend/src/components/ui/toaster.tsx frontend/src/hooks/use-toast.ts frontend/src/App.tsx frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat(feedback): add toast component and i18n translations"
```

---

### Task 6: Feedback Dialog Component + Sidebar Entry

**Files:**
- Create: `frontend/src/components/feedback-dialog.tsx`
- Modify: `frontend/src/components/app-sidebar.tsx`

- [ ] **Step 1: Create FeedbackDialog component**

```tsx
// frontend/src/components/feedback-dialog.tsx
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { MessageSquarePlus, Bug, Lightbulb, MessageCircle } from "lucide-react"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import { useToast } from "@/hooks/use-toast"
import { feedbackApi } from "@/api/endpoints"
import { SidebarMenuButton } from "@/components/ui/sidebar"

const feedbackTypes = [
  { value: "bug" as const, icon: Bug, labelKey: "feedback.typeBug" },
  { value: "suggestion" as const, icon: Lightbulb, labelKey: "feedback.typeSuggestion" },
  { value: "other" as const, icon: MessageCircle, labelKey: "feedback.typeOther" },
]

export function FeedbackDialog() {
  const { t } = useTranslation()
  const { toast } = useToast()
  const [open, setOpen] = useState(false)
  const [type, setType] = useState<"bug" | "suggestion" | "other" | null>(null)
  const [title, setTitle] = useState("")
  const [content, setContent] = useState("")
  const [submitting, setSubmitting] = useState(false)

  const isValid = type !== null && title.trim().length > 0 && content.trim().length > 0

  const resetForm = () => {
    setType(null)
    setTitle("")
    setContent("")
  }

  const handleSubmit = async () => {
    if (!isValid || !type) return
    setSubmitting(true)
    try {
      await feedbackApi.submit({ type, title: title.trim(), content: content.trim() })
      toast({ description: t("feedback.success") })
      resetForm()
      setOpen(false)
    } catch {
      toast({ description: "Failed to submit feedback", variant: "destructive" })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (!v) resetForm() }}>
      <DialogTrigger asChild>
        <SidebarMenuButton tooltip={t("nav.feedback")}>
          <MessageSquarePlus />
          <span>{t("nav.feedback")}</span>
        </SidebarMenuButton>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t("feedback.submit")}</DialogTitle>
          <DialogDescription>{t("feedback.subtitle")}</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          {/* Type selector */}
          <div className="flex gap-2">
            {feedbackTypes.map((ft) => (
              <Button
                key={ft.value}
                variant={type === ft.value ? "default" : "outline"}
                size="sm"
                className="flex-1"
                onClick={() => setType(ft.value)}
              >
                <ft.icon className="mr-1 h-4 w-4" />
                {t(ft.labelKey)}
              </Button>
            ))}
          </div>
          {/* Title */}
          <div className="space-y-2">
            <Label>{t("feedback.titleLabel")}</Label>
            <Input
              placeholder={t("feedback.titlePlaceholder")}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={200}
            />
          </div>
          {/* Content */}
          <div className="space-y-2">
            <Label>{t("feedback.contentLabel")}</Label>
            <Textarea
              placeholder={t("feedback.contentPlaceholder")}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              rows={4}
              maxLength={5000}
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>
            {t("feedback.cancel")}
          </Button>
          <Button onClick={handleSubmit} disabled={!isValid || submitting}>
            {t("feedback.send")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
```

- [ ] **Step 2: Add FeedbackDialog to sidebar**

In `frontend/src/components/app-sidebar.tsx`:

Add import:
```typescript
import { FeedbackDialog } from "@/components/feedback-dialog"
```

Add a new `SidebarMenuItem` in the `SidebarFooter`, between `NotificationBell` and the Settings button:

```tsx
<SidebarMenuItem>
  <FeedbackDialog />
</SidebarMenuItem>
```

- [ ] **Step 3: Verify build compiles**

Run: `cd frontend && npm run build`

Expected: Build succeeds with no TypeScript errors

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/feedback-dialog.tsx frontend/src/components/app-sidebar.tsx
git commit -m "feat(feedback): add feedback dialog and sidebar entry point"
```

---

### Task 7: Admin Feedback Page

**Files:**
- Create: `frontend/src/pages/AdminFeedback.tsx`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/components/app-sidebar.tsx`

- [ ] **Step 1: Create AdminFeedback page**

```tsx
// frontend/src/pages/AdminFeedback.tsx
import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { feedbackApi } from "@/api/endpoints"
import type { AdminFeedbackItem } from "@/api/types"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Textarea } from "@/components/ui/textarea"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { useToast } from "@/hooks/use-toast"

const TYPE_COLORS: Record<string, string> = {
  bug: "bg-red-500/10 text-red-500",
  suggestion: "bg-blue-500/10 text-blue-500",
  other: "bg-gray-500/10 text-gray-400",
}

const STATUS_COLORS: Record<string, string> = {
  pending: "bg-yellow-500/10 text-yellow-500",
  read: "bg-blue-500/10 text-blue-500",
  resolved: "bg-green-500/10 text-green-500",
  dismissed: "bg-gray-500/10 text-gray-400",
}

export default function AdminFeedback() {
  const { t } = useTranslation()
  const { toast } = useToast()
  const [items, setItems] = useState<AdminFeedbackItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [filterType, setFilterType] = useState<string>("all")
  const [filterStatus, setFilterStatus] = useState<string>("all")
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [editNote, setEditNote] = useState("")
  const [editStatus, setEditStatus] = useState("")
  const [saving, setSaving] = useState(false)
  const pageSize = 20

  const fetchData = async () => {
    const params: Record<string, string | number> = { page, page_size: pageSize }
    if (filterType !== "all") params.type = filterType
    if (filterStatus !== "all") params.status = filterStatus
    const resp = await feedbackApi.adminList(params)
    setItems(resp.data.items)
    setTotal(resp.data.total)
  }

  useEffect(() => { fetchData() }, [page, filterType, filterStatus])

  const handleExpand = (item: AdminFeedbackItem) => {
    if (expandedId === item.id) {
      setExpandedId(null)
    } else {
      setExpandedId(item.id)
      setEditNote(item.admin_note || "")
      setEditStatus(item.status)
    }
  }

  const handleSave = async (id: string) => {
    setSaving(true)
    try {
      const data: Record<string, string> = {}
      const current = items.find((i) => i.id === id)
      if (editStatus && editStatus !== current?.status) data.status = editStatus
      if (editNote !== (current?.admin_note || "")) data.admin_note = editNote
      if (Object.keys(data).length === 0) return

      await feedbackApi.adminUpdate(id, data)
      toast({ description: "Updated" })
      fetchData()
    } catch {
      toast({ description: "Failed to update", variant: "destructive" })
    } finally {
      setSaving(false)
    }
  }

  const totalPages = Math.ceil(total / pageSize)

  const formatTime = (iso: string) => {
    const d = new Date(iso)
    return d.toLocaleDateString() + " " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
  }

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">{t("nav.adminFeedback")}</h1>
        <Badge variant="secondary">{total}</Badge>
      </div>

      {/* Filters */}
      <div className="flex gap-3">
        <Select value={filterType} onValueChange={(v) => { setFilterType(v); setPage(1) }}>
          <SelectTrigger className="w-36">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{t("feedback.allTypes")}</SelectItem>
            <SelectItem value="bug">{t("feedback.typeBug")}</SelectItem>
            <SelectItem value="suggestion">{t("feedback.typeSuggestion")}</SelectItem>
            <SelectItem value="other">{t("feedback.typeOther")}</SelectItem>
          </SelectContent>
        </Select>
        <Select value={filterStatus} onValueChange={(v) => { setFilterStatus(v); setPage(1) }}>
          <SelectTrigger className="w-36">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{t("feedback.allStatuses")}</SelectItem>
            <SelectItem value="pending">{t("feedback.statusPending")}</SelectItem>
            <SelectItem value="read">{t("feedback.statusRead")}</SelectItem>
            <SelectItem value="resolved">{t("feedback.statusResolved")}</SelectItem>
            <SelectItem value="dismissed">{t("feedback.statusDismissed")}</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* List */}
      <div className="space-y-2">
        {items.length === 0 && (
          <p className="text-muted-foreground text-center py-12">{t("feedback.noFeedback")}</p>
        )}
        {items.map((item) => (
          <div key={item.id} className="border rounded-lg">
            <button
              className="w-full text-left p-4 flex items-center gap-3 hover:bg-muted/50 transition-colors"
              onClick={() => handleExpand(item)}
            >
              <Badge className={TYPE_COLORS[item.type] || ""} variant="secondary">
                {t(`feedback.type${item.type.charAt(0).toUpperCase() + item.type.slice(1)}`)}
              </Badge>
              <span className="flex-1 font-medium truncate">{item.title}</span>
              <span className="text-sm text-muted-foreground">{item.user_display_name}</span>
              <span className="text-xs text-muted-foreground">{formatTime(item.created_at)}</span>
              <Badge className={STATUS_COLORS[item.status] || ""} variant="secondary">
                {t(`feedback.status${item.status.charAt(0).toUpperCase() + item.status.slice(1)}`)}
              </Badge>
            </button>
            {expandedId === item.id && (
              <div className="border-t p-4 space-y-4 bg-muted/30">
                <div>
                  <p className="text-sm text-muted-foreground mb-1">{item.user_email}</p>
                  <p className="whitespace-pre-wrap">{item.content}</p>
                </div>
                <div className="flex gap-3 items-end">
                  <div className="flex-1 space-y-1">
                    <label className="text-sm font-medium">{t("feedback.adminNote")}</label>
                    <Textarea
                      value={editNote}
                      onChange={(e) => setEditNote(e.target.value)}
                      placeholder={t("feedback.adminNotePlaceholder")}
                      rows={2}
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-sm font-medium">{t("feedback.updateStatus")}</label>
                    <Select value={editStatus} onValueChange={setEditStatus}>
                      <SelectTrigger className="w-32">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="pending">{t("feedback.statusPending")}</SelectItem>
                        <SelectItem value="read">{t("feedback.statusRead")}</SelectItem>
                        <SelectItem value="resolved">{t("feedback.statusResolved")}</SelectItem>
                        <SelectItem value="dismissed">{t("feedback.statusDismissed")}</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <Button onClick={() => handleSave(item.id)} disabled={saving} size="sm">
                    {t("feedback.save")}
                  </Button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex justify-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => setPage(page - 1)}
          >
            &larr;
          </Button>
          <span className="text-sm text-muted-foreground self-center">
            {page} / {totalPages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= totalPages}
            onClick={() => setPage(page + 1)}
          >
            &rarr;
          </Button>
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 2: Add admin sidebar nav item**

In `frontend/src/components/app-sidebar.tsx`:

Add import:
```typescript
import { Inbox } from "lucide-react"
```

Add to `adminNavItems` array:
```typescript
{ path: "/admin/feedback", labelKey: "nav.adminFeedback", icon: Inbox },
```

- [ ] **Step 3: Add route in App.tsx**

Add lazy import:
```typescript
const AdminFeedback = lazy(() => import("./pages/AdminFeedback"))
```

Add route (after other admin routes):
```tsx
<Route
  path="/admin/feedback"
  element={
    <RequireAuth>
      <RequireAdmin>
        <AppLayout>
          <AdminFeedback />
        </AppLayout>
      </RequireAdmin>
    </RequireAuth>
  }
/>
```

- [ ] **Step 4: Verify build compiles**

Run: `cd frontend && npm run build`

Expected: Build succeeds

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/AdminFeedback.tsx frontend/src/components/app-sidebar.tsx frontend/src/App.tsx
git commit -m "feat(feedback): add admin feedback management page"
```

---

## Chunk 3: Verification

### Task 8: End-to-End Verification

- [ ] **Step 1: Run all backend tests**

Run: `cd backend && python -m pytest tests/ -v --tb=short`

Expected: All tests pass, including new feedback tests

- [ ] **Step 2: Run frontend build**

Run: `cd frontend && npm run build`

Expected: Build succeeds with no errors

- [ ] **Step 3: Run frontend lint**

Run: `cd frontend && npm run lint`

Expected: No lint errors in new files

- [ ] **Step 4: Manual smoke test (if dev server running)**

1. Log in as regular user — sidebar shows feedback icon between notifications and settings
2. Click feedback icon — dialog opens with type selector, title, description
3. Select "Bug", fill title and description, submit — toast "Thanks for your feedback!"
4. Log in as admin — sidebar shows "Feedback" in admin section
5. Navigate to `/admin/feedback` — see the submitted feedback
6. Click to expand — see content, update status to "read", add admin note, save
