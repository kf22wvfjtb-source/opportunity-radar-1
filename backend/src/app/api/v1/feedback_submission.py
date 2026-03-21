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


MAX_SCREENSHOTS = 3
MAX_SCREENSHOT_BYTES = 2 * 1024 * 1024  # 2MB per image


class SubmitFeedbackRequest(BaseModel):
    type: FeedbackType
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=5000)
    screenshots: list[str] | None = Field(None, max_length=MAX_SCREENSHOTS)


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
    # Validate screenshot sizes
    screenshots = None
    if body.screenshots:
        for i, s in enumerate(body.screenshots):
            if not s.startswith("data:image/"):
                raise HTTPException(
                    status_code=422, detail=f"Screenshot {i+1}: must be a data URL"
                )
            if len(s) > MAX_SCREENSHOT_BYTES * 4 // 3 + 100:  # base64 overhead
                raise HTTPException(
                    status_code=422, detail=f"Screenshot {i+1}: exceeds 2MB limit"
                )
        screenshots = body.screenshots

    fb = await repo.create(
        user_id=user_id,
        type=body.type.value,
        title=body.title,
        content=body.content,
        screenshots=screenshots,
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
                "screenshots": fb.screenshots,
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
