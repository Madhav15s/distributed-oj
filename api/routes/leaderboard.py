from fastapi import APIRouter, Depends, Query
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from database import get_db
from models.enums import VerdictStatus
from models.submission import Submission
from models.user import User
from services.redis_service import leaderboard_replace, leaderboard_top


router = APIRouter(prefix="/leaderboard", tags=["leaderboard"])


def _accepted_counts(db: Session) -> list[tuple[str, int]]:
    rows = db.execute(
        select(Submission.user_id, func.count(distinct(Submission.problem_id)).label("accepted_count"))
        .where(Submission.verdict == VerdictStatus.ACCEPTED)
        .group_by(Submission.user_id)
    ).all()
    return [(str(row.user_id), row.accepted_count) for row in rows]


@router.get("")
def get_leaderboard(db: Session = Depends(get_db), limit: int = Query(default=50, ge=1, le=200)) -> list[dict]:
    rows = leaderboard_top(limit)
    if rows is None:  # Redis unavailable: answer straight from the database
        counts = sorted(_accepted_counts(db), key=lambda item: -item[1])[:limit]
        rows = [{"user_id": user_id, "accepted_count": count} for user_id, count in counts]
    elif not rows:
        # Cache empty (first start or Redis was flushed): rebuild it from the
        # source of truth so the leaderboard never silently loses users.
        counts = _accepted_counts(db)
        if counts:
            leaderboard_replace(dict(counts))
            rows = leaderboard_top(limit) or []
    users = {str(user.id): user.username for user in db.scalars(select(User).where(User.id.in_([row["user_id"] for row in rows]))).all()}
    ranked = []
    for row in rows:
        if row["user_id"] not in users:  # deleted account
            continue
        ranked.append({"rank": len(ranked) + 1, "user_id": row["user_id"], "username": users[row["user_id"]], "accepted_count": row["accepted_count"]})
    return ranked
