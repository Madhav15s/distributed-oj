from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from core.dependencies import get_optional_user, require_admin
from database import get_db
from models.enums import DifficultyLevel, UserRole
from models.problem import Problem, TestCase
from models.user import User
from schemas.problem import ProblemCreate, ProblemRead, ProblemUpdate, TestCaseRead


router = APIRouter(prefix="/problems", tags=["problems"])


def _visible_test_cases(problem: Problem, user: User | None = None) -> list[TestCase]:
    if user and user.role == UserRole.admin:
        return list(problem.test_cases)
    return [case for case in problem.test_cases if case.is_sample]


def _problem_payload(problem: Problem, user: User | None = None) -> dict:
    return {
        "id": problem.id,
        "title": problem.title,
        "slug": problem.slug,
        "description": problem.description,
        "difficulty": problem.difficulty,
        "time_limit_ms": problem.time_limit_ms,
        "memory_limit_mb": problem.memory_limit_mb,
        "is_published": problem.is_published,
        "test_cases": [TestCaseRead.model_validate(case) for case in _visible_test_cases(problem, user)],
    }


@router.get("", response_model=list[ProblemRead])
def list_problems(
    difficulty: DifficultyLevel | None = None,
    search: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
) -> list[dict]:
    query = select(Problem).options(selectinload(Problem.test_cases)).order_by(Problem.title)
    if not current_user or current_user.role != UserRole.admin:
        query = query.where(Problem.is_published.is_(True))
    if difficulty:
        query = query.where(Problem.difficulty == difficulty)
    if search:
        query = query.where(Problem.title.ilike(f"%{search}%"))
    return [_problem_payload(problem, current_user) for problem in db.scalars(query).all()]


@router.get("/{slug}", response_model=ProblemRead)
def get_problem(slug: str, db: Session = Depends(get_db), current_user: User | None = Depends(get_optional_user)) -> dict:
    problem = db.scalar(select(Problem).options(selectinload(Problem.test_cases)).where(Problem.slug == slug))
    if not problem or (not problem.is_published and (not current_user or current_user.role != UserRole.admin)):
        raise HTTPException(status_code=404, detail="Problem not found")
    return _problem_payload(problem, current_user)


@router.post("", response_model=ProblemRead, status_code=status.HTTP_201_CREATED)
def create_problem(payload: ProblemCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict:
    if db.scalar(select(Problem).where(Problem.slug == payload.slug)):
        raise HTTPException(status_code=409, detail="Problem slug already exists")
    problem = Problem(
        title=payload.title,
        slug=payload.slug,
        description=payload.description,
        difficulty=payload.difficulty,
        time_limit_ms=payload.time_limit_ms,
        memory_limit_mb=payload.memory_limit_mb,
        is_published=payload.is_published,
        created_by=admin.id,
        test_cases=[TestCase(**case.model_dump()) for case in payload.test_cases],
    )
    db.add(problem)
    db.commit()
    db.refresh(problem)
    return _problem_payload(problem, admin)


@router.patch("/{problem_id}", response_model=ProblemRead)
def update_problem(problem_id: UUID, payload: ProblemUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict:
    problem = db.get(Problem, problem_id)
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(problem, field, value)
    db.commit()
    db.refresh(problem)
    return _problem_payload(problem, admin)


@router.delete("/{problem_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_problem(problem_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_admin)) -> None:
    problem = db.get(Problem, problem_id)
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    db.delete(problem)
    db.commit()
