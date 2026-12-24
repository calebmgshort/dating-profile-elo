"""Sending email. Which way it goes is set by MAIL_BACKEND:

- "console" (the default): logged, never sent. Nothing leaves the machine
  until a real backend is configured.
- "smtp": sent through SMTP_HOST/SMTP_PORT (STARTTLS), logging in with
  SMTP_USER/SMTP_PASSWORD, from MAIL_FROM (defaults to SMTP_USER).
- "resend": sent through the Resend HTTP API with RESEND_API_KEY, from
  MAIL_FROM (an address on a domain verified with Resend). Used on the
  server, since many hosts block outbound SMTP.

Settings are read from the environment on every send, which backend/.env
fills in for local development (see app.main). Tests replace send_email
with a fake, so they never send anything whatever .env says."""
import logging
import os
import smtplib
from email.message import EmailMessage

import httpx

logger = logging.getLogger(__name__)


def send_email(
    to: str, subject: str, body: str, reply_to: str | None = None, headers: dict[str, str] | None = None
) -> None:
    """Send a plain-text email. headers are extra ones, such as
    List-Unsubscribe (app.user_emails)."""
    backend = os.environ.get("MAIL_BACKEND", "console")
    if backend == "console":
        extra = "".join(f"\n{name}: {value}" for name, value in (headers or {}).items())
        logger.warning("Email not sent (MAIL_BACKEND=console)\nTo: %s\nSubject: %s%s\n\n%s", to, subject, extra, body)
        return
    if backend == "resend":
        _send_resend(to, subject, body, reply_to, headers)
        return
    if backend != "smtp":
        raise ValueError(f"Unknown MAIL_BACKEND: {backend!r}")

    user = os.environ["SMTP_USER"]
    message = EmailMessage()
    message["From"] = os.environ.get("MAIL_FROM", user)
    message["To"] = to
    message["Subject"] = subject
    if reply_to:
        message["Reply-To"] = reply_to
    for name, value in (headers or {}).items():
        message[name] = value
    message.set_content(body)

    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(user, os.environ["SMTP_PASSWORD"])
        smtp.send_message(message)


def _send_resend(
    to: str, subject: str, body: str, reply_to: str | None, headers: dict[str, str] | None = None
) -> None:
    payload = {"from": os.environ["MAIL_FROM"], "to": [to], "subject": subject, "text": body}
    if reply_to:
        payload["reply_to"] = reply_to
    if headers:
        payload["headers"] = headers
    response = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {os.environ['RESEND_API_KEY']}"},
        json=payload,
        timeout=20,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Resend rejected the email ({response.status_code}): {response.text}")
