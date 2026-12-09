"""Notifications (docs/design/qualitative-feedback.md, "Notifications"):
shown in the app until read, and for new feedback and replies, emailed in
a digest at most once an hour to people who have email notifications on.

The text and link of each notification are worked out when it's read, not
when it's made, so a rename or a deleted account never shows stale names.
Moderation outcomes are emailed straight away by app.moderation, whatever
the email setting, so they're stored as already emailed."""
import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from app import mailer
from app.auth import ALGORITHM, SECRET_KEY
from app.models import (
    EMAILED_KINDS,
    NOTIFY_FEEDBACK,
    NOTIFY_FEEDBACK_EDITED,
    NOTIFY_REPLY,
    NOTIFY_REPORT_DISMISSED,
    NOTIFY_REPORT_WARNED,
    NOTIFY_SUSPENSION,
    NOTIFY_WARNING,
    Feedback,
    FeedbackReply,
    Notification,
    Profile,
    Report,
    User,
)

logger = logging.getLogger(__name__)

# At most one notification email per person per this long.
EMAIL_INTERVAL = timedelta(hours=1)
# How often the server looks for digests that are due.
SWEEP_INTERVAL = timedelta(minutes=5)
# How much of a feedback entry or reply an email quotes.
QUOTE_LENGTH = 300


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def site_url() -> str:
    return os.environ.get("SITE_URL", "http://localhost:5173").rstrip("/")


# ---- making them ----


def notify(
    session: Session,
    user_id: str,
    kind: str,
    *,
    feedback_id: str | None = None,
    reply_id: str | None = None,
    report_id: str | None = None,
    message: str | None = None,
    emailed: bool = False,
) -> None:
    """Add a notification, without committing. An edit to feedback that's
    already waiting unread doesn't add another; it just moves it up."""
    now = datetime.now(timezone.utc)
    if kind == NOTIFY_FEEDBACK_EDITED:
        waiting = session.exec(
            select(Notification).where(
                Notification.user_id == user_id,
                col(Notification.kind).in_([NOTIFY_FEEDBACK, NOTIFY_FEEDBACK_EDITED]),
                Notification.feedback_id == feedback_id,
                col(Notification.read_at).is_(None),
            )
        ).first()
        if waiting is not None:
            waiting.created_at = now
            session.add(waiting)
            return
    session.add(
        Notification(
            user_id=user_id,
            kind=kind,
            feedback_id=feedback_id,
            reply_id=reply_id,
            report_id=report_id,
            message=message,
            emailed_at=now if emailed else None,
        )
    )


def forget_feedback(session: Session, feedback_id: str) -> None:
    """Drop the notifications about a feedback entry (and its replies) that's
    being deleted, without committing."""
    for notification in session.exec(select(Notification).where(Notification.feedback_id == feedback_id)).all():
        session.delete(notification)


# ---- reading them ----


def _name(user: User | None) -> str:
    if user is None or user.deleted_at is not None or not user.username:
        return "A deleted user"
    return user.username


def describe(session: Session, notification: Notification) -> tuple[str, str]:
    """What a notification says, and where it leads in the app."""
    kind = notification.kind
    if kind in (NOTIFY_FEEDBACK, NOTIFY_FEEDBACK_EDITED, NOTIFY_REPLY):
        feedback = session.get(Feedback, notification.feedback_id)
        profile = session.get(Profile, feedback.profile_id)
        link = f"/feedback?thread={feedback.id}"
        if kind == NOTIFY_REPLY:
            reply = session.get(FeedbackReply, notification.reply_id)
            author = _name(session.get(User, reply.author_id) if reply else None)
            mine = profile.owner_id == notification.user_id
            where = f'your profile "{profile.label}"' if mine else "your feedback"
            return f"{author} replied about {where}", link
        writer = _name(session.get(User, feedback.writer_id))
        verb = "gave feedback on" if kind == NOTIFY_FEEDBACK else "edited their feedback on"
        return f'{writer} {verb} your profile "{profile.label}"', link
    if kind == NOTIFY_WARNING:
        return f"An admin has warned your account: {notification.message}", "/account"
    if kind == NOTIFY_SUSPENSION:
        return f"Your account was suspended: {notification.message}", "/contact"
    report = session.get(Report, notification.report_id)
    what = {"profile": "a profile", "user": "a username", "feedback": "feedback", "reply": "a reply"}.get(
        report.target_type if report else "", "something"
    )
    if kind == NOTIFY_REPORT_WARNED:
        return f"We looked at your report about {what} and warned the account.", "/"
    suffix = f" {notification.message}" if notification.message else ""
    return f"We looked at your report about {what} and took no action.{suffix}", "/"


# ---- the hourly email digest ----


def unsubscribe_token(user_id: str) -> str:
    """For the link in every notification email. Signed with its own key, so
    it can never be used to log in, and it never expires."""
    return jwt.encode({"unsubscribe": user_id}, SECRET_KEY + ":unsubscribe", algorithm=ALGORITHM)


def user_for_unsubscribe(token: str) -> str | None:
    try:
        return jwt.decode(token, SECRET_KEY + ":unsubscribe", algorithms=[ALGORITHM]).get("unsubscribe")
    except jwt.PyJWTError:
        return None


def _quote(text: str | None) -> list[str]:
    if not text:
        return []
    short = text if len(text) <= QUOTE_LENGTH else text[: QUOTE_LENGTH - 3] + "..."
    return [f"> {line}" for line in short.splitlines()]


def _digest_lines(session: Session, notification: Notification) -> list[str]:
    text, _ = describe(session, notification)
    if notification.kind == NOTIFY_REPLY:
        reply = session.get(FeedbackReply, notification.reply_id)
        quoted = _quote(reply.text if reply else None)
    else:
        quoted = _quote(session.get(Feedback, notification.feedback_id).text)
    return [f"- {text}", *quoted, ""]


def send_due_emails(session: Session, now: datetime) -> int:
    """Email everyone who has unread, unsent feedback or replies, has email
    notifications on and a confirmed address, and hasn't been emailed in the last EMAIL_INTERVAL:
    one email each, covering all of them. Returns how many were sent."""
    pending = session.exec(
        select(Notification)
        .where(
            col(Notification.kind).in_(EMAILED_KINDS),
            col(Notification.emailed_at).is_(None),
            col(Notification.read_at).is_(None),
        )
        .order_by(col(Notification.created_at))
    ).all()
    by_user: dict[str, list[Notification]] = {}
    for notification in pending:
        by_user.setdefault(notification.user_id, []).append(notification)

    sent = 0
    for user_id, notifications in by_user.items():
        user = session.get(User, user_id)
        if user is None or not user.email or not user.email_notifications or user.suspended_at is not None:
            continue
        # Never email an address nobody has confirmed; theirs wait until
        # they do.
        if user.email_verified_at is None:
            continue
        last = user.last_notification_email_at
        if last is not None and now - _utc(last) < EMAIL_INTERVAL:
            continue
        count = len(notifications)
        body = [
            f"Hi {user.username},",
            "",
            *[line for n in notifications for line in _digest_lines(session, n)],
            f"Read and reply: {site_url()}/feedback",
            "",
            "You get at most one of these emails an hour. To stop them, open this link:",
            f"{site_url()}/unsubscribe?token={unsubscribe_token(user.id)}",
            "or turn them off on your Account page.",
        ]
        subject = (
            "[Profile Ranking] " + describe(session, notifications[0])[0]
            if count == 1
            else f"[Profile Ranking] {count} new things about your feedback"
        )
        try:
            mailer.send_email(user.email, subject, "\n".join(body))
        except Exception:
            logger.exception("Couldn't send notification email to user %s", user_id)
            continue
        for notification in notifications:
            notification.emailed_at = now
            session.add(notification)
        user.last_notification_email_at = now
        session.add(user)
        sent += 1
    session.commit()
    return sent


def send_due_emails_now(engine: Engine) -> None:
    """A background task after something new: the first notification in an
    hour goes out at once, the rest wait for the sweep."""
    with Session(engine) as session:
        send_due_emails(session, datetime.now(timezone.utc))


async def sweep_forever(engine: Engine) -> None:
    """Started with the server (app.main): sends the digests that come due."""
    while True:
        await asyncio.sleep(SWEEP_INTERVAL.total_seconds())
        try:
            await asyncio.to_thread(send_due_emails_now, engine)
        except Exception:
            logger.exception("Notification email sweep failed")
