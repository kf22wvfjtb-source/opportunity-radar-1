import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_admin_user
from app.models.database import get_db
from app.models.user import User

router = APIRouter(prefix="/admin/users", tags=["admin"])


@router.get("")
async def list_users(
    admin_user: User = Depends(get_current_admin_user),
    session: AsyncSession = Depends(get_db),
):
    """List all users with stats."""
    result = await session.execute(
        select(User).order_by(User.created_at.desc())
    )
    users = result.scalars().all()

    return {
        "users": [
            {
                "id": str(u.id),
                "email": u.email,
                "display_name": u.display_name,
                "is_active": u.is_active,
                "is_admin": u.is_admin,
                "is_email_verified": u.is_email_verified,
                "oauth_provider": u.oauth_provider,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                "last_pipeline_at": u.last_pipeline_at.isoformat() if u.last_pipeline_at else None,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in users
        ],
        "total": len(users),
    }


class UpdateStatusRequest(BaseModel):
    is_active: bool


@router.patch("/{user_id}/status")
async def update_user_status(
    user_id: uuid.UUID,
    body: UpdateStatusRequest,
    admin_user: User = Depends(get_current_admin_user),
    session: AsyncSession = Depends(get_db),
):
    """Enable or disable a user."""
    if user_id == admin_user.id:
        raise HTTPException(status_code=400, detail="Cannot change your own status")

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_active = body.is_active
    await session.commit()

    return {"id": str(user.id), "is_active": user.is_active}


class UpdateRoleRequest(BaseModel):
    is_admin: bool


@router.patch("/{user_id}/role")
async def update_user_role(
    user_id: uuid.UUID,
    body: UpdateRoleRequest,
    admin_user: User = Depends(get_current_admin_user),
    session: AsyncSession = Depends(get_db),
):
    """Set or revoke admin role."""
    if user_id == admin_user.id:
        raise HTTPException(status_code=400, detail="Cannot change your own role")

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_admin = body.is_admin
    await session.commit()

    return {"id": str(user.id), "is_admin": user.is_admin}
