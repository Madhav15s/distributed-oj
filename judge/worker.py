import json
import time

import pika

from config import JUDGE_QUEUE_NAME, RABBITMQ_URL, RESULT_QUEUE_NAME, WORKER_ID
from db import fetch_submission_bundle, mark_running
from sandbox import judge_submission


def connect_with_retry() -> pika.BlockingConnection:
    params = pika.URLParameters(RABBITMQ_URL)
    while True:
        try:
            return pika.BlockingConnection(params)
        except pika.exceptions.AMQPConnectionError:
            time.sleep(3)


def declare_queues(channel) -> None:
    channel.exchange_declare(exchange="oj.dlx", exchange_type="direct", durable=True)
    channel.queue_declare(queue=f"{JUDGE_QUEUE_NAME}.dead", durable=True)
    channel.queue_bind(queue=f"{JUDGE_QUEUE_NAME}.dead", exchange="oj.dlx", routing_key=f"{JUDGE_QUEUE_NAME}.dead")
    channel.queue_declare(
        queue=JUDGE_QUEUE_NAME,
        durable=True,
        arguments={"x-dead-letter-exchange": "oj.dlx", "x-dead-letter-routing-key": f"{JUDGE_QUEUE_NAME}.dead"},
    )
    channel.queue_declare(queue=RESULT_QUEUE_NAME, durable=True)


def handle_message(channel, method, _properties, body: bytes) -> None:
    job = json.loads(body.decode("utf-8"))
    result = {
        "submission_id": job["submission_id"],
        "user_id": job["user_id"],
        "problem_id": job["problem_id"],
        "worker_id": WORKER_ID,
    }
    try:
        mark_running(job["submission_id"], WORKER_ID)
        bundle = fetch_submission_bundle(job["submission_id"])
        result.update(
            judge_submission(
                language=bundle["language"],
                source_code=bundle["source_code"],
                test_cases=bundle["test_cases"],
                time_limit_ms=bundle["time_limit_ms"],
                memory_limit_mb=bundle["memory_limit_mb"],
            )
        )
    except Exception as exc:
        result.update({"verdict": "SYSTEM_ERROR", "runtime_ms": None, "memory_used_mb": None, "error_message": str(exc), "test_case_results": []})
    channel.basic_publish(
        exchange="",
        routing_key=RESULT_QUEUE_NAME,
        body=json.dumps(result).encode("utf-8"),
        properties=pika.BasicProperties(content_type="application/json", delivery_mode=pika.DeliveryMode.Persistent),
    )
    channel.basic_ack(delivery_tag=method.delivery_tag)


def main() -> None:
    connection = connect_with_retry()
    channel = connection.channel()
    declare_queues(channel)
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=JUDGE_QUEUE_NAME, on_message_callback=handle_message)
    print(f"{WORKER_ID} waiting for submissions")
    channel.start_consuming()


if __name__ == "__main__":
    main()
