import json
import logging
from uuid import UUID

import redis
import redis.asyncio as aioredis

from core.config import settings


logger = logging.getLogger(__name__)
LEADERBOARD_KEY = "leaderboard:global"
_client: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=5)
    return _client


def get_async_redis() -> aioredis.Redis:
    return aioredis.from_url(settings.redis_url, decode_responses=True)


def allow_submission(user_id: UUID) -> bool:
    key = f"rate:submit:{user_id}"
    try:
        pipe = get_redis().pipeline()
        pipe.incr(key)
        pipe.expire(key, 60, nx=True)
        count, _ = pipe.execute()
    except redis.RedisError:
        logger.warning("rate limiter unavailable; allowing submission")
        return True
    return count <= settings.rate_limit_submissions_per_minute


def publish_submission_event(submission_id: str, payload: dict) -> None:
    get_redis().publish(f"submission:{submission_id}", json.dumps(payload))


def leaderboard_top(limit: int = 50) -> list[dict] | None:
    """Top users by accepted problems; ties broken by user id. None if Redis is down."""
    try:
        rows = get_redis().zrevrange(LEADERBOARD_KEY, 0, limit - 1, withscores=True)
    except redis.RedisError:
        return None
    return [{"user_id": user_id, "accepted_count": int(score)} for user_id, score in rows]


def leaderboard_replace(counts: dict[str, int]) -> None:
    try:
        pipe = get_redis().pipeline()
        pipe.delete(LEADERBOARD_KEY)
        if counts:
            pipe.zadd(LEADERBOARD_KEY, counts)
        pipe.execute()
    except redis.RedisError:
        logger.warning("could not rebuild leaderboard cache")
