import logging
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import Engine
from sqlmodel import Session, func, select

from app import mailer
from app.auth import get_current_user_optional
from app.db import get_session
from app.models import Feedback, User
from app.schemas import FeedbackCreate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/feedback", tags=["feedback"])

MIN_MESSAGE_LENGTH = 10
MAX_MESSAGE_LENGTH = 5000

# Per user when logged in, per IP address when not.
RATE_LIMIT = 5
RATE_LIMIT_WINDOW = timedelta(hours=1)


def _valid_email(email: str) -> bool:
    local, at, domain = email.partition("@")
    return bool(local and at and domain) and not any(c.isspace() for c in email)


@router.post("", status_code=204)
def create_feedback(
    body: FeedbackCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    current_user: User | None = Depends(get_current_user_optional),
):
    # Only bots fill in the hidden field. Looking like a success gives them
    # no reason to try again.
    if body.website:
        return Response(status_code=204)

    message = body.message.strip()
    if len(message) < MIN_MESSAGE_LENGTH:
        raise HTTPException(status_code=400, detail=f"Please write at least {MIN_MESSAGE_LENGTH} characters")
    if len(message) > MAX_MESSAGE_LENGTH:
        raise HTTPException(status_code=400, detail=f"Please keep it under {MAX_MESSAGE_LENGTH} characters")

    contact_email = None
    if current_user is None and body.contact_email and body.contact_email.strip():
        contact_email = body.contact_email.strip().lower()
        if not _valid_email(contact_email):
            raise HTTPException(status_code=400, detail="Invalid email address")

    ip = request.client.host if request.client else None
    sender = Feedback.user_id == current_user.id if current_user else Feedback.ip == ip
    recent = session.exec(
        select(func.count())
        .select_from(Feedback)
        .where(sender, Feedback.created_at > datetime.now(timezone.utc) - RATE_LIMIT_WINDOW)
    ).one()
    if recent >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="That's a lot of feedback at once. Please try again later.")

    feedback = Feedback(
        user_id=current_user.id if current_user else None,
        message=message,
        contact_email=contact_email,
        page=(body.page or None) and body.page[:200],
        user_agent=(request.headers.get("user-agent") or "")[:300] or None,
        ip=ip,
    )
    session.add(feedback)
    session.commit()

    # Sent after the response, so a slow or failing mail server never loses
    # the feedback or keeps the sender waiting.
    background_tasks.add_task(
        _email_feedback, session.get_bind(), feedback.id, current_user.email if current_user else None
    )
    return Response(status_code=204)


def _email_feedback(engine: Engine, feedback_id: str, user_email: str | None) -> None:
    to = os.environ.get("FEEDBACK_EMAIL_TO")
    if not to:
        logger.warning("FEEDBACK_EMAIL_TO isn't set; feedback %s not emailed", feedback_id)
        return

    with Session(engine) as session:
        feedback = session.get(Feedback, feedback_id)
        reply_to = user_email or feedback.contact_email
        subject = f"[Profile Ranking] Feedback from {reply_to or 'an anonymous visitor'}"
        body = "\n".join(
            [
                feedback.message,
                "",
                "---",
                f"From: {reply_to or 'anonymous'}" + (f" (user {feedback.user_id})" if feedback.user_id else ""),
                f"Page: {feedback.page or 'unknown'}",
                f"Browser: {feedback.user_agent or 'unknown'}",
                f"Sent: {feedback.created_at:%Y-%m-%d %H:%M} UTC",
                f"Feedback id: {feedback.id}",
            ]
        )
        try:
            mailer.send_email(to, subject, body, reply_to=reply_to)
        except Exception:
            # Kept with emailed_at unset, so it can be found and re-sent.
            logger.exception("Couldn't email feedback %s", feedback_id)
            return
        feedback.emailed_at = datetime.now(timezone.utc)
        session.add(feedback)
        session.commit()
