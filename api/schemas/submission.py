from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from models.enums import Language, VerdictStatus


class SubmissionCreate(BaseModel):
    problem_id: UUID
    language: Language
    source_code: str = Field(min_length=1, max_length=100_000)


class SubmissionQueued(BaseModel):
    submission_id: UUID
    status: VerdictStatus


class TestCaseResultRead(BaseModel):
    id: UUID
    test_case_id: UUID
    status: VerdictStatus
    runtime_ms: int | None
    memory_used_mb: float | None
    actual_output: str | None

    model_config = ConfigDict(from_attributes=True)


class SubmissionRead(BaseModel):
    id: UUID
    user_id: UUID
    problem_id: UUID
    language: Language
    status: VerdictStatus
    verdict: VerdictStatus | None
    runtime_ms: int | None
    memory_used_mb: float | None
    error_message: str | None
    worker_id: str | None
    submitted_at: datetime
    judged_at: datetime | None
    test_case_results: list[TestCaseResultRead] = []

    model_config = ConfigDict(from_attributes=True)
