import json
from uuid import UUID

import pika

from core.config import settings


def _connection() -> pika.BlockingConnection:
    return pika.BlockingConnection(pika.URLParameters(settings.rabbitmq_url))


def declare_queues(channel: pika.channel.Channel) -> None:
    channel.exchange_declare(exchange="oj.dlx", exchange_type="direct", durable=True)
    channel.queue_declare(queue=f"{settings.judge_queue_name}.dead", durable=True)
    channel.queue_bind(queue=f"{settings.judge_queue_name}.dead", exchange="oj.dlx", routing_key=f"{settings.judge_queue_name}.dead")
    channel.queue_declare(
        queue=settings.judge_queue_name,
        durable=True,
        arguments={"x-dead-letter-exchange": "oj.dlx", "x-dead-letter-routing-key": f"{settings.judge_queue_name}.dead"},
    )
    channel.queue_declare(queue=settings.result_queue_name, durable=True)


def publish_submission_job(
    *,
    submission_id: UUID,
    user_id: UUID,
    problem_id: UUID,
    language: str,
    time_limit_ms: int,
    memory_limit_mb: int,
) -> None:
    payload = {
        "submission_id": str(submission_id),
        "user_id": str(user_id),
        "problem_id": str(problem_id),
        "language": language,
        "time_limit_ms": time_limit_ms,
        "memory_limit_mb": memory_limit_mb,
    }
    with _connection() as conn:
        channel = conn.channel()
        declare_queues(channel)
        channel.basic_publish(
            exchange="",
            routing_key=settings.judge_queue_name,
            body=json.dumps(payload).encode("utf-8"),
            properties=pika.BasicProperties(content_type="application/json", delivery_mode=pika.DeliveryMode.Persistent),
        )
