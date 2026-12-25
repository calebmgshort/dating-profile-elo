"""Emails to users, as opposed to the ones only the admins get
(docs/design/lighter-signup.md, "Emails"). Every one goes through
send_to_user, which ends it with the same footer: where to manage emails,
and a link that turns feedback emails off without logging in."""
import os

import jwt

from app import mailer
from app.auth import ALGORITHM, SECRET_KEY
from app.models import User


def site_url() -> str:
    """The frontend's address, for links in emails."""
    return os.environ.get("SITE_URL", "http://localhost:5173").rstrip("/")


def api_url() -> str:
    """The API's public address, for links a mail provider opens without the
    frontend: on the server, the site's /api (deploy/Caddyfile)."""
    return os.environ.get("API_PUBLIC_URL", f"{site_url()}/api").rstrip("/")


def unsubscribe_token(user_id: str) -> str:
    """For the link in every email to a user. Signed with its own key, so it
    can never be used to log in, and it never expires."""
    return jwt.encode({"unsubscribe": user_id}, SECRET_KEY + ":unsubscribe", algorithm=ALGORITHM)


def user_for_unsubscribe(token: str) -> str | None:
    try:
        return jwt.decode(token, SECRET_KEY + ":unsubscribe", algorithms=[ALGORITHM]).get("unsubscribe")
    except jwt.PyJWTError:
        return None


def unsubscribe_link(user: User) -> str:
    return f"{site_url()}/unsubscribe?token={unsubscribe_token(user.id)}"


def footer(user: User) -> list[str]:
    # "-- " (with the space) is the signature line mail apps recognise.
    return [
        "",
        "-- ",
        f"Profile Lab: {site_url()}",
        f"Manage your emails: {site_url()}/account#emails",
        f"Stop feedback emails: {unsubscribe_link(user)}",
    ]


def send_to_user(user: User, subject: str, lines: list[str], *, list_unsubscribe: bool = False) -> None:
    """Send lines, joined and with the footer, to the user's address. Raises
    if it can't be sent, as mailer.send_email does. list_unsubscribe adds the
    headers mail apps show as their own unsubscribe button (RFC 8058): for
    the feedback emails, the only ones that setting turns off."""
    headers = None
    if list_unsubscribe:
        one_click = f"{api_url()}/notifications/unsubscribe/one-click?token={unsubscribe_token(user.id)}"
        headers = {
            "List-Unsubscribe": f"<{one_click}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        }
    mailer.send_email(user.email, subject, "\n".join([*lines, *footer(user)]), headers=headers)
