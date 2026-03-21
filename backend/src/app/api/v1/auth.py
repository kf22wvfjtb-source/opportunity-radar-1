import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.database import get_db
from app.models.user import User
from app.repos.user_repo import UserRepo
from app.repos.invite_code_repo import InviteCodeRepo
from app.auth import (
    security,
    hash_password,
    verify_password,
    validate_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user_id,
)
from app.redis import get_redis
from app.rate_limit import check_rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])
limiter = Limiter(key_func=get_remote_address)


def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api/v1/auth",
        max_age=settings.jwt_refresh_token_expire_days * 86400,
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key="refresh_token", path="/api/v1/auth")


def _check_password_policy(password: str) -> None:
    """Enforce password policy. Raises 422 if the password is too weak."""
    error = validate_password(password)
    if error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=error,
        )


# --- Request / Response schemas ---

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    display_name: str
    language: str = "zh"
    invite_code: str = ""


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class DeleteAccountRequest(BaseModel):
    password: str


class UpdateProfileRequest(BaseModel):
    display_name: str | None = None
    language: str | None = None
    avatar_url: str | None = None
    notification_preferences: dict | None = None


def _user_response(user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "display_name": user.display_name,
        "language": user.language,
        "avatar_url": user.avatar_url,
        "is_active": user.is_active,
        "is_admin": user.is_admin,
        "is_email_verified": user.is_email_verified,
        "notification_preferences": user.notification_preferences,
        "tos_accepted_at": user.tos_accepted_at.isoformat() if user.tos_accepted_at else None,
        "tos_version": user.tos_version,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "last_pipeline_at": user.last_pipeline_at.isoformat() if user.last_pipeline_at else None,
    }


# --- Endpoints ---

@router.get("/register-config")
async def register_config():
    """Public endpoint: tells the frontend whether invite code is required."""
    return {"require_invite_code": settings.require_invite_code}


@router.post("/register", status_code=201)
@limiter.limit("5/minute")
async def register(request: Request, response: Response, body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    # Redis-backed rate limiting by IP
    r = await get_redis()
    client_ip = request.client.host if request.client else "unknown"
    await check_rate_limit(r, f"rate:register:ip:{client_ip}", 5, 300)

    # --- Invite code validation ---
    invite_code_obj = None

    if settings.invite_code:
        # Backward compatibility: env var takes priority
        if body.invite_code != settings.invite_code:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid invite code")
    else:
        # New multi-code system
        ic_repo = InviteCodeRepo(db)
        submitted_code = body.invite_code.strip().upper()

        if submitted_code:
            invite_code_obj = await ic_repo.get_by_code(submitted_code)
            if not invite_code_obj or not invite_code_obj.is_active:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid invite code")
            if invite_code_obj.expires_at and invite_code_obj.expires_at < datetime.now(timezone.utc):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invite code has expired")
            if invite_code_obj.max_uses is not None and invite_code_obj.used_count >= invite_code_obj.max_uses:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invite code capacity reached")
        else:
            # Empty code: only reject if invite codes are required
            if settings.require_invite_code and await ic_repo.has_any_codes():
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invite code is required")

    # Atomically consume invite code BEFORE creating user (prevents orphan users on race)
    if invite_code_obj:
        if not await ic_repo.try_use(invite_code_obj.id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invite code capacity reached")

    repo = UserRepo(db)

    existing = await repo.get_by_email(body.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Registration failed. Please try a different email or sign in.",
        )

    _check_password_policy(body.password)

    user = await repo.create(
        email=body.email,
        password_hash=hash_password(body.password),
        display_name=body.display_name,
        language=body.language,
        is_email_verified=True,
        invite_code_id=invite_code_obj.id if invite_code_obj else None,
    )

    set_refresh_cookie(response, create_refresh_token(user.id))

    return {
        "user": _user_response(user),
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
    }


@router.post("/login")
@limiter.limit("10/minute")
async def login(request: Request, response: Response, body: LoginRequest, db: AsyncSession = Depends(get_db)):
    # Redis-backed rate limiting by IP and email
    r = await get_redis()
    client_ip = request.client.host if request.client else "unknown"
    await check_rate_limit(r, f"rate:login:ip:{client_ip}", 30, 300)
    await check_rate_limit(r, f"rate:login:email:{body.email}", 15, 300)

    repo = UserRepo(db)
    user = await repo.get_by_email(body.email)

    if not user:
        # Constant-time: run dummy bcrypt to prevent timing-based user enumeration
        verify_password(body.password, "$2b$12$000000000000000000000uGEAvUJGN3kJIwNrGaOx8RVP/p0NdC")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account uses social login. Please sign in with Google or GitHub.",
        )

    # Check account lockout
    if user.locked_until and user.locked_until > datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Account is temporarily locked due to too many failed attempts",
        )

    if not verify_password(body.password, user.password_hash):
        failed_count = (user.failed_login_count or 0) + 1
        updates: dict = {"failed_login_count": failed_count}
        if failed_count >= 10:
            from datetime import timedelta
            updates["locked_until"] = datetime.now(timezone.utc) + timedelta(minutes=15)
        await repo.update(user.id, **updates)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    # Login success: reset failed count, record timestamp
    await repo.update(
        user.id,
        failed_login_count=0,
        locked_until=None,
        last_login_at=datetime.now(timezone.utc),
    )

    set_refresh_cookie(response, create_refresh_token(user.id))

    return {
        "user": _user_response(user),
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
    }


@router.post("/refresh")
@limiter.limit("20/minute")
async def refresh(
    request: Request,
    response: Response,
    refresh_token: str | None = Cookie(None),
    db: AsyncSession = Depends(get_db),
):
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No refresh token",
        )

    payload = decode_token(refresh_token)

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type, expected refresh token",
        )

    user_id = uuid.UUID(payload["sub"])

    # Check Redis blacklist for revoked refresh tokens
    from app.services.token_service import is_token_blacklisted

    iat = payload.get("iat", 0)
    if isinstance(iat, datetime):
        iat = iat.timestamp()
    r = await get_redis()
    if await is_token_blacklisted(r, user_id, float(iat)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
        )

    repo = UserRepo(db)
    user = await repo.get_by_id(user_id)

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    set_refresh_cookie(response, create_refresh_token(user.id))

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
    }


@router.get("/me")
async def get_me(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepo(db)
    user = await repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return _user_response(user)


@router.patch("/me")
async def update_me(
    body: UpdateProfileRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepo(db)
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    user = await repo.update(user_id, **updates)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return _user_response(user)


@router.put("/change-password")
@limiter.limit("5/minute")
async def change_password(
    request: Request,
    body: ChangePasswordRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    r = await get_redis()
    await check_rate_limit(r, f"rate:change_password:user:{user_id}", 5, 300)

    _check_password_policy(body.new_password)

    repo = UserRepo(db)
    user = await repo.get_by_id(user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="User not found")

    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account uses social login. Please sign in with Google or GitHub.",
        )

    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect",
        )

    await repo.update(user_id, password_hash=hash_password(body.new_password))

    # Blacklist all tokens issued before now so old sessions are invalidated
    from app.services.token_service import blacklist_user_tokens

    r = await get_redis()
    await blacklist_user_tokens(r, user_id)

    return {"status": "password_changed"}


@router.delete("/me")
@limiter.limit("5/minute")
async def delete_account(
    request: Request,
    body: DeleteAccountRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    r = await get_redis()
    await check_rate_limit(r, f"rate:delete_account:user:{user_id}", 5, 300)

    repo = UserRepo(db)
    user = await repo.get_by_id(user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="User not found")

    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account uses social login. Please delete your account from the OAuth provider.",
        )

    if not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Password is incorrect",
        )

    await repo.delete_with_data(user_id)
    return {"status": "account_deleted"}


@router.post("/sse-ticket")
async def get_sse_ticket(user_id: uuid.UUID = Depends(get_current_user_id)):
    """Issue a one-time ticket for SSE auth (30s TTL, single use)."""
    from app.auth import create_sse_ticket
    ticket = await create_sse_ticket(user_id)
    return {"ticket": ticket}


@router.post("/logout")
async def logout(
    response: Response,
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    payload = decode_token(credentials.credentials)
    if payload.get("type") == "access":
        exp = payload.get("exp", 0)
        if isinstance(exp, datetime):
            exp = exp.timestamp()
        remaining = max(int(exp - datetime.now(timezone.utc).timestamp()), 0)
        if remaining > 0:
            r = await get_redis()
            await r.set(f"blacklist:token:{credentials.credentials[:32]}", "1", ex=remaining)
    clear_refresh_cookie(response)
    return {"status": "logged_out"}


