import functools
import json
import threading
import time

import pika
import redis

from config import CPU_FRACTION, JUDGE_EXECUTOR, JUDGE_QUEUE_NAME, RABBITMQ_URL, REDIS_URL, RESULT_QUEUE_NAME, WORKER_ID
from db import claim_submission, fetch_submission_bundle
from sandbox import judge_submission


def connect_with_retry() -> pika.BlockingConnection:
    params = pika.URLParameters(RABBITMQ_URL)
    params.heartbeat = 60
    while True:
        try:
            return pika.BlockingConnection(params)
        except pika.exceptions.AMQPConnectionError:
            print(f"{WORKER_ID}: waiting for RabbitMQ", flush=True)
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


def publish_event(redis_client, submission_id: str, payload: dict) -> None:
    try:
        redis_client.publish(f"submission:{submission_id}", json.dumps(payload))
    except redis.RedisError as exc:  # live updates are best-effort
        print(f"{WORKER_ID}: could not publish progress: {exc}", flush=True)


def judge_job(job: dict, redis_client) -> dict | None:
    """Judge one job. Returns the result message, or None if another worker
    already finished this submission (e.g. a redelivered message)."""
    submission_id = job["submission_id"]
    result = {"submission_id": submission_id, "user_id": job.get("user_id"), "problem_id": job.get("problem_id"), "worker_id": WORKER_ID}
    try:
        if not claim_submission(submission_id, WORKER_ID):
            print(f"{WORKER_ID}: {submission_id} already judged, skipping", flush=True)
            return None
        publish_event(redis_client, submission_id, {"type": "status", "submission_id": submission_id, "status": "RUNNING", "worker_id": WORKER_ID})
        bundle = fetch_submission_bundle(submission_id)

        def on_progress(done: int, total: int) -> None:
            publish_event(
                redis_client,
                submission_id,
                {"type": "progress", "submission_id": submission_id, "status": "RUNNING", "tests_done": done, "tests_total": total},
            )

        result.update(
            judge_submission(
                language=bundle["language"],
                source_code=bundle["source_code"],
                test_cases=bundle["test_cases"],
                time_limit_ms=bundle["time_limit_ms"],
                memory_limit_mb=bundle["memory_limit_mb"],
                on_progress=on_progress,
            )
        )
    except Exception as exc:  # infrastructure problem, not the submission's fault
        print(f"{WORKER_ID}: system error on {submission_id}: {exc!r}", flush=True)
        result.update({"verdict": "SYSTEM_ERROR", "runtime_ms": None, "memory_used_mb": None, "error_message": f"Judge error: {exc}", "test_case_results": []})
    for case in result.get("test_case_results", []):
        case.pop("stderr", None)
    return result


def finish(channel, delivery_tag: int, result: dict | None) -> None:
    """Runs on the connection's thread (pika is not thread-safe)."""
    if result is not None:
        channel.basic_publish(
            exchange="",
            routing_key=RESULT_QUEUE_NAME,
            body=json.dumps(result).encode("utf-8"),
            properties=pika.BasicProperties(content_type="application/json", delivery_mode=pika.DeliveryMode.Persistent),
        )
    channel.basic_ack(delivery_tag=delivery_tag)


def main() -> None:
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
    print(f"{WORKER_ID}: executor={JUDGE_EXECUTOR} cpu_fraction={CPU_FRACTION}", flush=True)
    while True:
        connection = connect_with_retry()
        channel = connection.channel()
        declare_queues(channel)
        channel.basic_qos(prefetch_count=1)

        def on_message(ch, method, _properties, body: bytes) -> None:
            try:
                job = json.loads(body.decode("utf-8"))
                job["submission_id"]
            except (ValueError, KeyError):
                print(f"{WORKER_ID}: dropping malformed job", flush=True)
                ch.basic_reject(delivery_tag=method.delivery_tag, requeue=False)  # -> dead-letter queue
                return

            # Judge in a thread so the connection keeps sending heartbeats
            # while long test suites run.
            def work() -> None:
                result = judge_job(job, redis_client)
                connection.add_callback_threadsafe(functools.partial(finish, ch, method.delivery_tag, result))

            threading.Thread(target=work, daemon=True).start()

        channel.basic_consume(queue=JUDGE_QUEUE_NAME, on_message_callback=on_message)
        print(f"{WORKER_ID} waiting for submissions", flush=True)
        try:
            channel.start_consuming()
        except pika.exceptions.AMQPError as exc:
            print(f"{WORKER_ID}: connection lost ({exc!r}), reconnecting", flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
