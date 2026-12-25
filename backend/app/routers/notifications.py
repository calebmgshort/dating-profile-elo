"""Notifications in the app, and unsubscribing from the emails
(app.notifications)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import or_
from sqlmodel import Session, col, func, select

from app.analytics import Visit, get_visit, record_event
from app.auth import get_current_user
from app.db import get_session
from app.models import EMAILED_KINDS, NOTIFY_FEEDBACK_EDITED, Notification, User
from app.notifications import describe
from app.schemas import NotificationRead, NotificationsMarkRead, NotificationsRead, UnsubscribeRequest
from app.user_emails import user_for_unsubscribe

router = APIRouter(prefix="/notifications", tags=["notifications"])

# How many the bell shows, newest first.
SHOWN = 30
# The kinds that count toward the badge on the Feedback nav link.
FEEDBACK_KINDS = (*EMAILED_KINDS, NOTIFY_FEEDBACK_EDITED)


def _unread(session: Session, user: User, *where) -> int:
    return session.exec(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, col(Notification.read_at).is_(None), *where)
    ).one()


@router.get("", response_model=NotificationsRead)
def list_notifications(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    rows = session.exec(
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(col(Notification.created_at).desc())
        .limit(SHOWN)
    ).all()
    notifications = []
    for row in rows:
        text, link = describe(session, row)
        notifications.append(
            NotificationRead(
                id=row.id, kind=row.kind, text=text, link=link, created_at=row.created_at, read=row.read_at is not None
            )
        )
    return NotificationsRead(
        notifications=notifications,
        unread=_unread(session, current_user),
        unread_feedback=_unread(session, current_user, col(Notification.kind).in_(FEEDBACK_KINDS)),
    )


@router.post("/read", status_code=204)
def mark_read(
    body: NotificationsMarkRead,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Mark notifications read: the given ones, every one about the given
    feedback entries (when their threads are on screen), or all. Read ones
    aren't emailed."""
    conditions = []
    if body.ids:
        conditions.append(col(Notification.id).in_(body.ids))
    if body.feedback_ids:
        conditions.append(col(Notification.feedback_id).in_(body.feedback_ids))
    if not body.all and not conditions:
        return
    statement = select(Notification).where(Notification.user_id == current_user.id, col(Notification.read_at).is_(None))
    if not body.all:
        statement = statement.where(or_(*conditions))
    now = datetime.now(timezone.utc)
    for row in session.exec(statement).all():
        row.read_at = now
        session.add(row)
    session.commit()


@router.post("/unsubscribe")
def unsubscribe(
    body: UnsubscribeRequest,
    session: Session = Depends(get_session),
    visit: Visit = Depends(get_visit),
):
    """The link in the footer of every email to a user (app.user_emails):
    turns feedback emails off without logging in. They can be turned back
    on from /account."""
    user = _unsubscribe(session, visit, body.token, "unsubscribe")
    return {"username": user.username}


@router.post("/unsubscribe/one-click", status_code=204)
def unsubscribe_one_click(
    token: str,
    session: Session = Depends(get_session),
    visit: Visit = Depends(get_visit),
):
    """The List-Unsubscribe header on feedback emails (RFC 8058): the mail
    app posts here itself, with the token in the address and a form body
    that says nothing more, so the body isn't read."""
    _unsubscribe(session, visit, token, "list_unsubscribe")
    return Response(status_code=204)


def _unsubscribe(session: Session, visit: Visit, token: str, via: str) -> User:
    user_id = user_for_unsubscribe(token)
    user = session.get(User, user_id) if user_id else None
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=400, detail="That link doesn't work. Turn emails off on your Account page instead.")
    if user.email_notifications:
        record_event(session, visit, "email_notifications_changed", user.id, on=False, via=via)
    user.email_notifications = False
    session.add(user)
    session.commit()
    return user
