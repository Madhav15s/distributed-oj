import json
import time

import pika
import redis

from config import RABBITMQ_URL, REDIS_URL, RESULT_QUEUE_NAME
from db import accepted_count, persist_result


def connect_with_retry() -> pika.BlockingConnection:
    params = pika.URLParameters(RABBITMQ_URL)
    while True:
        try:
            return pika.BlockingConnection(params)
        except pika.exceptions.AMQPConnectionError:
            time.sleep(3)


def handle_result(channel, method, _properties, body: bytes) -> None:
    result = json.loads(body.decode("utf-8"))
    persist_result(result)
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
    if result.get("verdict") == "ACCEPTED" and result.get("user_id"):
        redis_client.zadd("leaderboard:global", {result["user_id"]: accepted_count(result["user_id"])})
    redis_client.publish(
        f"submission:{result['submission_id']}",
        json.dumps(
            {
                "type": "verdict",
                "submission_id": result["submission_id"],
                "status": result["verdict"],
                "verdict": result["verdict"],
                "runtime_ms": result.get("runtime_ms"),
                "memory_used_mb": result.get("memory_used_mb"),
                "error_message": result.get("error_message"),
                "worker_id": result.get("worker_id"),
            }
        ),
    )
    channel.basic_ack(delivery_tag=method.delivery_tag)


def main() -> None:
    connection = connect_with_retry()
    channel = connection.channel()
    channel.queue_declare(queue=RESULT_QUEUE_NAME, durable=True)
    channel.basic_qos(prefetch_count=20)
    channel.basic_consume(queue=RESULT_QUEUE_NAME, on_message_callback=handle_result)
    print("result service waiting for verdicts")
    channel.start_consuming()


if __name__ == "__main__":
    main()
