import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth import get_current_user_id
from app.models.database import get_db
from app.repos.user_repo import UserRepo

router = APIRouter(prefix="/schedule", tags=["schedule"])

DEFAULT_SCHEDULE_CONFIG = {
    "schedule": {
        "enabled": False,
        "hour": 8,
        "minute": 0,
        "timezone": "Asia/Shanghai",
    },
    "notify": {
        "in_app": True,
        "email": False,
    },
}


class ScheduleConfig(BaseModel):
    enabled: bool = False
    hour: int = Field(default=8, ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    timezone: str = "Asia/Shanghai"


class NotifyConfig(BaseModel):
    in_app: bool = True
    email: bool = False


class SchedulePreferences(BaseModel):
    schedule: ScheduleConfig
    notify: NotifyConfig


@router.get("")
async def get_schedule(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepo(db)
    user = await repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    prefs = user.notification_preferences or {}
    return {
        "schedule": prefs.get("schedule", DEFAULT_SCHEDULE_CONFIG["schedule"]),
        "notify": prefs.get("notify", DEFAULT_SCHEDULE_CONFIG["notify"]),
    }


@router.put("")
async def update_schedule(
    body: SchedulePreferences,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepo(db)
    user = await repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    prefs = user.notification_preferences or {}
    prefs["schedule"] = body.schedule.model_dump()
    prefs["notify"] = body.notify.model_dump()
    user.notification_preferences = prefs
    await db.commit()

    return {
        "schedule": prefs["schedule"],
        "notify": prefs["notify"],
    }
