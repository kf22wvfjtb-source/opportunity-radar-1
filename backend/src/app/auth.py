import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import bcrypt
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.database import get_db
from app.redis import get_redis
from app.repos.user_repo import UserRepo
from app.services.token_service import is_token_blacklisted

security = HTTPBearer()


def validate_password(password: str) -> str | None:
    """Validate password strength.

    Returns an error message string if invalid, or None if the password is acceptable.

    Rules:
    - Minimum 8 characters
    - Must contain at least 2 of: uppercase, lowercase, digit, special character
    """
    if len(password) < 8:
        return "Password must be at least 8 characters"

    categories = 0
    if re.search(r"[A-Z]", password):
        categories += 1
    if re.search(r"[a-z]", password):
        categories += 1
    if re.search(r"[0-9]", password):
        categories += 1
    if re.search(r"[^A-Za-z0-9]", password):
        categories += 1

    if categories < 2:
        return "Password must contain at least 2 of: uppercase, lowercase, digit, special character"

    return None


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(
        plain_password.encode("utf-8"), hashed_password.encode("utf-8")
    )


def create_access_token(user_id: uuid.UUID) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(
        minutes=settings.jwt_access_token_expire_minutes
    )
    payload = {
        "sub": str(user_id),
        "exp": expire,
        "iat": now,
        "type": "access",
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(user_id: uuid.UUID) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(
        days=settings.jwt_refresh_token_expire_days
    )
    payload = {
        "sub": str(user_id),
        "exp": expire,
        "iat": now,
        "type": "refresh",
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(
            token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
        )
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> uuid.UUID:
    """FastAPI dependency: extract user_id from JWT access token."""
    payload = decode_token(credentials.credentials)
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )

    # Check Redis blacklist for revoked tokens
    iat = payload.get("iat", 0)
    if isinstance(iat, datetime):
        iat = iat.timestamp()
    r = await get_redis()
    if await is_token_blacklisted(r, user_id, float(iat)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
        )

    return user_id


async def create_sse_ticket(user_id: uuid.UUID) -> str:
    """Create a one-time SSE ticket stored in Redis (30s TTL)."""
    ticket = str(uuid.uuid4())
    r = await get_redis()
    await r.set(f"sse_ticket:{ticket}", str(user_id), ex=30)
    return ticket


async def validate_sse_ticket(ticket: str) -> uuid.UUID:
    """Validate and consume a one-time SSE ticket. Raises 401 if invalid."""
    r = await get_redis()
    user_id_str = await r.get(f"sse_ticket:{ticket}")
    if not user_id_str:
        raise HTTPException(status_code=401, detail="Invalid or expired ticket")
    await r.delete(f"sse_ticket:{ticket}")
    return uuid.UUID(user_id_str)


async def get_current_user_id_from_query(
    token: str = Query(..., alias="token"),
) -> uuid.UUID:
    """FastAPI dependency: extract user_id from JWT via query param.

    Used for SSE endpoints where the browser's EventSource API
    cannot set custom Authorization headers.
    """
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )

    # Check Redis blacklist for revoked tokens
    iat = payload.get("iat", 0)
    if isinstance(iat, datetime):
        iat = iat.timestamp()
    r = await get_redis()
    if await is_token_blacklisted(r, user_id, float(iat)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
        )

    return user_id


async def get_current_active_user(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """FastAPI dependency: get full User object, verify active."""
    from app.models.user import User

    repo = UserRepo(db)
    user = await repo.get_by_id(user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


async def get_current_admin_user(
    user=Depends(get_current_active_user),
):
    """FastAPI dependency: verify user is an admin."""
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user
