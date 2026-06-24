import json
from uuid import UUID

import redis
import redis.asyncio as aioredis

from core.config import settings


def get_redis() -> redis.Redis:
    return redis.from_url(settings.redis_url, decode_responses=True)


def get_async_redis() -> aioredis.Redis:
    return aioredis.from_url(settings.redis_url, decode_responses=True)


def allow_submission(user_id: UUID) -> bool:
    client = get_redis()
    key = f"rate:submit:{user_id}"
    count = client.incr(key)
    if count == 1:
        client.expire(key, 60)
    return count <= settings.rate_limit_submissions_per_minute


def publish_submission_event(submission_id: str, payload: dict) -> None:
    get_redis().publish(f"submission:{submission_id}", json.dumps(payload))


def leaderboard_top(limit: int = 50) -> list[dict]:
    client = get_redis()
    rows = client.zrevrange("leaderboard:global", 0, limit - 1, withscores=True)
    return [{"user_id": user_id, "accepted_count": int(score), "rank": index + 1} for index, (user_id, score) in enumerate(rows)]
