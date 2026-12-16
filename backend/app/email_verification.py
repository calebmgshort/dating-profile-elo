"""Confirming that a user owns their email address.

Signup emails a link to /verify-email?token=…; opening it sets
User.email_verified_at. Until then the account can prepare profiles, but
get_verified_user turns away voting and the things that reach other people
(submitting a profile, giving feedback, replying), so every vote and every
word comes from someone with a real address. No notification emails are
sent to the address either (app.notifications).

The token is signed with its own key, so it can't be used to log in, and
names the address it was sent to, so it stops working if the address ever
changes. The link's host is SITE_URL.

For local development, AUTO_VERIFY_EMAILS=on confirms every account as it
signs up or logs in, with no email. It only works while SITE_URL is on
localhost, so a server that copies the setting by mistake ignores it."""
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import jwt
from fastapi import Depends, HTTPException
from sqlalchemy import Engine
from sqlmodel import Session

from app import mailer
from app.auth import ALGORITHM, SECRET_KEY, get_current_user
from app.models import User
from app.moderation import site_url

logger = logging.getLogger(__name__)

SUBJECT = "[Profile Lab] Confirm your email address"
# How long a link works. A new one can be sent from the site at any time.
TOKEN_TTL = timedelta(days=2)
# The least time between two verification emails to the same account.
RESEND_INTERVAL = timedelta(minutes=1)

_KEY = SECRET_KEY + ":verify-email"


class InvalidToken(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def is_verified(user: User) -> bool:
    return user.email_verified_at is not None


_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def auto_verify_enabled() -> bool:
    """AUTO_VERIFY_EMAILS=on, and SITE_URL is on this machine."""
    if os.environ.get("AUTO_VERIFY_EMAILS", "off") != "on":
        return False
    if urlparse(site_url()).hostname not in _LOCAL_HOSTS:
        logger.warning("Ignoring AUTO_VERIFY_EMAILS=on: SITE_URL %s isn't localhost", site_url())
        return False
    return True


def auto_verify(user: User, now: datetime) -> bool:
    """Confirm the account without an email if auto_verify_enabled;
    whether it did. The caller adds and commits."""
    if is_verified(user) or not auto_verify_enabled():
        return False
    user.email_verified_at = now
    return True


def verification_token(user: User) -> str:
    payload = {"verify": user.id, "email": user.email, "exp": time.time() + TOKEN_TTL.total_seconds()}
    return jwt.encode(payload, _KEY, algorithm=ALGORITHM)


def user_for_token(session: Session, token: str) -> User:
    """The account a link confirms, or InvalidToken saying why not."""
    try:
        payload = jwt.decode(token, _KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise InvalidToken("That link has expired. Log in and send yourself a new one.")
    except jwt.PyJWTError:
        raise InvalidToken("That link doesn't work. Log in and send yourself a new one.")
    user = session.get(User, payload.get("verify"))
    if user is None or user.deleted_at is not None or user.email != payload.get("email"):
        raise InvalidToken("That link doesn't work. Log in and send yourself a new one.")
    return user


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def can_resend(user: User, now: datetime) -> bool:
    last = user.verification_email_sent_at
    return last is None or now - _utc(last) >= RESEND_INTERVAL


def send_verification_email(session: Session, user: User, now: datetime) -> None:
    """Email the link and note when; raises if the email can't be sent.
    The caller commits."""
    link = f"{site_url()}/verify-email?token={verification_token(user)}"
    body = "\n".join([
        f"Hi {user.username},",
        "",
        "Open this link to confirm your email address:",
        link,
        "",
        f"It works for {TOKEN_TTL.days} days. If you didn't sign up for Profile Lab, ignore this email.",
    ])
    mailer.send_email(user.email, SUBJECT, body)
    user.verification_email_sent_at = now
    session.add(user)


def send_verification_email_now(engine: Engine, user_id: str) -> None:
    """For signup, after the response: a slow or failing mail server
    doesn't hold up or fail the signup, and they can resend from the site."""
    with Session(engine) as session:
        user = session.get(User, user_id)
        if user is None or is_verified(user):
            return
        try:
            send_verification_email(session, user, datetime.now(timezone.utc))
        except Exception:
            logger.exception("Couldn't send verification email to user %s", user_id)
            return
        session.commit()


def get_verified_user(current_user: User = Depends(get_current_user)) -> User:
    """Like get_current_user, for the things that need a confirmed email."""
    if not is_verified(current_user):
        raise HTTPException(
            status_code=403,
            detail=f"Confirm your email address first: open the link we sent to {current_user.email}.",
        )
    return current_user
