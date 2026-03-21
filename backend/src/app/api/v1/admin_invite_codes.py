import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_admin_user
from app.models.database import get_db
from app.models.user import User
from app.repos.invite_code_repo import InviteCodeRepo
from app.repos.user_repo import UserRepo

router = APIRouter(prefix="/admin/invite-codes", tags=["admin"])

CODE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,64}$")


class CreateInviteCodeRequest(BaseModel):
    code: str | None = None
    channel: str
    max_uses: int | None = None
    expires_at: datetime | None = None

    @field_validator("code")
    @classmethod
    def validate_code(cls, v):
        if v is not None and not CODE_PATTERN.match(v):
            raise ValueError("Code must be 2-64 chars, alphanumeric/underscore/hyphen only")
        return v

    @field_validator("max_uses")
    @classmethod
    def validate_max_uses(cls, v):
        if v is not None and v <= 0:
            raise ValueError("max_uses must be positive")
        return v

    @field_validator("expires_at")
    @classmethod
    def validate_expires_at(cls, v):
        if v is not None and v < datetime.now(timezone.utc):
            raise ValueError("expires_at must be in the future")
        return v


class UpdateInviteCodeRequest(BaseModel):
    channel: str | None = None
    max_uses: int | None = None
    expires_at: datetime | None = None
    is_active: bool | None = None


def _serialize_invite_code(ic) -> dict:
    now = datetime.now(timezone.utc)
    is_expired = ic.expires_at is not None and ic.expires_at < now
    is_full = ic.max_uses is not None and ic.used_count >= ic.max_uses
    return {
        "id": str(ic.id),
        "code": ic.code,
        "channel": ic.channel,
        "max_uses": ic.max_uses,
        "used_count": ic.used_count,
        "is_active": ic.is_active,
        "expires_at": ic.expires_at.isoformat() if ic.expires_at else None,
        "created_by": str(ic.created_by),
        "created_at": ic.created_at.isoformat() if ic.created_at else None,
        "updated_at": ic.updated_at.isoformat() if ic.updated_at else None,
        "is_expired": is_expired,
        "is_full": is_full,
    }


@router.post("", status_code=201)
async def create_invite_code(
    body: CreateInviteCodeRequest,
    admin_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new invite code. If code is not provided, generate a random one."""
    repo = InviteCodeRepo(db)

    if body.code is not None:
        code = body.code.upper()
        existing = await repo.get_by_code(code)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invite code '{code}' already exists",
            )
    else:
        # Generate random code with retry on collision
        code = None
        for _ in range(3):
            candidate = InviteCodeRepo.generate_random_code()
            existing = await repo.get_by_code(candidate)
            if not existing:
                code = candidate
                break
        if code is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to generate unique code after retries",
            )

    ic = await repo.create(
        code=code,
        channel=body.channel,
        max_uses=body.max_uses,
        expires_at=body.expires_at,
        created_by=admin_user.id,
    )
    return _serialize_invite_code(ic)


@router.get("")
async def list_invite_codes(
    is_active: bool | None = None,
    admin_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """List all invite codes with optional active filter."""
    repo = InviteCodeRepo(db)
    codes = await repo.list_all(is_active=is_active)
    return {
        "invite_codes": [_serialize_invite_code(ic) for ic in codes],
        "total": len(codes),
    }


@router.get("/{code_id}")
async def get_invite_code_detail(
    code_id: uuid.UUID,
    admin_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Get invite code detail with list of users who used it."""
    ic_repo = InviteCodeRepo(db)
    ic = await ic_repo.get_by_id(code_id)
    if not ic:
        raise HTTPException(status_code=404, detail="Invite code not found")

    user_repo = UserRepo(db)
    users = await user_repo.list_by_invite_code(code_id)

    return {
        "invite_code": _serialize_invite_code(ic),
        "users": [
            {
                "id": str(u.id),
                "email": u.email,
                "display_name": u.display_name,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in users
        ],
    }


@router.patch("/{code_id}")
async def update_invite_code(
    code_id: uuid.UUID,
    body: UpdateInviteCodeRequest,
    admin_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Update an invite code (channel, max_uses, expires_at, is_active)."""
    repo = InviteCodeRepo(db)
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    ic = await repo.update(code_id, **updates)
    if not ic:
        raise HTTPException(status_code=404, detail="Invite code not found")

    return _serialize_invite_code(ic)
