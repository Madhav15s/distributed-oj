import json
import time

import pika
import psycopg2
import redis

from config import RABBITMQ_URL, REDIS_URL, RESULT_QUEUE_NAME
from db import accepted_count, persist_result


def connect_with_retry() -> pika.BlockingConnection:
    params = pika.URLParameters(RABBITMQ_URL)
    while True:
        try:
            return pika.BlockingConnection(params)
        except pika.exceptions.AMQPConnectionError:
            print("result service: waiting for RabbitMQ", flush=True)
            time.sleep(3)


def store(result: dict) -> None:
    try:
        persist_result(result)
    except psycopg2.IntegrityError:
        # A test case was deleted while this submission was being judged:
        # keep the verdict, drop the per-test rows that no longer have a parent.
        result["test_case_results"] = []
        persist_result(result)


def make_handler(redis_client):
    def handle_result(channel, method, _properties, body: bytes) -> None:
        try:
            result = json.loads(body.decode("utf-8"))
            result["submission_id"], result["verdict"]
        except (ValueError, KeyError):
            print("result service: dropping malformed result", flush=True)
            channel.basic_ack(delivery_tag=method.delivery_tag)
            return
        try:
            store(result)
        except psycopg2.Error as exc:
            # Database unavailable: put the message back and retry shortly.
            print(f"result service: database error, requeueing: {exc}", flush=True)
            time.sleep(2)
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
            return

        try:
            if result["verdict"] == "ACCEPTED" and result.get("user_id"):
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
        except redis.RedisError as exc:
            # The verdict is already stored; clients also read it from the API.
            print(f"result service: redis error: {exc}", flush=True)
        channel.basic_ack(delivery_tag=method.delivery_tag)

    return handle_result


def main() -> None:
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
    while True:
        connection = connect_with_retry()
        channel = connection.channel()
        channel.queue_declare(queue=RESULT_QUEUE_NAME, durable=True)
        channel.basic_qos(prefetch_count=20)
        channel.basic_consume(queue=RESULT_QUEUE_NAME, on_message_callback=make_handler(redis_client))
        print("result service waiting for verdicts", flush=True)
        try:
            channel.start_consuming()
        except pika.exceptions.AMQPError as exc:
            print(f"result service: connection lost ({exc!r}), reconnecting", flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
