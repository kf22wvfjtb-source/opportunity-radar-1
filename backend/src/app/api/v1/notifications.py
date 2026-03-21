import uuid

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_notification_repo
from app.auth import get_current_user_id
from app.repos.notification_repo import NotificationRepo

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("/unread-count")
async def get_unread_count(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: NotificationRepo = Depends(get_notification_repo),
):
    count = await repo.get_unread_count(user_id)
    return {"count": count}


@router.get("")
async def list_notifications(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: NotificationRepo = Depends(get_notification_repo),
):
    items = await repo.list_for_user(user_id, limit=limit, offset=offset)
    return {
        "items": [
            {
                "id": str(n.id),
                "type": n.type,
                "title": n.title,
                "message": n.message,
                "data": n.data,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in items
        ]
    }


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


@router.post("/{notification_id}/read")
async def mark_read(
    notification_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: NotificationRepo = Depends(get_notification_repo),
):
    success = await repo.mark_read(notification_id, user_id)
    if not success:
        raise HTTPException(404, "Notification not found")
    return {"status": "ok"}


@router.post("/read-all")
async def mark_all_read(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: NotificationRepo = Depends(get_notification_repo),
):
    count = await repo.mark_all_read(user_id)
    return {"marked": count}
