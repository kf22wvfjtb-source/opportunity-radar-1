import time

from fastapi import HTTPException, status
from redis.asyncio import Redis


async def check_rate_limit(
    r: Redis,
    key: str,
    max_attempts: int,
    window_seconds: int,
) -> None:
    """Sliding window rate limit using Redis sorted sets. Raises 429 if exceeded."""
    now = time.time()
    window_start = now - window_seconds

    pipe = r.pipeline()
    pipe.zremrangebyscore(key, 0, window_start)
    pipe.zadd(key, {str(now): now})
    pipe.zcard(key)
    pipe.expire(key, window_seconds)
    results = await pipe.execute()

    count = results[2]
    if count > max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Please try again later.",
            headers={"Retry-After": str(window_seconds)},
        )
