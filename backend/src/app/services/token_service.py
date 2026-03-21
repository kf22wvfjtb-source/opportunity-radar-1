import time
import uuid

from redis.asyncio import Redis

from app.config import settings


async def blacklist_user_tokens(r: Redis, user_id: uuid.UUID) -> None:
    """Invalidate all tokens issued before now for a user."""
    key = f"blacklist:user:{user_id}"
    ttl = max(
        settings.jwt_access_token_expire_minutes * 60,
        settings.jwt_refresh_token_expire_days * 86400,
    )
    await r.set(key, str(time.time()), ex=ttl)


async def is_token_blacklisted(r: Redis, user_id: uuid.UUID, iat: float) -> bool:
    """Check if a token was issued before the user's blacklist timestamp."""
    key = f"blacklist:user:{user_id}"
    blacklist_ts = await r.get(key)
    if blacklist_ts is None:
        return False
    return iat < float(blacklist_ts)
