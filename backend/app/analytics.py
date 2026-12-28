"""Usage events the server records itself, as they happen: the steps that
matter most (signing up, voting, ...), counted exactly even when an ad
blocker stops the browser's own events (app.routers.events).

The site sends its visitor and session ids with every API call
(frontend/src/visit.ts), so these line up with the page views and clicks
that led to them."""
import re
from dataclasses import dataclass
from typing import Literal

from fastapi import Header
from sqlmodel import Session

from app.models import Event

ServerEventName = Literal[
    "signup",
    "login",
    # A wrong email or password. Has no user_id: it says nothing about whose
    # account, only that this browser couldn't get in.
    "login_failed",
    # Password reset and change (docs/design/password-reset.md). Requested
    # is only recorded when a reset email actually went out.
    "password_reset_requested",
    "password_reset",
    "password_changed",
    "photo_uploaded",
    "profile_created",
    "profile_submitted",
    "profile_deleted",
    "vote",
    # A voter took back their latest vote (POST /comparisons/undo).
    "vote_undone",
    # The fake-door credit store (docs/design/karma-store.md): clicking
    # "Continue to payment", and asking to be emailed once credits are on sale.
    "purchase_intent",
    "purchase_notify_opt_in",
    # The karma-test limit stopped someone funding another profile with karma.
    "karma_test_limit_hit",
    # Moderation (docs/design/qualitative-feedback.md, section 6).
    "report_sent",
    # Feedback (docs/design/qualitative-feedback.md, section 3).
    "feedback_sent",
    "feedback_skipped",
    "helpful_marked",
    "reply_sent",
    # Account settings (docs/design/qualitative-feedback.md, "Metrics").
    "visibility_chosen",
    "email_notifications_changed",
    # Gender and birth date, the first time both are in (app.about_you).
    "about_you_saved",
    # Guest voting (docs/design/guest-voting.md): held votes counted once
    # the account could vote, held votes that failed the trolling checks,
    # and an admin's decision on them.
    "held_votes_applied",
    "held_votes_flagged",
    "held_votes_reviewed",
]

_BROWSER_ID = re.compile(r"[0-9a-f]{32}")


@dataclass
class Visit:
    visitor_id: str | None
    session_id: str | None
    # The browser is marked as the site owner's (see app.models.Event.internal).
    internal: bool = False


def _browser_id(value: str | None) -> str | None:
    return value if value and _BROWSER_ID.fullmatch(value) else None


def get_visit(
    x_visitor_id: str | None = Header(default=None),
    x_session_id: str | None = Header(default=None),
    x_analytics_internal: str | None = Header(default=None),
) -> Visit:
    """The browser's ids from the request, or None for any that's missing
    or malformed."""
    visitor_id = _browser_id(x_visitor_id)
    return Visit(
        visitor_id, _browser_id(x_session_id) if visitor_id else None, internal=x_analytics_internal == "1"
    )


def record_event(
    session: Session, visit: Visit, name: ServerEventName, user_id: str | None, **properties: str | int | bool
) -> None:
    """Add the event to the session, to be saved by the caller's commit
    along with what it records."""
    session.add(
        Event(
            visitor_id=visit.visitor_id,
            session_id=visit.session_id,
            user_id=user_id,
            name=name,
            source="server",
            properties=properties,
            internal=visit.internal,
        )
    )
