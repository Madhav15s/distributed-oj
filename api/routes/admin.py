from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from core.dependencies import require_admin
from database import get_db
from models.problem import Problem, TestCase
from models.submission import Submission
from models.user import User
from schemas.problem import TestCaseCreate, TestCaseRead
from schemas.submission import SubmissionRead


router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/problems/{problem_id}/test-cases", response_model=TestCaseRead, status_code=status.HTTP_201_CREATED)
def add_test_case(problem_id: UUID, payload: TestCaseCreate, db: Session = Depends(get_db), _: User = Depends(require_admin)) -> TestCase:
    if not db.get(Problem, problem_id):
        raise HTTPException(status_code=404, detail="Problem not found")
    case = TestCase(problem_id=problem_id, **payload.model_dump())
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


@router.delete("/test-cases/{test_case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_test_case(test_case_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_admin)) -> None:
    case = db.get(TestCase, test_case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Test case not found")
    db.delete(case)
    db.commit()


@router.get("/submissions", response_model=list[SubmissionRead])
def list_submissions(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> list[Submission]:
    return list(db.scalars(select(Submission).options(selectinload(Submission.test_case_results)).order_by(Submission.submitted_at.desc()).limit(200)).all())
