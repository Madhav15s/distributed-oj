from uuid import UUID

from api.services.queue import publish_submission_job


def dispatch_submission(
    submission_id: UUID,
    user_id: UUID,
    problem_id: UUID,
    language: str,
    time_limit_ms: int,
    memory_limit_mb: int,
) -> None:
    publish_submission_job(
        submission_id=submission_id,
        user_id=user_id,
        problem_id=problem_id,
        language=language,
        time_limit_ms=time_limit_ms,
        memory_limit_mb=memory_limit_mb,
    )
