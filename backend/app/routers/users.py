"""Public user pages (/u/:username in the frontend): a public account's
username, when it joined, and its submitted profiles - with ratings only for
those in the top half (docs/design/qualitative-feedback.md, "The user page")."""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, col, func, select

from app.auth import get_current_user_optional
from app.db import get_session
from app.models import SUBMITTED, Feedback, Profile, User
from app.profile_views import RankContext, to_card, to_read
from app.schemas import UserPageProfileRead, UserPageRead
from app.usernames import username_key

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/{username}", response_model=UserPageRead)
def get_user_page(
    username: str,
    session: Session = Depends(get_session),
    current_user: User | None = Depends(get_current_user_optional),
):
    """404 for a private account, as for one that doesn't exist, so a
    username can't be used to find out whether a private account exists.
    Owners see their own page as everyone else does."""
    user = session.exec(select(User).where(User.username_key == username_key(username))).first()
    if user is None or not user.is_public or user.suspended_at is not None:
        raise HTTPException(status_code=404, detail="User not found")

    profiles = session.exec(
        select(Profile)
        .where(Profile.owner_id == user.id, Profile.status == SUBMITTED)
        .order_by(col(Profile.submitted_at).desc())
    ).all()
    ranks = RankContext(session)
    return UserPageRead(
        id=user.id,
        username=user.username,
        joined=user.created_at.date().replace(day=1),
        feedback_written=session.exec(
            select(func.count()).select_from(Feedback).where(Feedback.writer_id == user.id)
        ).one(),
        feedback_helpful=session.exec(
            select(func.count())
            .select_from(Feedback)
            .where(Feedback.writer_id == user.id, col(Feedback.helpful_at).is_not(None))
        ).one(),
        profiles=[
            UserPageProfileRead(
                card=to_card(profile, session),
                submitted_at=profile.submitted_at,
                leaderboard=to_read(profile, session, current_user, ranks) if ranks.in_top_half(profile) else None,
            )
            for profile in profiles
        ],
    )
