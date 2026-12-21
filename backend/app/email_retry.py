"""The daily retry of emails to the site's owner that didn't go out: contact
messages (to CONTACT_EMAIL_TO) and report alerts (to ADMIN_EMAILS). Emails
to users are never retried here.

Each is first sent just after it's saved (app.routers.contact,
app.moderation). If that fails, or the server restarts before it's sent,
it stays unsent, and this tries it again once a day for RETRY_FOR. Older
ones are left alone; they're still on the Admin pages, and unsent_counts
puts them on the Admin overview and in the weekly report.

Run daily by profilelab-retry-emails.timer (deploy/systemd):

    python -m app.email_retry
"""
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, col, func, select

from app.models import ContactMessage, Report
from app.moderation import send_report_alert

logger = logging.getLogger(__name__)

# How long after it was saved something is still retried.
RETRY_FOR = timedelta(days=7)
# Left alone this long after it was saved, so the first send (just after
# saving) has finished before a retry could send it twice.
FIRST_SEND_GRACE = timedelta(minutes=10)


@dataclass
class Unsent:
    contact_messages: int = 0
    report_alerts: int = 0

    @property
    def total(self) -> int:
        return self.contact_messages + self.report_alerts


def unsent_counts(session: Session, since: datetime, until: datetime) -> Unsent:
    """Contact messages and report alerts saved in [since, until) that
    still haven't been emailed."""

    def count(model) -> int:
        return session.exec(
            select(func.count())
            .select_from(model)
            .where(
                col(model.emailed_at).is_(None),
                col(model.created_at) >= since,
                col(model.created_at) < until,
            )
        ).one()

    return Unsent(contact_messages=count(ContactMessage), report_alerts=count(Report))


def retry_failed_emails(session: Session, now: datetime) -> tuple[Unsent, Unsent]:
    """Try again to send everything unsent from the last RETRY_FOR. Returns
    (sent now, still unsent)."""
    # Imported here: the router imports app.db, which reads DATABASE_URL, and
    # the command-line jobs that import this module load .env first.
    from app.routers.contact import send_contact_email

    since, until = now - RETRY_FOR, now - FIRST_SEND_GRACE
    sent, failed = Unsent(), Unsent()

    def due(model):
        return session.exec(
            select(model)
            .where(col(model.emailed_at).is_(None), col(model.created_at) >= since, col(model.created_at) < until)
            .order_by(col(model.created_at))
        ).all()

    for contact in due(ContactMessage):
        if send_contact_email(session, contact):
            sent.contact_messages += 1
        else:
            failed.contact_messages += 1
    for report in due(Report):
        if send_report_alert(session, report):
            sent.report_alerts += 1
        else:
            failed.report_alerts += 1
    return sent, failed


def main() -> None:
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    from app.db import engine

    with Session(engine) as session:
        sent, failed = retry_failed_emails(session, datetime.now(timezone.utc))
    logger.info(
        "Retried emails to the admins: sent %d contact messages and %d report alerts;"
        " %d and %d still failing",
        sent.contact_messages,
        sent.report_alerts,
        failed.contact_messages,
        failed.report_alerts,
    )


if __name__ == "__main__":
    main()
