"""The weekly report's numbers about feedback, threads, moderation and
account choices (docs/design/qualitative-feedback.md and
feedback-reputation.md, "Metrics"). Shared by the emailed report
(app.reports) and the admin dashboard (app.admin_stats).

The site owner's own feedback is counted, but shown separately: early on
they give most of it, and the point is to watch everyone else's share grow.
Everything else leaves the owner's use out, as the rest of the report does."""
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, col, func, select

from app.models import (
    REPORT_OPEN,
    SUBMITTED,
    Event,
    Feedback,
    FeedbackReply,
    Profile,
    Report,
)
from app.pairing import active_voter_ids, ready_target

# A profile "got feedback quickly" if its first came within this long.
QUICK_FEEDBACK = timedelta(hours=24)
# Two people who each marked the other's feedback helpful at least this
# often in the last 30 days are listed (feedback-reputation.md, "Gaming").
MUTUAL_HELPFUL_MIN = 2
MUTUAL_HELPFUL_WINDOW = timedelta(days=30)


@dataclass
class Section:
    """One part of the report: a this-week-against-last-week table, and
    lines of text under it."""

    title: str
    rows: list[tuple[str, int, int]]
    lines: list[str] = field(default_factory=list)
    note: str = ""


def _naive(moment: datetime) -> datetime:
    """Times as the database stores them: UTC, without a time zone."""
    return moment.astimezone(timezone.utc).replace(tzinfo=None) if moment.tzinfo else moment


def _hours(delta: timedelta) -> str:
    hours = delta.total_seconds() / 3600
    return f"{hours:.1f} hours" if hours < 48 else f"{hours / 24:.1f} days"


@dataclass
class _Week:
    """One week's numbers."""

    feedback_total: int = 0
    feedback_by_owner: int = 0
    feedback_by_others: int = 0
    from_queue: int = 0
    from_voting_page: int = 0
    marked_helpful: int = 0
    profiles_submitted: int = 0
    first_feedback_quickly: int = 0
    first_feedback_waits: list[timedelta] = field(default_factory=list)
    still_waiting: int = 0
    with_replies: int = 0
    replies: int = 0
    reports: int = 0
    reports_on_feedback: int = 0
    resolved: int = 0
    resolve_times: list[timedelta] = field(default_factory=list)
    outcomes: Counter = field(default_factory=Counter)
    public_at_signup: int = 0
    emails_on_at_signup: int = 0
    top_half_yes: int = 0
    top_half_no: int = 0
    emails_turned_off: int = 0


def _build_week(session: Session, start: datetime, end: datetime, owner_ids: set[str]) -> _Week:
    w = _Week()
    in_week = lambda column: (column >= start, column < end)  # noqa: E731

    feedback = session.exec(select(Feedback).where(*in_week(Feedback.created_at))).all()
    w.feedback_total = len(feedback)
    w.feedback_by_owner = sum(1 for f in feedback if f.writer_id in owner_ids)
    w.feedback_by_others = w.feedback_total - w.feedback_by_owner
    w.from_queue = sum(1 for f in feedback if f.source == "queue")
    w.from_voting_page = sum(1 for f in feedback if f.source == "compare")
    w.marked_helpful = sum(1 for f in feedback if f.helpful_at is not None)
    replied = set(
        session.exec(
            select(FeedbackReply.feedback_id).where(col(FeedbackReply.feedback_id).in_([f.id for f in feedback]))
        ).all()
    )
    w.with_replies = len(replied)
    w.replies = session.exec(
        select(func.count()).select_from(FeedbackReply).where(*in_week(FeedbackReply.created_at))
    ).one()

    # Time to first feedback, for profiles submitted this week by anyone but
    # the site owner. The headline number for feedback.
    submitted = [
        p
        for p in session.exec(
            select(Profile).where(col(Profile.submitted_at).is_not(None), *in_week(Profile.submitted_at))
        ).all()
        if p.owner_id not in owner_ids
    ]
    w.profiles_submitted = len(submitted)
    firsts = dict(
        session.exec(
            select(Feedback.profile_id, func.min(Feedback.created_at))
            .where(col(Feedback.profile_id).in_([p.id for p in submitted]))
            .group_by(Feedback.profile_id)
        ).all()
    )
    for profile in submitted:
        first = firsts.get(profile.id)
        if first is None:
            w.still_waiting += 1
            continue
        wait = _naive(first) - _naive(profile.submitted_at)
        w.first_feedback_waits.append(wait)
        if wait <= QUICK_FEEDBACK:
            w.first_feedback_quickly += 1

    reports = [
        r for r in session.exec(select(Report).where(*in_week(Report.created_at))).all() if r.reporter_id not in owner_ids
    ]
    w.reports = len(reports)
    w.reports_on_feedback = sum(1 for r in reports if r.target_type in ("feedback", "reply"))
    resolved = session.exec(
        select(Report).where(col(Report.resolved_at).is_not(None), *in_week(Report.resolved_at))
    ).all()
    resolved = [r for r in resolved if r.reporter_id not in owner_ids]
    w.resolved = len(resolved)
    w.resolve_times = [_naive(r.resolved_at) - _naive(r.created_at) for r in resolved]
    w.outcomes = Counter(r.action for r in resolved)

    events = [
        e
        for e in session.exec(
            select(Event).where(
                *in_week(Event.occurred_at),
                col(Event.name).in_(["signup", "visibility_chosen", "email_notifications_changed"]),
            )
        ).all()
        if e.user_id not in owner_ids and not e.internal
    ]
    for event in events:
        props = event.properties or {}
        if event.name == "signup":
            w.public_at_signup += bool(props.get("is_public"))
            w.emails_on_at_signup += bool(props.get("email_notifications"))
        elif event.name == "visibility_chosen" and props.get("source") == "top_half_question":
            if props.get("is_public"):
                w.top_half_yes += 1
            else:
                w.top_half_no += 1
        elif event.name == "email_notifications_changed" and props.get("on") is False:
            w.emails_turned_off += 1
    return w


def _share(part: int, whole: int) -> str:
    return f" ({100 * part / whole:.0f}%)" if whole >= 20 else ""


def _resubmissions(session: Session) -> list[str]:
    """Profiles duplicated from one that had feedback, and whether the new
    version rated higher: the loop this whole feature is for. All time, since
    it takes weeks to play out."""
    parents_with_feedback = set(session.exec(select(Feedback.profile_id).distinct()).all())
    children = [
        p
        for p in session.exec(
            select(Profile).where(
                Profile.status == SUBMITTED, col(Profile.duplicated_from_id).in_(parents_with_feedback)
            )
        ).all()
    ]
    if not children:
        return ["Re-submissions after feedback (all time): none yet."]
    active = active_voter_ids(session)
    compared = higher = 0
    for child in children:
        parent = session.get(Profile, child.duplicated_from_id)
        ready = lambda p: p.rating_deviation <= ready_target(p, active)  # noqa: E731
        if parent is not None and parent.status == SUBMITTED and ready(parent) and ready(child):
            compared += 1
            higher += child.elo > parent.elo
    return [
        f"Re-submissions after feedback (all time): {len(children)}.",
        f"Of the {compared} where both versions have a ready rating, {higher} rated higher than the version before."
        if compared
        else "None has a ready rating on both versions yet.",
    ]


def _mutual_helpful(session: Session, now: datetime) -> list[str]:
    """Pairs who keep marking each other's feedback helpful."""
    since = now - MUTUAL_HELPFUL_WINDOW
    marks: Counter = Counter()
    for writer_id, owner_id in session.exec(
        select(Feedback.writer_id, Profile.owner_id)
        .join(Profile, col(Profile.id) == col(Feedback.profile_id))
        .where(col(Feedback.helpful_at).is_not(None), Feedback.helpful_at >= since)
    ).all():
        marks[(owner_id, writer_id)] += 1  # owner_id marked writer_id helpful
    pairs = sorted(
        {tuple(sorted(pair)) for pair, count in marks.items() if count >= MUTUAL_HELPFUL_MIN}
    )
    mutual = [
        (a, b)
        for a, b in pairs
        if marks[(a, b)] >= MUTUAL_HELPFUL_MIN and marks[(b, a)] >= MUTUAL_HELPFUL_MIN
    ]
    if not mutual:
        return ["Pairs marking each other helpful a lot (30 days): none."]
    return ["Pairs marking each other helpful a lot (30 days):"] + [
        f"  {a[:8]} and {b[:8]}: {marks[(a, b)]} and {marks[(b, a)]} times" for a, b in mutual
    ]


def build_sections(
    session: Session, this_start: datetime, this_end: datetime, owner_ids: set[str], now: datetime
) -> list[Section]:
    """The sections for the week [this_start, this_end) against the one
    before. `owner_ids` are the site owner's accounts (app.reports.Exclusions)."""
    last_start = this_start - (this_end - this_start)
    this = _build_week(session, this_start, this_end, owner_ids)
    last = _build_week(session, last_start, this_start, owner_ids)

    waits = this.first_feedback_waits
    median_wait = _hours(statistics.median(waits)) if waits else "n/a"
    feedback = Section(
        "Feedback",
        rows=[
            ("Profiles submitted (not yours)", this.profiles_submitted, last.profiles_submitted),
            ("...first feedback within 24 hours", this.first_feedback_quickly, last.first_feedback_quickly),
            ("Feedback written", this.feedback_total, last.feedback_total),
            ("...by you", this.feedback_by_owner, last.feedback_by_owner),
            ("...by everyone else", this.feedback_by_others, last.feedback_by_others),
            ("...from the queue", this.from_queue, last.from_queue),
            ("...from the voting page", this.from_voting_page, last.from_voting_page),
            ("...marked helpful so far", this.marked_helpful, last.marked_helpful),
        ],
        lines=[
            f"Time to first feedback, this week's profiles: median {median_wait}"
            f" ({len(waits)} have had some, {this.still_waiting} still waiting);"
            f" within 24 hours: {this.first_feedback_quickly} of {this.profiles_submitted}"
            f"{_share(this.first_feedback_quickly, this.profiles_submitted)}.",
            *_resubmissions(session),
            *_mutual_helpful(session, now),
        ],
        note="Time to first feedback is the headline: it's what feedback promises.",
    )
    threads = Section(
        "Threads",
        rows=[
            ("This week's feedback with a reply", this.with_replies, last.with_replies),
            ("Replies written", this.replies, last.replies),
        ],
        lines=[
            f"Replies per thread that has any: {this.replies / this.with_replies:.1f}."
            if this.with_replies
            else "No threads with replies this week."
        ],
    )
    open_now = session.exec(select(func.count()).select_from(Report).where(Report.status == REPORT_OPEN)).one()
    times = this.resolve_times
    moderation = Section(
        "Moderation",
        rows=[
            ("Reports", this.reports, last.reports),
            ("...about feedback or replies", this.reports_on_feedback, last.reports_on_feedback),
            ("Reports resolved", this.resolved, last.resolved),
            ("...dismissed", this.outcomes["dismiss"], last.outcomes["dismiss"]),
            ("...warned", this.outcomes["warn"], last.outcomes["warn"]),
            ("...suspended", this.outcomes["suspend"], last.outcomes["suspend"]),
        ],
        lines=[
            f"Median time to resolve: {_hours(statistics.median(times))}." if times else "Nothing resolved this week.",
            f"Open right now: {open_now}.",
        ],
    )
    accounts = Section(
        "Account choices",
        rows=[
            ("Chose public at signup", this.public_at_signup, last.public_at_signup),
            ("Left emails on at signup", this.emails_on_at_signup, last.emails_on_at_signup),
            ("Top-half question: went public", this.top_half_yes, last.top_half_yes),
            ("Top-half question: stayed private", this.top_half_no, last.top_half_no),
            ("Turned feedback emails off", this.emails_turned_off, last.emails_turned_off),
        ],
    )
    return [feedback, threads, moderation, accounts]
