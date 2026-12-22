"""Noticing crashes: every request that fails with a 500 is recorded as a
ServerError (record_server_error, called from the handler in app.main), so
the admins hear about it without reading the server log.

- A daily summary email goes to ADMIN_EMAILS when there are new ones
  (email_new_errors). If it can't be sent, the next day's includes them.
- The Admin overview and the weekly report show recent ones (recent_errors).
- Records older than KEEP_FOR are deleted, like the server log.

Run daily by profilelab-server-errors.timer (deploy/systemd):

    python -m app.server_errors
"""
import logging
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, col, delete, func, select

from app.models import ServerError
from app.moderation import send_to_admins

logger = logging.getLogger(__name__)

# The same as the server log (deploy/journald), as the privacy policy says.
KEEP_FOR = timedelta(days=30)
# How much of an error's message is kept.
MESSAGE_LENGTH = 300
PACIFIC = ZoneInfo("America/Los_Angeles")


def describe(exc: BaseException) -> str:
    message = str(exc).strip().replace("\n", " ")
    text = f"{type(exc).__name__}: {message}" if message else type(exc).__name__
    return text[:MESSAGE_LENGTH]


def record_server_error(session: Session, method: str, path: str, exc: BaseException) -> None:
    """Save one crash. Never raises: it runs while a request is already
    failing, and the database may be the reason."""
    try:
        session.add(ServerError(method=method, path=path[:200], error=describe(exc)))
        session.commit()
    except Exception:
        logger.exception("Couldn't record a server error")


def _utc(moment: datetime) -> datetime:
    # SQLite gives back datetimes without a time zone; they're all UTC.
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


@dataclass
class ErrorGroup:
    """The crashes of one kind: the same request and error."""

    method: str
    path: str
    error: str
    count: int
    last_at: datetime


def group_errors(errors: list[ServerError]) -> list[ErrorGroup]:
    """Most frequent first."""
    counts = Counter((e.method, e.path, e.error) for e in errors)
    last: dict[tuple[str, str, str], datetime] = {}
    for e in errors:
        key = (e.method, e.path, e.error)
        last[key] = max(last.get(key, _utc(e.occurred_at)), _utc(e.occurred_at))
    return [
        ErrorGroup(method, path, error, count, last[(method, path, error)])
        for (method, path, error), count in counts.most_common()
    ]


def errors_between(session: Session, since: datetime, until: datetime) -> list[ServerError]:
    return list(
        session.exec(
            select(ServerError)
            .where(col(ServerError.occurred_at) >= since, col(ServerError.occurred_at) < until)
            .order_by(col(ServerError.occurred_at))
        ).all()
    )


def count_between(session: Session, since: datetime, until: datetime) -> int:
    return session.exec(
        select(func.count())
        .select_from(ServerError)
        .where(col(ServerError.occurred_at) >= since, col(ServerError.occurred_at) < until)
    ).one()


def format_group(group: ErrorGroup) -> str:
    times = "once" if group.count == 1 else f"{group.count} times"
    return (
        f"{group.method} {group.path}: {group.error} ({times},"
        f" last {group.last_at.astimezone(PACIFIC):%a %b %d %H:%M} Pacific)"
    )


def summary_email(groups: list[ErrorGroup], total: int) -> tuple[str, str]:
    subject = f"[Profile Lab] {total} server error{'' if total == 1 else 's'}"
    lines = [
        f"The site failed {total} request{'' if total == 1 else 's'} with a server error since the last summary.",
        "",
        *[f"- {format_group(group)}" for group in groups],
        "",
        "The full tracebacks are in the server log for 30 days:",
        "  journalctl -u profilelab --since yesterday | grep -A30 Traceback",
        "They're also on the Admin overview.",
    ]
    return subject, "\n".join(lines)


def email_new_errors(session: Session, now: datetime) -> int:
    """Email the admins one summary of the errors no summary has reached yet,
    and commit. Returns how many it covered; 0 when there were none or it
    couldn't be sent (they wait for the next run)."""
    new = list(
        session.exec(
            select(ServerError).where(col(ServerError.emailed_at).is_(None)).order_by(col(ServerError.occurred_at))
        ).all()
    )
    if not new:
        return 0
    subject, body = summary_email(group_errors(new), len(new))
    if not send_to_admins(subject, body):
        return 0
    for error in new:
        error.emailed_at = now
        session.add(error)
    session.commit()
    return len(new)


def delete_old_errors(session: Session, now: datetime) -> int:
    """Delete errors from before now - KEEP_FOR, and commit. Returns how many."""
    result = session.exec(delete(ServerError).where(col(ServerError.occurred_at) < now - KEEP_FOR))
    session.commit()
    return result.rowcount


def main() -> None:
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    from app.db import engine

    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        emailed = email_new_errors(session, now)
        unsent = session.exec(
            select(func.count()).select_from(ServerError).where(col(ServerError.emailed_at).is_(None))
        ).one()
        deleted = delete_old_errors(session, now)
    logger.info(
        "Server errors: emailed a summary of %d; %d not emailed; deleted %d older than %d days",
        emailed,
        unsent,
        deleted,
        KEEP_FOR.days,
    )


if __name__ == "__main__":
    main()
