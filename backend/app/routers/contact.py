import logging
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import Engine
from sqlmodel import Session, func, select

from app import mailer
from app.auth import get_current_user_optional
from app.db import get_session
from app.models import ContactMessage, User
from app.schemas import ContactMessageCreate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/contact", tags=["contact"])

MIN_MESSAGE_LENGTH = 10
MAX_MESSAGE_LENGTH = 5000

# Per user when logged in, per IP address when not.
RATE_LIMIT = 5
RATE_LIMIT_WINDOW = timedelta(hours=1)


def _valid_email(email: str) -> bool:
    local, at, domain = email.partition("@")
    return bool(local and at and domain) and not any(c.isspace() for c in email)


@router.post("", status_code=204)
def create_contact_message(
    body: ContactMessageCreate,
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
    sender = ContactMessage.user_id == current_user.id if current_user else ContactMessage.ip == ip
    recent = session.exec(
        select(func.count())
        .select_from(ContactMessage)
        .where(sender, ContactMessage.created_at > datetime.now(timezone.utc) - RATE_LIMIT_WINDOW)
    ).one()
    if recent >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="That's a lot of messages at once. Please try again later.")

    contact = ContactMessage(
        user_id=current_user.id if current_user else None,
        message=message,
        contact_email=contact_email,
        page=(body.page or None) and body.page[:200],
        user_agent=(request.headers.get("user-agent") or "")[:300] or None,
        # Only kept to rate-limit logged-out senders; logged-in ones are
        # limited by their account instead.
        ip=None if current_user else ip,
    )
    session.add(contact)
    session.commit()

    # Sent after the response, so a slow or failing mail server never loses
    # the message or keeps the sender waiting.
    background_tasks.add_task(_email_contact_message, session.get_bind(), contact.id)
    return Response(status_code=204)


def _email_contact_message(engine: Engine, message_id: str) -> None:
    with Session(engine) as session:
        send_contact_email(session, session.get(ContactMessage, message_id))


def send_contact_email(session: Session, contact: ContactMessage) -> bool:
    """Email a contact message to CONTACT_EMAIL_TO and commit the outcome:
    emailed_at when it went, one more email_attempts when it didn't. Also
    used by the daily retry (app.email_retry). Returns whether it went."""
    to = os.environ.get("CONTACT_EMAIL_TO")
    if not to:
        logger.warning("CONTACT_EMAIL_TO isn't set; contact message %s not emailed", contact.id)
        return False

    user = session.get(User, contact.user_id) if contact.user_id else None
    reply_to = (user.email if user else None) or contact.contact_email
    subject = f"[Profile Lab] Message from {reply_to or 'an anonymous visitor'}"
    body = "\n".join(
        [
            contact.message,
            "",
            "---",
            f"From: {reply_to or 'anonymous'}" + (f" (user {contact.user_id})" if contact.user_id else ""),
            f"Page: {contact.page or 'unknown'}",
            f"Browser: {contact.user_agent or 'unknown'}",
            f"Sent: {contact.created_at:%Y-%m-%d %H:%M} UTC",
            f"Message id: {contact.id}",
        ]
    )
    try:
        mailer.send_email(to, subject, body, reply_to=reply_to)
    except Exception:
        # Kept with emailed_at unset, so the daily retry sends it.
        logger.exception("Couldn't email contact message %s", contact.id)
        contact.email_attempts += 1
        session.add(contact)
        session.commit()
        return False
    contact.emailed_at = datetime.now(timezone.utc)
    session.add(contact)
    session.commit()
    return True
