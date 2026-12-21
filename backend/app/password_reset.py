"""Setting a new password by email, for people who forgot theirs
(docs/design/password-reset.md).

/forgot-password asks for the address and emails a link to
/reset-password?token=…, where they choose a new password and are logged in.
Changing the password, this way or on /account, logs out every other
session (app.auth) and emails a note saying so.

The token is signed with its own key, so it can't be used to log in or to
confirm an email, and carries a fingerprint of the password it resets, so
it works once: setting a password, by any route, stops it and every link
sent before it. Like the verification token, it names the address it was
sent to and stops working if that changes.

Asking for a link answers the same way, in the same time, whether or not
the address has an account: the email is looked up and sent after the
response."""
import hashlib
import hmac
import logging
import time
from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import Engine
from sqlmodel import Session, select

from app import mailer
from app.analytics import Visit, record_event
from app.auth import ALGORITHM, SECRET_KEY
from app.models import User
from app.moderation import site_url

logger = logging.getLogger(__name__)

SUBJECT = "[Profile Lab] Reset your password"
CHANGED_SUBJECT = "[Profile Lab] Your password was changed"
# How long a link works. A new one can be asked for at any time.
TOKEN_TTL = timedelta(hours=1)
# The least time between two reset emails to the same account. Asking
# sooner sends nothing, silently.
RESEND_INTERVAL = timedelta(minutes=1)

# Requests per IP address per window, kept in memory like the events
# router's: enough for anyone who mistyped, not for mailing every address
# someone can guess. Resets when the server restarts.
RATE_LIMIT = 10
RATE_LIMIT_WINDOW_SECONDS = 60 * 60
_windows: dict[str, tuple[float, int]] = {}

_KEY = SECRET_KEY + ":reset-password"


class InvalidResetToken(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def over_rate_limit(ip: str) -> bool:
    """Count one request from ip; whether it is over the limit."""
    now = time.monotonic()
    if len(_windows) > 10_000:  # forget finished windows now and then
        for key, (start, _) in list(_windows.items()):
            if now - start >= RATE_LIMIT_WINDOW_SECONDS:
                del _windows[key]
    start, used = _windows.get(ip, (now, 0))
    if now - start >= RATE_LIMIT_WINDOW_SECONDS:
        start, used = now, 0
    if used >= RATE_LIMIT:
        return True
    _windows[ip] = (start, used + 1)
    return False


def _fingerprint(password_hash: str | None) -> str:
    """Changes whenever the password does, and gives nothing away about the
    hash to whoever reads the token."""
    digest = hmac.new(_KEY.encode(), (password_hash or "").encode(), hashlib.sha256)
    return digest.hexdigest()[:16]


def reset_token(user: User) -> str:
    payload = {
        "reset": user.id,
        "email": user.email,
        "pw": _fingerprint(user.password_hash),
        "exp": time.time() + TOKEN_TTL.total_seconds(),
    }
    return jwt.encode(payload, _KEY, algorithm=ALGORITHM)


def user_for_reset_token(session: Session, token: str) -> User:
    """The account a link resets, or InvalidResetToken saying why not."""
    try:
        payload = jwt.decode(token, _KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise InvalidResetToken("That link has expired. Send yourself a new one.")
    except jwt.PyJWTError:
        raise _doesnt_work()
    user = session.get(User, payload.get("reset"))
    if (
        user is None
        or user.deleted_at is not None
        or user.suspended_at is not None
        or user.email != payload.get("email")
        or not hmac.compare_digest(_fingerprint(user.password_hash), str(payload.get("pw")))
    ):
        raise _doesnt_work()
    return user


def _doesnt_work() -> InvalidResetToken:
    return InvalidResetToken("That link doesn't work. It may have been used already. Send yourself a new one.")


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _can_send(user: User, now: datetime) -> bool:
    last = user.password_reset_email_sent_at
    return last is None or now - _utc(last) >= RESEND_INTERVAL


def send_reset_email_now(engine: Engine, email: str, visit: Visit) -> None:
    """For /auth/forgot-password, after the response: email a link to the
    account with this (normalized) address, if there is one that may have
    one. A failure is logged; they can ask again."""
    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == email)).first()
        now = datetime.now(timezone.utc)
        if user is None or user.deleted_at is not None or user.suspended_at is not None:
            return
        if not _can_send(user, now):
            return
        link = f"{site_url()}/reset-password?token={reset_token(user)}"
        body = "\n".join([
            f"Hi {user.username},",
            "",
            "Someone (hopefully you) asked to reset the password for your Profile Lab account.",
            "Open this link to choose a new one:",
            link,
            "",
            f"It works for {_hours(TOKEN_TTL)}, once. If you didn't ask for this, ignore this email:",
            "your password hasn't changed.",
        ])
        try:
            mailer.send_email(user.email, SUBJECT, body)
        except Exception:
            logger.exception("Couldn't send password reset email to user %s", user.id)
            return
        user.password_reset_email_sent_at = now
        session.add(user)
        record_event(session, visit, "password_reset_requested", user.id)
        session.commit()


def _hours(span: timedelta) -> str:
    hours = int(span.total_seconds() // 3600)
    return "1 hour" if hours == 1 else f"{hours} hours"


def send_password_changed_email_now(engine: Engine, user_id: str) -> None:
    """After a reset or a change on /account. Sent whatever their
    notification setting: it's about the account's safety. A failure is
    logged."""
    with Session(engine) as session:
        user = session.get(User, user_id)
        if user is None or user.email is None:
            return
        body = "\n".join([
            f"Hi {user.username},",
            "",
            "The password for your Profile Lab account was just changed, and every other device was logged out.",
            "",
            "If that was you, there's nothing to do. If it wasn't, reset it now at",
            f"{site_url()}/forgot-password",
            f"and then tell us through {site_url()}/contact.",
        ])
        try:
            mailer.send_email(user.email, CHANGED_SUBJECT, body)
        except Exception:
            logger.exception("Couldn't send password changed email to user %s", user_id)
