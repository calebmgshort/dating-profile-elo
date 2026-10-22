"""Sending email. Which way it goes is set by MAIL_BACKEND:

- "console" (the default): logged, never sent. Nothing leaves the machine
  until a real backend is configured.
- "smtp": sent through SMTP_HOST/SMTP_PORT (STARTTLS), logging in with
  SMTP_USER/SMTP_PASSWORD, from MAIL_FROM (defaults to SMTP_USER).

Settings are read from the environment on every send, which backend/.env
fills in for local development (see app.main). Tests replace send_email
with a fake, so they never send anything whatever .env says."""
import logging
import os
import smtplib
from email.message import EmailMessage

logger = logging.getLogger(__name__)


def send_email(to: str, subject: str, body: str, reply_to: str | None = None) -> None:
    backend = os.environ.get("MAIL_BACKEND", "console")
    if backend == "console":
        logger.warning("Email not sent (MAIL_BACKEND=console)\nTo: %s\nSubject: %s\n\n%s", to, subject, body)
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
    message.set_content(body)

    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(user, os.environ["SMTP_PASSWORD"])
        smtp.send_message(message)
