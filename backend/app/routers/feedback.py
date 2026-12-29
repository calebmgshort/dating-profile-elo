"""Feedback on profiles: writing it, the queue (/give-feedback), threads,
the owner's and writer's views and Helpful
(docs/design/qualitative-feedback.md, "Feedback" and "Threads"; which
profile comes next is app.feedback, notifications app.notifications)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlmodel import Session, col, func, select

from app.about_you import get_ready_user
from app.analytics import Visit, get_visit, record_event
from app.auth import get_current_user
from app.db import get_session
from app.feedback import DAILY_LIMIT, MAX_LENGTH, next_profile
from app.models import (
    NOTIFY_FEEDBACK,
    NOTIFY_FEEDBACK_EDITED,
    NOTIFY_REPLY,
    SUBMITTED,
    Feedback,
    FeedbackReply,
    FeedbackSkip,
    Notification,
    Profile,
    User,
)
from app.notifications import forget_feedback, notify, send_due_emails_now
from app.profile_views import to_card
from app.schemas import (
    FeedbackCreate,
    FeedbackQueueRead,
    FeedbackRead,
    FeedbackSkipCreate,
    FeedbackThreadRead,
    FeedbackUpdate,
    ReplyCreate,
    ReplyRead,
)

router = APIRouter(tags=["feedback"])

# Replies per person per day: far beyond honest use.
DAILY_REPLY_LIMIT = 100


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _clean(text: str) -> str:
    text = text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Please write something")
    if len(text) > MAX_LENGTH:
        raise HTTPException(status_code=400, detail=f"Please keep it under {MAX_LENGTH} characters")
    return text


def _live(user: User | None) -> bool:
    return user is not None and user.deleted_at is None


def feedback_read(session: Session, feedback: Feedback) -> FeedbackRead:
    writer = session.get(User, feedback.writer_id)
    return FeedbackRead(
        id=feedback.id,
        profile_id=feedback.profile_id,
        text=feedback.text,
        created_at=feedback.created_at,
        edited_at=feedback.edited_at,
        helpful=feedback.helpful_at is not None,
        writer_username=writer.username if _live(writer) else None,
        writer_is_public=_live(writer) and writer.is_public,
    )


def _replies(session: Session, feedback: Feedback, viewer: User) -> list[ReplyRead]:
    """The thread, oldest first, leaving out replies by suspended accounts."""
    rows = session.exec(
        select(FeedbackReply, User)
        .join(User, col(User.id) == col(FeedbackReply.author_id))
        .where(FeedbackReply.feedback_id == feedback.id, col(User.suspended_at).is_(None))
        .order_by(col(FeedbackReply.created_at))
    ).all()
    return [
        ReplyRead(
            id=reply.id,
            text=reply.text,
            created_at=reply.created_at,
            author_username=author.username if _live(author) else None,
            author_is_public=_live(author) and author.is_public,
            mine=reply.author_id == viewer.id,
        )
        for reply, author in rows
    ]


def thread_read(session: Session, feedback: Feedback, viewer: User) -> FeedbackThreadRead:
    profile = session.get(Profile, feedback.profile_id)
    owner = session.get(User, profile.owner_id)
    is_owner = profile.owner_id == viewer.id
    replies = _replies(session, feedback, viewer)
    times = [feedback.created_at, feedback.edited_at, *(r.created_at for r in replies)]
    unread = session.exec(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.user_id == viewer.id,
            Notification.feedback_id == feedback.id,
            col(Notification.read_at).is_(None),
        )
    ).one()
    return FeedbackThreadRead(
        entry=feedback_read(session, feedback),
        replies=replies,
        role="owner" if is_owner else "writer",
        card=to_card(profile, session),
        profile_label=profile.label if is_owner else None,
        owner_username=owner.username if not is_owner and _live(owner) else None,
        owner_is_public=not is_owner and _live(owner) and owner.is_public,
        last_activity=max(_utc(t) for t in times if t is not None),
        unread=unread > 0,
    )


def _sorted_threads(threads: list[FeedbackThreadRead]) -> list[FeedbackThreadRead]:
    return sorted(threads, key=lambda t: t.last_activity, reverse=True)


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
    return FeedbackQueueRead(card=to_card(profile, session), owner_username=owner.username, owner_is_public=owner.is_public)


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


@router.delete("/feedback/skip/{profile_id}", status_code=204)
def unskip(
    profile_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Take back a skip (the Undo after skipping): the queue can show the
    profile again. Fine to call for one that isn't skipped."""
    row = session.get(FeedbackSkip, (current_user.id, profile_id))
    if row is not None:
        session.delete(row)
        session.commit()
    return Response(status_code=204)


# ---- writing ----


@router.post("/profiles/{profile_id}/feedback", response_model=FeedbackRead, status_code=201)
def give_feedback(
    profile_id: str,
    body: FeedbackCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_ready_user),
    visit: Visit = Depends(get_visit),
):
    """Give feedback on someone else's submitted profile: one entry per
    person per profile (409 if you already have; edit it instead). The owner
    is notified in the app at once, and by email once it's
    FEEDBACK_EMAIL_DELAY old (app.notifications), so the writer can take it
    back (delete it) before then."""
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
    session.flush()
    notify(session, profile.owner_id, NOTIFY_FEEDBACK, feedback_id=feedback.id)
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
    """The writer edits their entry. It shows "edited"; a Helpful mark stays.
    The owner is told in the app (not by email)."""
    feedback = _own_feedback(session, feedback_id, current_user)
    text = _clean(body.text)
    if text != feedback.text:
        feedback.text = text
        feedback.edited_at = _now()
        session.add(feedback)
        profile = session.get(Profile, feedback.profile_id)
        notify(session, profile.owner_id, NOTIFY_FEEDBACK_EDITED, feedback_id=feedback.id)
        session.commit()
        session.refresh(feedback)
    return feedback_read(session, feedback)


@router.delete("/feedback/{feedback_id}", status_code=204)
def delete_feedback(
    feedback_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """The writer deletes their entry, and its thread with it."""
    feedback = _own_feedback(session, feedback_id, current_user)
    forget_feedback(session, feedback.id)
    for reply in session.exec(select(FeedbackReply).where(FeedbackReply.feedback_id == feedback.id)).all():
        session.delete(reply)
    session.flush()
    session.delete(feedback)
    session.commit()
    return Response(status_code=204)


# ---- reading ----


@router.get("/profiles/{profile_id}/feedback", response_model=list[FeedbackThreadRead])
def list_profile_feedback(
    profile_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Every entry on one of your submitted profiles, with its thread, newest
    activity first. Feedback from suspended accounts isn't shown."""
    profile = session.get(Profile, profile_id)
    if profile is None or profile.owner_id != current_user.id or profile.status != SUBMITTED:
        raise HTTPException(status_code=404, detail="Profile not found")
    return _sorted_threads([thread_read(session, f, current_user) for f in _received(session, current_user, profile.id)])


def _received(session: Session, user: User, profile_id: str | None = None) -> list[Feedback]:
    statement = (
        select(Feedback)
        .join(Profile, col(Profile.id) == col(Feedback.profile_id))
        .join(User, col(User.id) == col(Feedback.writer_id))
        .where(Profile.owner_id == user.id, Profile.status == SUBMITTED, col(User.suspended_at).is_(None))
    )
    if profile_id is not None:
        statement = statement.where(Profile.id == profile_id)
    return list(session.exec(statement).all())


@router.get("/feedback/received", response_model=list[FeedbackThreadRead])
def list_received(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    """Feedback on all of your submitted profiles, newest activity first."""
    return _sorted_threads([thread_read(session, f, current_user) for f in _received(session, current_user)])


@router.get("/feedback/mine", response_model=list[FeedbackRead])
def my_feedback_on(
    profile_ids: list[str] = Query(default=[], max_length=10),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Your own feedback, if any, on each of these profiles: for the voting
    page's "Give feedback" / "Edit your feedback" links. Says nothing about
    anyone else's feedback, so voting stays about the card."""
    if not profile_ids:
        return []
    rows = session.exec(
        select(Feedback).where(
            Feedback.writer_id == current_user.id,
            col(Feedback.profile_id).in_(profile_ids),
            col(Feedback.text).is_not(None),
        )
    ).all()
    return [feedback_read(session, feedback) for feedback in rows]


@router.get("/feedback/given", response_model=list[FeedbackThreadRead])
def list_given(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    """Feedback you've written, newest activity first. Entries on profiles
    that are gone, or whose owner is suspended, aren't shown."""
    rows = session.exec(
        select(Feedback)
        .join(Profile, col(Profile.id) == col(Feedback.profile_id))
        .join(User, col(User.id) == col(Profile.owner_id))
        .where(
            Feedback.writer_id == current_user.id,
            col(Feedback.text).is_not(None),
            Profile.status == SUBMITTED,
            col(User.suspended_at).is_(None),
        )
    ).all()
    return _sorted_threads([thread_read(session, f, current_user) for f in rows])


# ---- threads ----


def _thread_for(session: Session, feedback_id: str, user: User) -> tuple[Feedback, str]:
    """A live feedback entry `user` is one of the two people on, and the
    other person's id. The other person mustn't be suspended or gone."""
    feedback = session.get(Feedback, feedback_id)
    profile = session.get(Profile, feedback.profile_id) if feedback is not None else None
    if profile is None or feedback.text is None or profile.status != SUBMITTED:
        raise HTTPException(status_code=404, detail="Feedback not found")
    if user.id not in (profile.owner_id, feedback.writer_id):
        raise HTTPException(status_code=404, detail="Feedback not found")
    other_id = feedback.writer_id if user.id == profile.owner_id else profile.owner_id
    other = session.get(User, other_id)
    if not _live(other) or other.suspended_at is not None:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return feedback, other_id


@router.post("/feedback/{feedback_id}/replies", response_model=FeedbackThreadRead, status_code=201)
def reply(
    feedback_id: str,
    body: ReplyCreate,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_ready_user),
    visit: Visit = Depends(get_visit),
):
    """Reply in a feedback entry's thread: only its owner and its writer can.
    The other person is notified."""
    text = _clean(body.text)
    feedback, other_id = _thread_for(session, feedback_id, current_user)
    today = session.exec(
        select(func.count())
        .select_from(FeedbackReply)
        .where(FeedbackReply.author_id == current_user.id, FeedbackReply.created_at > _now() - timedelta(days=1))
    ).one()
    if today >= DAILY_REPLY_LIMIT:
        raise HTTPException(status_code=429, detail="That's a lot of replies for one day. Please come back tomorrow.")
    new = FeedbackReply(feedback_id=feedback.id, author_id=current_user.id, text=text)
    session.add(new)
    session.flush()
    notify(session, other_id, NOTIFY_REPLY, feedback_id=feedback.id, reply_id=new.id)
    record_event(session, visit, "reply_sent", current_user.id)
    session.commit()
    background_tasks.add_task(send_due_emails_now, session.get_bind())
    return thread_read(session, feedback, current_user)


@router.delete("/replies/{reply_id}", status_code=204)
def delete_reply(
    reply_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Replies can't be edited, but each person can delete their own."""
    row = session.get(FeedbackReply, reply_id)
    if row is None or row.author_id != current_user.id or row.text is None:
        raise HTTPException(status_code=404, detail="Reply not found")
    for notification in session.exec(select(Notification).where(Notification.reply_id == row.id)).all():
        session.delete(notification)
    session.flush()
    session.delete(row)
    session.commit()
    return Response(status_code=204)


# ---- Helpful ----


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
