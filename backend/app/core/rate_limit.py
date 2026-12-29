import logging
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable

from fastapi import HTTPException, Request, status
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import settings

logger = logging.getLogger(__name__)

_memory_lock = threading.Lock()
_memory_buckets: dict[str, deque[float]] = {}
_redis_client: Redis | None = None
_redis_unavailable_until = 0.0
_redis_lock = threading.Lock()


def _get_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for", "")
    if forwarded_for:
        first_ip = forwarded_for.split(",")[0].strip()
        if first_ip:
            return first_ip
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _get_redis_client() -> Redis | None:
    global _redis_client, _redis_unavailable_until
    if not settings.redis_url:
        return None
    now = time.monotonic()
    if now < _redis_unavailable_until:
        return None
    with _redis_lock:
        if now < _redis_unavailable_until:
            return None
        if _redis_client is None:
            try:
                _redis_client = Redis.from_url(
                    settings.redis_url,
                    socket_connect_timeout=0.5,
                    socket_timeout=0.5,
                )
            except (RedisError, ValueError):
                _redis_unavailable_until = now + 30.0
                return None
        return _redis_client


def _check_redis_limit(
    key: str,
    limit: int,
    window_seconds: int,
) -> tuple[bool, int] | None:
    global _redis_unavailable_until
    client = _get_redis_client()
    if client is None:
        return None
    now = time.time()
    window_start = now - window_seconds
    member = f"{now}:{uuid.uuid4().hex}"
    try:
        pipe = client.pipeline(transaction=True)
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zcard(key)
        pipe.zadd(key, {member: now})
        pipe.expire(key, window_seconds + 1)
        _, current_count, _, _ = pipe.execute()
        if int(current_count) >= limit:
            client.zrem(key, member)
            oldest = client.zrange(key, 0, 0, withscores=True)
            retry_after = window_seconds
            if oldest:
                retry_after = max(1, int(oldest[0][1] + window_seconds - now))
            return False, retry_after
        return True, 0
    except RedisError:
        _redis_unavailable_until = time.monotonic() + 30.0
        logger.debug("Rate limiter falling back to in-memory store")
        return None


def _check_memory_limit(
    key: str,
    limit: int,
    window_seconds: int,
) -> tuple[bool, int]:
    now = time.monotonic()
    window_start = now - window_seconds
    with _memory_lock:
        bucket = _memory_buckets.get(key)
        if bucket is None:
            bucket = deque()
            _memory_buckets[key] = bucket
        while bucket and bucket[0] <= window_start:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(bucket[0] + window_seconds - now))
            return False, retry_after
        bucket.append(now)
        if len(_memory_buckets) > 10_000:
            stale = [k for k, v in _memory_buckets.items() if not v or v[-1] <= window_start]
            for stale_key in stale:
                _memory_buckets.pop(stale_key, None)
        return True, 0


def reset_in_memory_limits() -> None:
    with _memory_lock:
        _memory_buckets.clear()


def rate_limit(
    scope: str,
    limit: int,
    window_seconds: int,
) -> Callable[[Request], None]:
    def dependency(request: Request) -> None:
        if not settings.rate_limit_enabled:
            return
        client_ip = _get_client_ip(request)
        key = f"motorly:rl:{scope}:{client_ip}"
        redis_result = _check_redis_limit(key, limit, window_seconds)
        allowed, retry_after = (
            redis_result
            if redis_result is not None
            else _check_memory_limit(key, limit, window_seconds)
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

    return dependency
