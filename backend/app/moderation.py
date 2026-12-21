"""Who the admins are, what suspension takes out of sight, and the emails
about reports (docs/design/qualitative-feedback.md, section 6)."""
import logging
import os
from datetime import datetime, timezone

from sqlalchemy import Engine
from sqlmodel import Session, select

from app import mailer
from app.models import Feedback, FeedbackReply, Profile, Report, User

logger = logging.getLogger(__name__)


def admin_emails() -> list[str]:
    """ADMIN_EMAILS, comma-separated, lowercased: these accounts are admins
    and get an email for every report."""
    return [email.strip().lower() for email in os.environ.get("ADMIN_EMAILS", "").split(",") if email.strip()]


def is_admin(user: User | None) -> bool:
    return user is not None and user.email is not None and user.email in admin_emails()


def site_url() -> str:
    """The frontend's address, for links in emails."""
    return os.environ.get("SITE_URL", "http://localhost:5173").rstrip("/")


def suspended_user_ids(session: Session) -> set[str]:
    return set(session.exec(select(User.id).where(User.suspended_at.is_not(None))).all())


def profile_shown(profile: Profile, owner: User) -> bool:
    """Whether a profile may be shown to people other than its owner and the
    admins, as far as moderation goes: not once its owner is suspended."""
    return owner.suspended_at is None


# ---- emails ----


def _send_to_admins(subject: str, body: str) -> bool:
    """Whether it reached at least one admin."""
    to = admin_emails()
    if not to:
        logger.warning("ADMIN_EMAILS isn't set; not sent: %s", subject)
        return False
    return any([_send(address, subject, body) for address in to])


def _username(user: User | None) -> str:
    if user is None:
        return "a deleted account"
    return user.username or "a deleted account"


def describe_target(session: Session, report: Report) -> list[str]:
    """What the admins need to judge a report without opening the site."""
    owner = session.get(User, report.target_user_id)
    if report.target_type == "profile":
        profile = session.get(Profile, report.target_id)
        lines = [f"A profile by {_username(owner)} (profile {profile.id})"]
        details = [f"{profile.display_name}, {profile.age}" if profile.age else profile.display_name, profile.city]
        lines.append("Card: " + " · ".join(d for d in details if d))
        if profile.bio:
            lines.append(f"Bio: {profile.bio}")
        return lines
    if report.target_type == "feedback":
        feedback = session.get(Feedback, report.target_id)
        profile_owner = session.get(User, session.get(Profile, feedback.profile_id).owner_id)
        return [
            f"Feedback by {_username(owner)} on a profile of {_username(profile_owner)}'s (feedback {feedback.id})",
            f"It says: {feedback.text if feedback.text is not None else '(removed)'}",
        ]
    if report.target_type == "reply":
        reply = session.get(FeedbackReply, report.target_id)
        return [
            f"A reply by {_username(owner)} in a feedback thread (reply {reply.id})",
            f"It says: {reply.text if reply.text is not None else '(removed)'}",
        ]
    return [f"The username {_username(owner)} (user {report.target_user_id})"]


def email_report(engine: Engine, report_id: str) -> None:
    """Sent after the response (a background task), so a slow mail server
    never keeps the reporter waiting."""
    with Session(engine) as session:
        send_report_alert(session, session.get(Report, report_id))


def send_report_alert(session: Session, report: Report) -> bool:
    """Email a new report to every admin and commit the outcome: emailed_at
    once it reached at least one of them, one more email_attempts when it
    reached none. Also used by the daily retry (app.email_retry), which
    sends it to every admin again. Returns whether it reached anyone."""
    reporter = session.get(User, report.reporter_id) if report.reporter_id else None
    preview = " ".join(report.text.split())
    if len(preview) > 60:
        preview = preview[:57] + "..."
    body = "\n".join(
        [
            report.text,
            "",
            "---",
            "Reported: " + describe_target(session, report)[0],
            *describe_target(session, report)[1:],
            f"Reported by: {_username(reporter)}",
            f"Sent: {report.created_at:%Y-%m-%d %H:%M} UTC",
            f"Review it: {site_url()}/admin/reports",
        ]
    )
    if not _send_to_admins(f"[Profile Lab] Report: {preview}", body):
        report.email_attempts += 1
        session.add(report)
        session.commit()
        return False
    report.emailed_at = datetime.now(timezone.utc)
    session.add(report)
    session.commit()
    return True


def _send(to: str, subject: str, body: str) -> bool:
    try:
        mailer.send_email(to, subject, body)
    except Exception:
        logger.exception("Couldn't email %s: %s", to, subject)
        return False
    return True


def _moderator_message(message: str) -> list[str]:
    return ["", "From the moderators:", "", message] if message else []


def email_suspended(engine: Engine, user_id: str, report_id: str, message: str) -> None:
    """Tell someone their account was suspended, over what, and the admin's
    message. Sent after the response, like the admins' emails."""
    with Session(engine) as session:
        user = session.get(User, user_id)
        report = session.get(Report, report_id)
        if user is None or not user.email:
            return
        what = _what_was_reported(session, report, owner_view=True)
        body = "\n".join(
            [
                f"Hi {_username(user)},",
                "",
                f"Your Profile Lab account has been suspended after a report about {what}.",
                "While it's suspended you can't log in, and nothing you submitted is shown to anyone.",
                *_moderator_message(message),
                "",
                "If you think that's a mistake, tell us on the Contact page (no login needed):",
                f"{site_url()}/contact",
            ]
        )
        _send(user.email, "[Profile Lab] Your account has been suspended", body)


def _what_was_reported(session: Session, report: Report, owner_view: bool) -> str:
    if owner_view:
        return {
            "profile": "one of your profiles",
            "user": "your username",
            "feedback": "feedback you gave",
            "reply": "a reply you wrote",
        }[report.target_type]
    owner = _username(session.get(User, report.target_user_id))
    return {
        "profile": f"{owner}'s profile",
        "user": f"the username {owner}",
        "feedback": f"feedback from {owner}",
        "reply": f"a reply from {owner}",
    }[report.target_type]


def email_warned(engine: Engine, user_id: str, report_id: str, message: str) -> None:
    """Warn someone, with the admin's message."""
    with Session(engine) as session:
        user = session.get(User, user_id)
        report = session.get(Report, report_id)
        if user is None or not user.email:
            return
        body = "\n".join(
            [
                f"Hi {_username(user)},",
                "",
                f"We've had a report about {_what_was_reported(session, report, owner_view=True)}"
                " and are giving your account a warning.",
                *_moderator_message(message),
                "",
                "Nothing has changed on your account. If it happens again, it may be suspended.",
                f"If you think this is a mistake, tell us on the Contact page: {site_url()}/contact",
            ]
        )
        _send(user.email, "[Profile Lab] A warning about your account", body)


# What each outcome tells the reporter.
_OUTCOMES = {
    "dismiss": "We looked at it and decided not to take action.",
    "warn": "We looked at it and have warned them.",
}


def email_reporters(engine: Engine, report_ids: list[str], action: str, message: str = "") -> None:
    """Tell each reporter what came of their report (dismissed or warned),
    with the admin's message to them if any. Reporters whose account is
    gone aren't told."""
    with Session(engine) as session:
        for report_id in report_ids:
            report = session.get(Report, report_id)
            reporter = session.get(User, report.reporter_id) if report.reporter_id else None
            if reporter is None or not reporter.email:
                continue
            what = _what_was_reported(session, report, owner_view=False)
            body = "\n".join(
                [
                    f"Hi {_username(reporter)},",
                    "",
                    f"Thanks for your report about {what}. {_OUTCOMES[action]}",
                    *_moderator_message(message),
                    "",
                    "You wrote:",
                    "",
                    *[f"> {line}" for line in report.text.splitlines()],
                    "",
                    f"If you've more to add, use the Contact page: {site_url()}/contact",
                ]
            )
            _send(reporter.email, "[Profile Lab] About your report", body)
