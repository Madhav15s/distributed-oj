from fastapi import APIRouter, Depends
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from database import get_db
from models.enums import VerdictStatus
from models.submission import Submission
from models.user import User
from services.redis_service import leaderboard_top


router = APIRouter(prefix="/leaderboard", tags=["leaderboard"])


@router.get("")
def get_leaderboard(db: Session = Depends(get_db), limit: int = 50) -> list[dict]:
    cached = leaderboard_top(limit)
    if cached:
        users = {str(user.id): user for user in db.scalars(select(User).where(User.id.in_([row["user_id"] for row in cached]))).all()}
        for row in cached:
            user = users.get(row["user_id"])
            row["username"] = user.username if user else row["user_id"]
        return cached
    rows = db.execute(
        select(User.id, User.username, func.count(distinct(Submission.problem_id)).label("accepted_count"))
        .join(Submission, Submission.user_id == User.id)
        .where(Submission.verdict == VerdictStatus.ACCEPTED)
        .group_by(User.id, User.username)
        .order_by(func.count(distinct(Submission.problem_id)).desc())
        .limit(limit)
    ).all()
    return [{"rank": index + 1, "user_id": str(row.id), "username": row.username, "accepted_count": row.accepted_count} for index, row in enumerate(rows)]
