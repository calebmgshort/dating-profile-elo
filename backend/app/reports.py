"""The weekly usage report, built from usage events (app.models.Event) and
the site's own tables.

    .venv/bin/python -m app.reports                     # last full week
    .venv/bin/python -m app.reports --week this         # the week so far
    .venv/bin/python -m app.reports --week 2026-11-10   # the week with that day
    .venv/bin/python -m app.reports --include-internal  # keep the owner's own use
    .venv/bin/python -m app.reports --send              # email it, as well as print it

Weeks run Monday to Sunday, Pacific time. The owner's own use is left out
unless --include-internal: events from browsers marked with ?internal=1, the
accounts in ANALYTICS_EXCLUDE_EMAILS, every browser that has ever been
logged in as one of those, and every account ever used in one of those
browsers. --send emails it to REPORT_EMAIL_TO (or CONTACT_EMAIL_TO)."""
import argparse
import os
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, col, or_, select

from app import mailer
from app.email_retry import Unsent, unsent_counts
from app.server_errors import ErrorGroup, errors_between, format_group, group_errors
from app.models import KARMA_TEST_LIMIT, SUBMITTED, Comparison, Event, Profile, User
from app.feedback_metrics import Section, build_sections
from app.pairing import active_voter_ids, ready_target

REPORT_TIMEZONE = ZoneInfo("America/Los_Angeles")

# Below this many people, a percentage would mostly be noise, so it isn't shown.
SMALL_SAMPLE = 20
TOP = 5

# Someone is especially active at this many times the median for the week,
# and at least the minimum - otherwise 3 votes against a median of 1 counts.
ACTIVE_MULTIPLE = 3
MIN_FLAGGED_VOTES = 20
MIN_FLAGGED_VISITS = 5
# Voting this fast, at the median, over at least this many votes, suggests
# not really looking at the profiles.
FAST_VOTE_MEDIAN_MS = 1500
MIN_VOTES_FOR_FAST = 10

# A login or signup this long before the login page view (the server's and
# the browser's clocks never quite agree) still counts as getting through it.
CLOCK_TOLERANCE = timedelta(seconds=1)

# The fake-door store's two signs that someone would pay (server events,
# app.analytics), and how many different people showing each one means it's
# time to build real payments. It's a trigger, not a pass mark: fewer just
# means "not yet" (docs/design/karma-store.md, "When to build real payments").
PAY_CLICK = "purchase_intent"
NOTIFY_OPT_IN = "purchase_notify_opt_in"
PAYMENTS_TRIGGER_PAY_CLICKS = 3
PAYMENTS_TRIGGER_OPT_INS = 2

# The steps a new user goes through, in order, as (event name, label).
# Voting is counted from the comparison table rather than events.
FUNNEL_STEPS = [
    ("signup", "Signed up"),
    ("about_you_saved", "Told us about themselves"),
    ("photo_uploaded", "Uploaded a photo"),
    ("profile_created", "Created a profile"),
    ("profile_submitted", "Submitted a profile"),
    ("vote", "Voted"),
]


def _utc(day: date) -> datetime:
    """Midnight Pacific at the start of day, in UTC. Aware, since SQLModel
    refuses naive datetimes in queries from 0.0.50 on (the database still
    stores UTC without a time zone)."""
    return datetime.combine(day, time(), REPORT_TIMEZONE).astimezone(timezone.utc)


def as_utc(moment: datetime) -> datetime:
    """A time read from the database, as an aware UTC datetime: SQLModel
    0.0.50 returns them aware, earlier versions naive."""
    return moment.astimezone(timezone.utc) if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class Week:
    monday: date

    @property
    def start(self) -> datetime:
        return _utc(self.monday)

    @property
    def end(self) -> datetime:
        return _utc(self.monday + timedelta(days=7))

    @property
    def previous(self) -> "Week":
        return Week(self.monday - timedelta(days=7))

    @property
    def label(self) -> str:
        sunday = self.monday + timedelta(days=6)
        return f"{self.monday:%a %b} {self.monday.day} – {sunday:%a %b} {sunday.day}, {sunday.year}"


def week_containing(day: date) -> Week:
    return Week(day - timedelta(days=day.weekday()))


def local_today(now: datetime) -> date:
    return now.astimezone(REPORT_TIMEZONE).date()


# ---- leaving out the owner's own use ----


@dataclass
class Exclusions:
    user_ids: set[str] = field(default_factory=set)
    visitor_ids: set[str] = field(default_factory=set)
    # Whether events marked internal are left out (they aren't with --include-internal).
    internal_events: bool = False

    def excludes(self, event: Event) -> bool:
        return (
            (self.internal_events and event.internal)
            or event.user_id in self.user_ids
            or event.visitor_id in self.visitor_ids
        )


def load_exclusions(session: Session, emails: list[str]) -> Exclusions:
    """The owner's accounts and browsers: the given accounts, browsers marked
    internal, every browser one of those accounts has used, then every
    account used in one of those browsers (a test account, say)."""
    emails = [email.strip().lower() for email in emails if email.strip()]
    user_ids = set(session.exec(select(User.id).where(col(User.email).in_(emails))).all()) if emails else set()
    visitor_ids = set(
        session.exec(
            select(Event.visitor_id)
            .where(or_(col(Event.internal), col(Event.user_id).in_(user_ids)), col(Event.visitor_id).is_not(None))
            .distinct()
        ).all()
    )
    user_ids |= set(
        session.exec(
            select(Event.user_id)
            .where(col(Event.visitor_id).in_(visitor_ids), col(Event.user_id).is_not(None))
            .distinct()
        ).all()
    )
    return Exclusions(user_ids, visitor_ids, internal_events=True)


def exclusion_emails() -> list[str]:
    return os.environ.get("ANALYTICS_EXCLUDE_EMAILS", "").split(",")


# ---- the numbers ----


@dataclass
class FlaggedUser:
    user_id: str
    votes: int
    visits: int
    median_response_ms: int | None
    reasons: list[str]


@dataclass
class WeekStats:
    week: Week
    visitors: int
    visits: int
    signups: int
    active_users: int
    total_users: int
    deleted_users: int
    votes: int
    voters: int
    referrers: Counter
    landing_pages: Counter
    exit_pages: Counter
    single_page_visits: int
    login_visits: int
    login_visits_completed: int
    # Visits with a wrong email or password, and how many of those then
    # logged in or signed up.
    failed_login_visits: int
    failed_login_visits_recovered: int
    # How many of this week's signups had reached each FUNNEL_STEPS step by now.
    funnel: list[int]
    # Of the previous week's signups, how many came back this week.
    returning: int
    previous_signups: int
    flagged_users: list[FlaggedUser]
    profiles_submitted: int
    # Votes by what the subject's allocation paid for them.
    votes_paid_with_karma: int
    karma_spent: int
    votes_paid_with_credits: int
    # Different people who clicked "Continue to payment", and who asked to
    # be emailed once credits are on sale.
    pay_clickers: set[str]
    opt_ins: set[str]
    # Views of the store page, by where the link to it was (app.store).
    store_visits: Counter

    @property
    def free_votes(self) -> int:
        return self.votes - self.votes_paid_with_karma - self.votes_paid_with_credits


def _week_events(session: Session, week: Week, exclusions: Exclusions) -> list[Event]:
    events = session.exec(
        select(Event)
        .where(Event.occurred_at >= week.start, Event.occurred_at < week.end)
        .order_by(Event.occurred_at, Event.id)
    ).all()
    return [event for event in events if not exclusions.excludes(event)]


def _signups(session: Session, week: Week, exclusions: Exclusions) -> list[Event]:
    return [event for event in _week_events(session, week, exclusions) if event.name == "signup"]


def _funnel(session: Session, signups: list[Event]) -> list[int]:
    cohort = {event.user_id for event in signups}
    reached: dict[str, set[str]] = defaultdict(set)
    for name, user_id in session.exec(
        select(Event.name, Event.user_id).where(col(Event.user_id).in_(cohort))
    ).all():
        reached[name].add(user_id)
    reached["vote"] = set(
        session.exec(select(Comparison.voter_id).where(col(Comparison.voter_id).in_(cohort))).all()
    )
    reached["signup"] = cohort
    return [len(reached[name] & cohort) for name, _ in FUNNEL_STEPS]


def _came_back(signup: Event, visits: set[str | None]) -> bool:
    """Whether a user's visits this week include one besides the visit they
    signed up in: carrying on with that one doesn't count."""
    if signup.session_id is None:
        return bool(visits)
    return bool(visits - {signup.session_id, None})


def _flagged_users(events: list[Event], comparisons: list[Comparison]) -> list[FlaggedUser]:
    votes: Counter = Counter(comparison.voter_id for comparison in comparisons)
    response_ms: dict[str, list[int]] = defaultdict(list)
    for comparison in comparisons:
        if comparison.response_ms is not None:
            response_ms[comparison.voter_id].append(comparison.response_ms)
    sessions: dict[str, set[str]] = defaultdict(set)
    for event in events:
        if event.user_id and event.session_id:
            sessions[event.user_id].add(event.session_id)
    visits = {user_id: len(ids) for user_id, ids in sessions.items()}

    median_votes = statistics.median(votes.values()) if votes else 0
    median_visits = statistics.median(visits.values()) if visits else 0
    flagged = []
    for user_id in sorted(set(votes) | set(visits)):
        reasons = []
        if votes[user_id] >= max(ACTIVE_MULTIPLE * median_votes, MIN_FLAGGED_VOTES):
            reasons.append(f"votes {votes[user_id] / median_votes:.0f}x the median")
        if visits.get(user_id, 0) >= max(ACTIVE_MULTIPLE * median_visits, MIN_FLAGGED_VISITS):
            reasons.append(f"visits {visits[user_id] / median_visits:.0f}x the median")
        median_ms = int(statistics.median(response_ms[user_id])) if response_ms[user_id] else None
        if median_ms is not None and len(response_ms[user_id]) >= MIN_VOTES_FOR_FAST and median_ms < FAST_VOTE_MEDIAN_MS:
            reasons.append(f"votes fast ({median_ms / 1000:.1f}s at the median)")
        if reasons:
            flagged.append(FlaggedUser(user_id, votes[user_id], visits.get(user_id, 0), median_ms, reasons))
    return flagged


def _without_refreshes(visit: list[Event]) -> list[Event]:
    """A visit's events, leaving out each page view of the same address as
    the visit's previous page view (same page, same ?from=): a refresh
    isn't a new page. Coming back to a page after another one still counts."""
    kept, last = [], None
    for event in visit:
        if event.name == "page_view":
            address = (event.path, (event.properties or {}).get("from"))
            if address == last:
                continue
            last = address
        kept.append(event)
    return kept


def build_week(session: Session, week: Week, exclusions: Exclusions) -> WeekStats:
    events = _week_events(session, week, exclusions)

    by_session: dict[str, list[Event]] = defaultdict(list)
    for event in events:
        if event.session_id:
            by_session[event.session_id].append(event)
    by_session = {session_id: _without_refreshes(visit) for session_id, visit in by_session.items()}
    referrers: Counter = Counter()
    landing_pages: Counter = Counter()
    exit_pages: Counter = Counter()
    single_page_visits = login_visits = login_visits_completed = 0
    failed_login_visits = failed_login_visits_recovered = 0
    for visit in by_session.values():
        failures = [event for event in visit if event.name == "login_failed"]
        if failures:
            failed_login_visits += 1
            if any(event.name in ("login", "signup") and event.occurred_at > failures[0].occurred_at for event in visit):
                failed_login_visits_recovered += 1
        page_views = [event for event in visit if event.name == "page_view"]
        if not page_views:
            continue
        referrers[page_views[0].referrer or "direct"] += 1
        landing_pages[page_views[0].path] += 1
        exit_pages[page_views[-1].path] += 1
        if len(visit) == 1:
            single_page_visits += 1
        login_views = [event for event in page_views if event.path == "/login"]
        if login_views:
            login_visits += 1
            reached_at = login_views[0].occurred_at - CLOCK_TOLERANCE
            if any(event.name in ("login", "signup") and event.occurred_at >= reached_at for event in visit):
                login_visits_completed += 1

    signups = [event for event in events if event.name == "signup"]
    previous_signups = _signups(session, week.previous, exclusions)
    visits_by_user: dict[str, set[str | None]] = defaultdict(set)
    for event in events:
        if event.user_id:
            visits_by_user[event.user_id].add(event.session_id)
    returned = sum(1 for signup in previous_signups if _came_back(signup, visits_by_user[signup.user_id]))

    comparisons = [
        comparison
        for comparison in session.exec(
            select(Comparison).where(Comparison.created_at >= week.start, Comparison.created_at < week.end)
        ).all()
        if comparison.voter_id not in exclusions.user_ids
    ]

    users = session.exec(select(User).where(User.created_at < week.end)).all()
    users = [user for user in users if user.id not in exclusions.user_ids]
    profiles_submitted = session.exec(
        select(Profile).where(
            col(Profile.submitted_at).is_not(None),
            col(Profile.submitted_at) >= week.start,
            col(Profile.submitted_at) < week.end,
        )
    ).all()

    return WeekStats(
        week=week,
        visitors=len({event.visitor_id for event in events if event.visitor_id}),
        visits=len(by_session),
        signups=len(signups),
        active_users=len({event.user_id for event in events if event.user_id}),
        total_users=sum(1 for user in users if user.deleted_at is None or as_utc(user.deleted_at) >= week.end),
        deleted_users=sum(1 for user in users if user.deleted_at and week.start <= as_utc(user.deleted_at) < week.end),
        votes=len(comparisons),
        voters=len({comparison.voter_id for comparison in comparisons}),
        referrers=referrers,
        landing_pages=landing_pages,
        exit_pages=exit_pages,
        single_page_visits=single_page_visits,
        login_visits=login_visits,
        login_visits_completed=login_visits_completed,
        failed_login_visits=failed_login_visits,
        failed_login_visits_recovered=failed_login_visits_recovered,
        funnel=_funnel(session, signups),
        returning=returned,
        previous_signups=len(previous_signups),
        flagged_users=_flagged_users(events, comparisons),
        profiles_submitted=sum(1 for profile in profiles_submitted if profile.owner_id not in exclusions.user_ids),
        votes_paid_with_karma=sum(1 for comparison in comparisons if comparison.karma_charged),
        karma_spent=sum(comparison.karma_charged for comparison in comparisons),
        votes_paid_with_credits=sum(1 for comparison in comparisons if comparison.credits_charged),
        pay_clickers={event.user_id for event in events if event.name == PAY_CLICK and event.user_id},
        opt_ins={event.user_id for event in events if event.name == NOTIFY_OPT_IN and event.user_id},
        store_visits=Counter(
            (event.properties or {}).get("from") or "direct"
            for visit in by_session.values()
            for event in visit
            if event.name == "page_view" and event.path == "/store"
        ),
    )


@dataclass
class WouldPay:
    """One person who has shown they'd pay, at any time: someone to talk to."""

    user_id: str
    pay_clicks: int
    opted_in: bool
    # From their clicks on "Continue to payment", most recent last.
    packs: list[str]
    came_from: list[str]
    at_karma_test_limit: bool


def would_pay(session: Session, exclusions: Exclusions) -> list[WouldPay]:
    """Everyone who has ever clicked to pay or opted in, most clicks first."""
    events = [
        event
        for event in session.exec(
            select(Event)
            .where(col(Event.name).in_([PAY_CLICK, NOTIFY_OPT_IN]), col(Event.user_id).is_not(None))
            .order_by(Event.occurred_at, Event.id)
        ).all()
        if not exclusions.excludes(event)
    ]
    people: dict[str, WouldPay] = {}
    for event in events:
        person = people.setdefault(event.user_id, WouldPay(event.user_id, 0, False, [], [], False))
        if event.name == NOTIFY_OPT_IN:
            person.opted_in = True
            continue
        person.pay_clicks += 1
        properties = event.properties or {}
        if properties.get("pack") is not None:
            person.packs.append(str(properties["pack"]))
        if properties.get("from"):
            person.came_from.append(str(properties["from"]))
        if KARMA_TEST_LIMIT is not None and properties.get("karma_tests_active", 0) >= KARMA_TEST_LIMIT:
            person.at_karma_test_limit = True
    return sorted(people.values(), key=lambda person: (-person.pay_clicks, not person.opted_in, person.user_id))


@dataclass
class PoolSnapshot:
    """The comparison pool right now, rather than in any one week."""

    in_pool: int
    ready: int
    waiting: int
    median_days_waiting: float | None
    waiting_without_votes_this_week: int


def pool_snapshot(session: Session, now: datetime, this_week: Week) -> PoolSnapshot:
    profiles = session.exec(select(Profile).where(Profile.status == SUBMITTED)).all()
    active_voters = active_voter_ids(session)
    waiting = [profile for profile in profiles if profile.rating_deviation > ready_target(profile, active_voters)]
    voted_on = set()
    for winner_id, loser_id in session.exec(
        select(Comparison.winner_id, Comparison.loser_id).where(
            Comparison.created_at >= this_week.start, Comparison.created_at < this_week.end
        )
    ).all():
        voted_on |= {winner_id, loser_id}
    days_waiting = [
        (now - as_utc(profile.submitted_at)).total_seconds() / 86400
        for profile in waiting
        if profile.submitted_at
    ]
    return PoolSnapshot(
        in_pool=len(profiles),
        ready=len(profiles) - len(waiting),
        waiting=len(waiting),
        median_days_waiting=statistics.median(days_waiting) if days_waiting else None,
        waiting_without_votes_this_week=sum(1 for profile in waiting if profile.id not in voted_on),
    )


# ---- the report ----


def _share(part: int, whole: int) -> str:
    return f" ({100 * part / whole:.0f}%)" if whole >= SMALL_SAMPLE else ""


def _top(counter: Counter) -> str:
    return ", ".join(f"{key} {count}" for key, count in counter.most_common(TOP)) or "none"


def _table(rows: list[tuple[str, object, object]]) -> list[str]:
    lines = [f"  {'':<34}{'this week':>10}{'last week':>11}"]
    lines += [f"  {label:<34}{this!s:>10}{last!s:>11}" for label, this, last in rows]
    return lines


def _would_pay_section(people: list[WouldPay]) -> list[str]:
    clickers = sum(1 for person in people if person.pay_clicks)
    opt_ins = sum(1 for person in people if person.opted_in)
    lines = [
        "WOULD PAY (all time)",
        f"  Clicked \"Continue to payment\": {clickers}. Asked to be emailed: {opt_ins}.",
    ]
    if clickers >= PAYMENTS_TRIGGER_PAY_CLICKS or opt_ins >= PAYMENTS_TRIGGER_OPT_INS:
        lines.append("  That's enough to build real payments.")
    else:
        lines.append(
            f"  Real payments get built at {PAYMENTS_TRIGGER_PAY_CLICKS} people clicking to pay"
            f" or {PAYMENTS_TRIGGER_OPT_INS} asking to be emailed. Not yet; keep growing."
        )
    for person in people:
        details = []
        if person.pay_clicks:
            details.append(f"clicked to pay {person.pay_clicks}x")
        if person.packs:
            details.append(f"pack {person.packs[-1]}")
        if person.came_from:
            details.append(f"from {person.came_from[-1]}")
        if person.at_karma_test_limit:
            details.append("was using their karma test")
        if person.opted_in:
            details.append("asked to be emailed")
        lines.append(f"    {person.user_id[:8]}: {', '.join(details)}")
    return lines


def _unsent_line(unsent: Unsent) -> str:
    """Emails to you from this week that never went out (app.email_retry):
    if this email arrives, those are what it can't tell you otherwise."""
    if not unsent.total:
        return "Every contact message and report alert this week was emailed."
    counts = [
        f"{n} {noun}{'' if n == 1 else 's'}"
        for n, noun in ((unsent.contact_messages, "contact message"), (unsent.report_alerts, "report alert"))
        if n
    ]
    return (
        f"Couldn't be emailed: {' and '.join(counts)} from this week."
        " Read them under Admin > Messages and Admin > Reports."
    )


# The kinds of server error the report lists; the rest are only counted.
ERROR_GROUPS_LISTED = 5


def _server_error_lines(groups: list[ErrorGroup]) -> list[str]:
    total = sum(group.count for group in groups)
    if not total:
        return ["  None this week."]
    lines = [f"  {total} request{'' if total == 1 else 's'} failed. Details are on the Admin overview."]
    lines += [f"    {format_group(group)}" for group in groups[:ERROR_GROUPS_LISTED]]
    if len(groups) > ERROR_GROUPS_LISTED:
        lines.append(f"    ...and {len(groups) - ERROR_GROUPS_LISTED} other kinds")
    return lines


def format_report(
    this: WeekStats,
    last: WeekStats,
    pool: PoolSnapshot,
    would_pay_people: list[WouldPay],
    now: datetime,
    internal_included: bool,
    sections: list[Section] = (),
    unsent: Unsent = Unsent(),
    server_errors: list[ErrorGroup] = (),
) -> str:
    lines = [
        f"Profile Lab: week of {this.week.label} (Pacific)",
        "Your own use is INCLUDED (--include-internal)." if internal_included else "Your own use is left out.",
        f"Percentages are only shown for groups of {SMALL_SAMPLE} or more.",
        "",
        "HEADLINE",
        *_table(
            [
                ("Visitors (browsers)", this.visitors, last.visitors),
                ("Visits", this.visits, last.visits),
                ("New users", this.signups, last.signups),
                ("Active users (logged in)", this.active_users, last.active_users),
                ("Total users, end of week", this.total_users, last.total_users),
                ("Accounts deleted", this.deleted_users, last.deleted_users),
                ("Votes", this.votes, last.votes),
                ("People who voted", this.voters, last.voters),
                ("People who clicked to pay", len(this.pay_clickers), len(last.pay_clickers)),
                ("People who asked to be emailed", len(this.opt_ins), len(last.opt_ins)),
            ]
        ),
        "",
        *_would_pay_section(would_pay_people),
        f"  Store page views this week: {sum(this.store_visits.values())}"
        + (f", from {_top(this.store_visits)}" if this.store_visits else ""),
        "",
        "WHERE VISITS CAME FROM",
        f"  Referrers:   {_top(this.referrers)}",
        f"  First pages: {_top(this.landing_pages)}",
        "",
        "WHERE PEOPLE STOP",
        "  How far new users have got so far, by the week they signed up:",
        *_table([(f"  {label}", this.funnel[i], last.funnel[i]) for i, (_, label) in enumerate(FUNNEL_STEPS)]),
        f"  Last page of each visit: {_top(this.exit_pages)}",
        f"  Single-page visits: {this.single_page_visits} of {this.visits}{_share(this.single_page_visits, this.visits)}",
        f"  Visits that reached the login page: {this.login_visits},"
        f" of which {this.login_visits_completed} logged in or signed up"
        f"{_share(this.login_visits_completed, this.login_visits)}",
        f"  Visits with a wrong email or password: {this.failed_login_visits},"
        f" of which {this.failed_login_visits_recovered} then logged in or signed up"
        f"{_share(this.failed_login_visits_recovered, this.failed_login_visits)}",
        "",
        "COMING BACK",
        f"  Last week's new users who came back: {this.returning} of {this.previous_signups}"
        f"{_share(this.returning, this.previous_signups)}",
    ]
    if this.flagged_users:
        lines.append("  Especially active or fast users:")
        for user in this.flagged_users:
            lines.append(
                f"    {user.user_id[:8]}: {user.votes} votes, {user.visits} visits - {'; '.join(user.reasons)}"
            )
    else:
        lines.append("  Especially active or fast users: none")
    lines += [
        "",
        "VOTING ECONOMY",
        f"  Profiles submitted: {this.profiles_submitted} (last week {last.profiles_submitted})",
        f"  Votes: {this.votes} cast. Paid with karma: {this.votes_paid_with_karma}"
        f" ({this.karma_spent} karma). Paid with credits: {this.votes_paid_with_credits}."
        f" Free: {this.free_votes}.",
        f"  The pool right now: {pool.in_pool} profiles, {pool.ready} with a ready result, {pool.waiting} waiting",
    ]
    if pool.waiting:
        median = f"{pool.median_days_waiting:.1f}" if pool.median_days_waiting is not None else "?"
        lines.append(
            f"  Waiting profiles: median {median} days since submitting;"
            f" {pool.waiting_without_votes_this_week} got no votes this week"
        )
    for section in sections:
        lines += ["", section.title.upper()]
        if section.note:
            lines.append(f"  {section.note}")
        lines += _table(section.rows)
        lines += [f"  {line}" for line in section.lines]
    lines += ["", "SERVER ERRORS", *_server_error_lines(list(server_errors))]
    lines += ["", "EMAILS TO YOU", f"  {_unsent_line(unsent)}"]
    lines += ["", f"Generated {now.astimezone(REPORT_TIMEZONE):%a %b %d %Y, %H:%M} Pacific."]
    return "\n".join(lines)


def build_report(session: Session, week: Week, now: datetime, include_internal: bool = False) -> str:
    exclusions = Exclusions() if include_internal else load_exclusions(session, exclusion_emails())
    this = build_week(session, week, exclusions)
    last = build_week(session, week.previous, exclusions)
    sections = build_sections(session, week.start, week.end, exclusions.user_ids, now)
    return format_report(
        this,
        last,
        pool_snapshot(session, now, week),
        would_pay(session, exclusions),
        now,
        include_internal,
        sections,
        unsent_counts(session, week.start, week.end),
        group_errors(errors_between(session, week.start, week.end)),
    )


def _parse_week(value: str, now: datetime) -> Week:
    today = local_today(now)
    if value == "this":
        return week_containing(today)
    if value == "last":
        return week_containing(today).previous
    return week_containing(date.fromisoformat(value))


def main(argv: list[str] | None = None) -> None:
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    from app.db import engine

    parser = argparse.ArgumentParser(description="The weekly usage report.")
    parser.add_argument("--week", default="last", help='"last" (default), "this", or any date in the week, YYYY-MM-DD')
    parser.add_argument("--include-internal", action="store_true", help="keep the site owner's own use in")
    parser.add_argument("--send", action="store_true", help="email it to REPORT_EMAIL_TO as well as printing it")
    args = parser.parse_args(argv)

    now = datetime.now(timezone.utc)
    week = _parse_week(args.week, now)
    with Session(engine) as session:
        report = build_report(session, week, now, include_internal=args.include_internal)
    print(report)

    if args.send:
        to = os.environ.get("REPORT_EMAIL_TO") or os.environ.get("CONTACT_EMAIL_TO")
        if not to:
            raise SystemExit("Set REPORT_EMAIL_TO (or CONTACT_EMAIL_TO) to send the report")
        mailer.send_email(to, f"[Profile Lab] Weekly report: {week.label}", report)


if __name__ == "__main__":
    main()
