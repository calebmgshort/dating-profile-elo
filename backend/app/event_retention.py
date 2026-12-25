"""Deletes usage events (app.models.Event) older than KEEP_FOR, so the raw
record of what visitors did isn't kept forever. The weekly report and the
Admin overview only look back a few weeks, so nothing they show changes.

Also deletes held guest votes past app.guest_votes.GUEST_VOTES_KEPT_FOR, as a
backstop: the site itself cleans them up as guests vote.

Run monthly by profilelab-event-retention.timer (deploy/systemd):

    python -m app.event_retention
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, col, delete

from app.models import Event

logger = logging.getLogger(__name__)

# About 13 months: a full year back, plus a month so a year-on-year
# comparison still has its whole month.
KEEP_FOR = timedelta(days=395)


def delete_old_events(session: Session, now: datetime) -> int:
    """Delete events from before now - KEEP_FOR, and commit. Returns how many."""
    result = session.exec(delete(Event).where(col(Event.occurred_at) < now - KEEP_FOR))
    session.commit()
    return result.rowcount


def main() -> None:
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    from app.db import engine

    from app.guest_votes import GUEST_VOTES_KEPT_FOR, delete_expired_guests

    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        deleted = delete_old_events(session, now)
        guests = delete_expired_guests(session, now)
        session.commit()
    logger.info("Deleted %d events older than %d days", deleted, KEEP_FOR.days)
    logger.info("Deleted %d guests whose last held vote is over %d days old", guests, GUEST_VOTES_KEPT_FOR.days)


if __name__ == "__main__":
    main()
