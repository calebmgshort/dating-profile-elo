"""Feedback on profiles: writing it, the queue (/give-feedback), the owner's
view and Helpful (docs/design/qualitative-feedback.md, "Feedback"; which
profile comes next is app.feedback)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, col, func, select

from app.analytics import Visit, get_visit, record_event
from app.auth import get_current_user
from app.db import get_session
from app.feedback import DAILY_LIMIT, MAX_LENGTH, next_profile
from app.models import SUBMITTED, Feedback, FeedbackSkip, Profile, User
from app.profile_views import to_card
from app.schemas import FeedbackCreate, FeedbackQueueRead, FeedbackRead, FeedbackSkipCreate, FeedbackUpdate

router = APIRouter(tags=["feedback"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clean(text: str) -> str:
    text = text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Please write something")
    if len(text) > MAX_LENGTH:
        raise HTTPException(status_code=400, detail=f"Please keep it under {MAX_LENGTH} characters")
    return text


def feedback_read(session: Session, feedback: Feedback) -> FeedbackRead:
    writer = session.get(User, feedback.writer_id)
    live = writer is not None and writer.deleted_at is None
    return FeedbackRead(
        id=feedback.id,
        profile_id=feedback.profile_id,
        text=feedback.text,
        created_at=feedback.created_at,
        edited_at=feedback.edited_at,
        helpful=feedback.helpful_at is not None,
        writer_username=writer.username if live else None,
        writer_is_public=live and writer.is_public,
    )


def _feedbackable(session: Session, profile_id: str, writer: User) -> Profile:
    """A profile `writer` may give feedback on: someone else's, submitted,
    and not a suspended account's."""
    profile = session.get(Profile, profile_id)
    owner = session.get(User, profile.owner_id) if profile is not None else None
    if profile is None or profile.status != SUBMITTED or owner.suspended_at is not None:
        raise HTTPException(status_code=404, detail="Profile not found")
    if profile.owner_id == writer.id:
        raise HTTPException(status_code=400, detail="You can't give feedback on your own profile")
    return profile


# ---- the queue ----


@router.get("/feedback/next", response_model=FeedbackQueueRead)
def queue_next(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """The next profile to give feedback on. 404 when there's none left."""
    profile = next_profile(session, current_user, _now())
    if profile is None:
        raise HTTPException(status_code=404, detail="You've given feedback on every profile there is. Thank you!")
    owner = session.get(User, profile.owner_id)
    return FeedbackQueueRead(card=to_card(profile, session), owner_username=owner.username if owner.is_public else None)


@router.post("/feedback/skip", status_code=204)
def skip(
    body: FeedbackSkipCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """Skip a profile: the queue doesn't show it to you again for a week.
    Costs nothing."""
    profile = _feedbackable(session, body.profile_id, current_user)
    row = session.get(FeedbackSkip, (current_user.id, profile.id)) or FeedbackSkip(
        giver_id=current_user.id, profile_id=profile.id
    )
    row.skipped_at = _now()
    session.add(row)
    record_event(session, visit, "feedback_skipped", current_user.id)
    session.commit()
    return Response(status_code=204)


# ---- writing ----


@router.post("/profiles/{profile_id}/feedback", response_model=FeedbackRead, status_code=201)
def give_feedback(
    profile_id: str,
    body: FeedbackCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """Give feedback on someone else's submitted profile: one entry per
    person per profile (409 if you already have; edit it instead)."""
    text = _clean(body.text)
    profile = _feedbackable(session, profile_id, current_user)
    existing = session.exec(
        select(Feedback).where(Feedback.profile_id == profile.id, Feedback.writer_id == current_user.id)
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="You've already given feedback on this profile")
    today = session.exec(
        select(func.count())
        .select_from(Feedback)
        .where(Feedback.writer_id == current_user.id, Feedback.created_at > _now() - timedelta(days=1))
    ).one()
    if today >= DAILY_LIMIT:
        raise HTTPException(status_code=429, detail="That's a lot of feedback for one day. Please come back tomorrow.")

    feedback = Feedback(profile_id=profile.id, writer_id=current_user.id, text=text, source=body.source)
    session.add(feedback)
    record_event(session, visit, "feedback_sent", current_user.id, source=body.source)
    session.commit()
    session.refresh(feedback)
    return feedback_read(session, feedback)


def _own_feedback(session: Session, feedback_id: str, user: User) -> Feedback:
    feedback = session.get(Feedback, feedback_id)
    if feedback is None or feedback.writer_id != user.id or feedback.text is None:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return feedback


@router.patch("/feedback/{feedback_id}", response_model=FeedbackRead)
def edit_feedback(
    feedback_id: str,
    body: FeedbackUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """The writer edits their entry. It shows "edited"; a Helpful mark stays."""
    feedback = _own_feedback(session, feedback_id, current_user)
    text = _clean(body.text)
    if text != feedback.text:
        feedback.text = text
        feedback.edited_at = _now()
        session.add(feedback)
        session.commit()
        session.refresh(feedback)
    return feedback_read(session, feedback)


@router.delete("/feedback/{feedback_id}", status_code=204)
def delete_feedback(
    feedback_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """The writer deletes their entry (and, from step 5, its thread)."""
    feedback = _own_feedback(session, feedback_id, current_user)
    session.delete(feedback)
    session.commit()
    return Response(status_code=204)


# ---- the owner's view ----


@router.get("/profiles/{profile_id}/feedback", response_model=list[FeedbackRead])
def list_profile_feedback(
    profile_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Every entry on one of your submitted profiles, newest first. Feedback
    from suspended accounts isn't shown."""
    profile = session.get(Profile, profile_id)
    if profile is None or profile.owner_id != current_user.id or profile.status != SUBMITTED:
        raise HTTPException(status_code=404, detail="Profile not found")
    entries = session.exec(
        select(Feedback)
        .join(User, col(User.id) == col(Feedback.writer_id))
        .where(Feedback.profile_id == profile.id, col(User.suspended_at).is_(None))
        .order_by(col(Feedback.created_at).desc())
    ).all()
    return [feedback_read(session, feedback) for feedback in entries]


def _feedback_on_my_profile(session: Session, feedback_id: str, user: User) -> Feedback:
    feedback = session.get(Feedback, feedback_id)
    profile = session.get(Profile, feedback.profile_id) if feedback is not None else None
    if profile is None or profile.owner_id != user.id or feedback.text is None:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return feedback


@router.post("/feedback/{feedback_id}/helpful", response_model=FeedbackRead)
def mark_helpful(
    feedback_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """The profile's owner marks feedback helpful: it counts double toward
    the writer's standing, and toward their public helpful count."""
    feedback = _feedback_on_my_profile(session, feedback_id, current_user)
    if feedback.helpful_at is None:
        feedback.helpful_at = _now()
        session.add(feedback)
        record_event(session, visit, "helpful_marked", current_user.id)
        session.commit()
        session.refresh(feedback)
    return feedback_read(session, feedback)


@router.delete("/feedback/{feedback_id}/helpful", response_model=FeedbackRead)
def unmark_helpful(
    feedback_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    feedback = _feedback_on_my_profile(session, feedback_id, current_user)
    if feedback.helpful_at is not None:
        feedback.helpful_at = None
        session.add(feedback)
        session.commit()
        session.refresh(feedback)
    return feedback_read(session, feedback)
