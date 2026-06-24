from collections.abc import Iterable

import psycopg2
from psycopg2.extras import RealDictCursor, execute_values

from config import DATABASE_URL


def connect():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def fetch_submission_bundle(submission_id: str) -> dict:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT s.id, s.source_code, s.language, s.user_id, p.id AS problem_id,
                   p.time_limit_ms, p.memory_limit_mb
            FROM submissions s
            JOIN problems p ON p.id = s.problem_id
            WHERE s.id = %s
            """,
            (submission_id,),
        )
        submission = cur.fetchone()
        if not submission:
            raise ValueError(f"submission {submission_id} not found")
        cur.execute(
            """
            SELECT id, input, expected_output, order_index
            FROM test_cases
            WHERE problem_id = %s
            ORDER BY order_index, created_at
            """,
            (submission["problem_id"],),
        )
        submission["test_cases"] = list(cur.fetchall())
        return submission


def mark_running(submission_id: str, worker_id: str) -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE submissions SET status = 'RUNNING', worker_id = %s WHERE id = %s", (worker_id, submission_id))


def persist_result(result: dict) -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM test_case_results WHERE submission_id = %s", (result["submission_id"],))
        rows: Iterable[tuple] = [
            (
                result["submission_id"],
                case["test_case_id"],
                case["status"],
                case.get("runtime_ms"),
                case.get("memory_used_mb"),
                case.get("actual_output"),
            )
            for case in result.get("test_case_results", [])
        ]
        if rows:
            execute_values(
                cur,
                """
                INSERT INTO test_case_results
                    (submission_id, test_case_id, status, runtime_ms, memory_used_mb, actual_output)
                VALUES %s
                """,
                rows,
            )
        cur.execute(
            """
            UPDATE submissions
            SET status = %s,
                verdict = %s,
                runtime_ms = %s,
                memory_used_mb = %s,
                error_message = %s,
                worker_id = COALESCE(%s, worker_id),
                judged_at = NOW()
            WHERE id = %s
            RETURNING user_id, problem_id
            """,
            (
                result["verdict"],
                result["verdict"],
                result.get("runtime_ms"),
                result.get("memory_used_mb"),
                result.get("error_message"),
                result.get("worker_id"),
                result["submission_id"],
            ),
        )
        owner = cur.fetchone()
        result["user_id"] = str(owner["user_id"]) if owner else result.get("user_id")
        result["problem_id"] = str(owner["problem_id"]) if owner else result.get("problem_id")


def accepted_count(user_id: str) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT COUNT(DISTINCT problem_id) AS accepted_count
            FROM submissions
            WHERE user_id = %s AND verdict = 'ACCEPTED'
            """,
            (user_id,),
        )
        return int(cur.fetchone()["accepted_count"])
