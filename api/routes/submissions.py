from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from core.dependencies import get_current_user
from database import get_db
from models.enums import UserRole, VerdictStatus
from models.problem import Problem
from models.submission import Submission
from models.user import User
from schemas.submission import SubmissionCreate, SubmissionQueued, SubmissionRead
from services.queue import publish_submission_job
from services.redis_service import allow_submission


router = APIRouter(prefix="/submissions", tags=["submissions"])


@router.post("", response_model=SubmissionQueued, status_code=status.HTTP_202_ACCEPTED)
def create_submission(payload: SubmissionCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> SubmissionQueued:
    if not allow_submission(current_user.id):
        raise HTTPException(status_code=429, detail="Submission rate limit exceeded")
    problem = db.get(Problem, payload.problem_id)
    if not problem or (not problem.is_published and current_user.role != UserRole.admin):
        raise HTTPException(status_code=404, detail="Problem not found")
    submission = Submission(
        user_id=current_user.id,
        problem_id=problem.id,
        language=payload.language,
        source_code=payload.source_code,
        status=VerdictStatus.PENDING,
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)
    try:
        publish_submission_job(
            submission_id=submission.id,
            user_id=current_user.id,
            problem_id=problem.id,
            language=payload.language.value,
            time_limit_ms=problem.time_limit_ms,
            memory_limit_mb=problem.memory_limit_mb,
        )
        submission.status = VerdictStatus.QUEUED
        db.commit()
    except Exception as exc:
        submission.status = VerdictStatus.SYSTEM_ERROR
        submission.verdict = VerdictStatus.SYSTEM_ERROR
        submission.error_message = f"Queue publish failed: {exc}"
        db.commit()
        raise HTTPException(status_code=503, detail="Judge queue is unavailable")
    return SubmissionQueued(submission_id=submission.id, status=submission.status)


@router.get("", response_model=list[SubmissionRead])
def list_my_submissions(
    problem_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Submission]:
    query = (
        select(Submission)
        .options(selectinload(Submission.test_case_results))
        .where(Submission.user_id == current_user.id)
        .order_by(Submission.submitted_at.desc())
        .limit(100)
    )
    if problem_id:
        query = query.where(Submission.problem_id == problem_id)
    return list(db.scalars(query).all())


@router.get("/{submission_id}", response_model=SubmissionRead)
def get_submission(submission_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Submission:
    submission = db.scalar(select(Submission).options(selectinload(Submission.test_case_results)).where(Submission.id == submission_id))
    if not submission or (submission.user_id != current_user.id and current_user.role != UserRole.admin):
        raise HTTPException(status_code=404, detail="Submission not found")
    return submission
