from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.dependencies import get_current_user, require_admin
from database import get_db
from models.contest import Contest, ContestRegistration
from models.user import User
from schemas.contest import ContestCreate, ContestRead


router = APIRouter(prefix="/contests", tags=["contests"])


@router.get("", response_model=list[ContestRead])
def list_contests(db: Session = Depends(get_db)) -> list[Contest]:
    return list(db.scalars(select(Contest).where(Contest.is_published.is_(True)).order_by(Contest.starts_at.desc())).all())


@router.post("", response_model=ContestRead, status_code=status.HTTP_201_CREATED)
def create_contest(payload: ContestCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> Contest:
    if payload.ends_at <= payload.starts_at:
        raise HTTPException(status_code=422, detail="Contest end must be after start")
    contest = Contest(**payload.model_dump(), created_by=admin.id)
    db.add(contest)
    db.commit()
    db.refresh(contest)
    return contest


@router.post("/{contest_id}/register", status_code=status.HTTP_204_NO_CONTENT)
def register_for_contest(contest_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> None:
    contest = db.get(Contest, contest_id)
    if not contest or not contest.is_published:
        raise HTTPException(status_code=404, detail="Contest not found")
    if db.get(ContestRegistration, {"contest_id": contest_id, "user_id": current_user.id}):
        return
    db.add(ContestRegistration(contest_id=contest_id, user_id=current_user.id))
    db.commit()
