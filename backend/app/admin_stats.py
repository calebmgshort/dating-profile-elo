"""What the admin dashboard (/admin) shows: the weekly usage report's numbers
(app.reports) as data instead of text, the site as it is right now, and a
day-by-day trend."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, col, func, select

from app.models import REPORT_OPEN, SUBMITTED, Comparison, ContactMessage, Event, Profile, Report, User
from app.email_retry import unsent_counts
from app.server_errors import errors_between, group_errors
from app.feedback_metrics import build_sections
from app.reports import (
    FUNNEL_STEPS,
    PAYMENTS_TRIGGER_OPT_INS,
    PAYMENTS_TRIGGER_PAY_CLICKS,
    REPORT_TIMEZONE,
    TOP,
    Exclusions,
    Week,
    WeekStats,
    _utc,
    as_utc,
    build_week,
    exclusion_emails,
    load_exclusions,
    pool_snapshot,
    would_pay,
)
from app.schemas import (
    AdminServerErrorGroup,
    AdminServerErrors,
    AdminUnsentEmails,
    AdminDay,
    AdminFlaggedUser,
    AdminNow,
    AdminOverview,
    AdminPool,
    AdminRow,
    AdminSection,
    AdminWouldPay,
    AdminWouldPayPerson,
    NamedCount,
)

# How many days the trend chart covers, today included.
TREND_DAYS = 30


# Contact messages and report alerts that couldn't be emailed are shown on
# the overview for this long after they were saved.
UNSENT_SHOWN_FOR = timedelta(days=30)
# Server errors from this long ago are shown on the overview, at most
# ERROR_GROUPS_SHOWN kinds of them.
ERRORS_SHOWN_FOR = timedelta(days=7)
ERROR_GROUPS_SHOWN = 5

def _top(counter: Counter) -> list[NamedCount]:
    return [NamedCount(name=name, count=count) for name, count in counter.most_common(TOP)]


def _usernames(session: Session, ids: set[str]) -> dict[str, str | None]:
    if not ids:
        return {}
    rows = session.exec(select(User.id, User.username).where(col(User.id).in_(ids))).all()
    return dict(rows)


def _now_counts(session: Session) -> AdminNow:
    def count(statement) -> int:
        return session.exec(statement).one()

    live = User.deleted_at.is_(None)
    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)
    return AdminNow(
        users=count(select(func.count()).select_from(User).where(live)),
        public_users=count(select(func.count()).select_from(User).where(live, col(User.is_public))),
        suspended_users=count(select(func.count()).select_from(User).where(live, User.suspended_at.is_not(None))),
        submitted_profiles=count(select(func.count()).select_from(Profile).where(Profile.status == SUBMITTED)),
        votes=count(select(func.count()).select_from(Comparison)),
        open_reports=count(select(func.count()).select_from(Report).where(Report.status == REPORT_OPEN)),
        messages_this_week=count(
            select(func.count()).select_from(ContactMessage).where(ContactMessage.created_at >= week_ago)
        ),
        unsent=AdminUnsentEmails(**vars(unsent_counts(session, now - UNSENT_SHOWN_FOR, now))),
        server_errors=_server_errors(session, now),
    )


def _server_errors(session: Session, now: datetime) -> AdminServerErrors:
    errors = errors_between(session, now - ERRORS_SHOWN_FOR, now)
    groups = group_errors(errors)[:ERROR_GROUPS_SHOWN]
    return AdminServerErrors(total=len(errors), groups=[AdminServerErrorGroup(**vars(g)) for g in groups])


def _trend(session: Session, today: date, exclusions: Exclusions) -> list[AdminDay]:
    """Visitors, signups and votes for each of the last TREND_DAYS Pacific days."""
    first = today - timedelta(days=TREND_DAYS - 1)
    start, end = _utc(first), _utc(today + timedelta(days=1))

    def day_of(moment: datetime) -> date:
        return as_utc(moment).astimezone(REPORT_TIMEZONE).date()

    visitors: dict[date, set[str]] = defaultdict(set)
    signups: Counter = Counter()
    for event in session.exec(
        select(Event).where(
            Event.occurred_at >= start, Event.occurred_at < end, col(Event.name).in_(["page_view", "signup"])
        )
    ).all():
        if exclusions.excludes(event):
            continue
        day = day_of(event.occurred_at)
        if event.name == "signup":
            signups[day] += 1
        elif event.visitor_id:
            visitors[day].add(event.visitor_id)
    votes: Counter = Counter()
    for created_at, voter_id in session.exec(
        select(Comparison.created_at, Comparison.voter_id).where(
            Comparison.created_at >= start, Comparison.created_at < end
        )
    ).all():
        if voter_id not in exclusions.user_ids:
            votes[day_of(created_at)] += 1
    days = [first + timedelta(days=i) for i in range(TREND_DAYS)]
    return [AdminDay(day=day, visitors=len(visitors[day]), signups=signups[day], votes=votes[day]) for day in days]


def _headline(this: WeekStats, last: WeekStats) -> list[AdminRow]:
    rows = [
        ("Visitors (browsers)", this.visitors, last.visitors),
        ("Visits", this.visits, last.visits),
        ("New users", this.signups, last.signups),
        ("Active users (logged in)", this.active_users, last.active_users),
        ("Total users, end of week", this.total_users, last.total_users),
        ("Accounts deleted", this.deleted_users, last.deleted_users),
        ("Votes", this.votes, last.votes),
        ("People who voted", this.voters, last.voters),
        ("Profiles submitted", this.profiles_submitted, last.profiles_submitted),
        ("People who clicked to pay", len(this.pay_clickers), len(last.pay_clickers)),
        ("People who asked to be emailed", len(this.opt_ins), len(last.opt_ins)),
    ]
    return [AdminRow(label=label, this=a, last=b) for label, a, b in rows]


def build_overview(session: Session, week: Week, now: datetime, include_internal: bool) -> AdminOverview:
    exclusions = Exclusions() if include_internal else load_exclusions(session, exclusion_emails())
    this = build_week(session, week, exclusions)
    last = build_week(session, week.previous, exclusions)
    pool = pool_snapshot(session, now, week)
    payers = would_pay(session, exclusions)
    names = _usernames(session, {u.user_id for u in this.flagged_users} | {p.user_id for p in payers})
    clickers = sum(1 for person in payers if person.pay_clicks)
    opt_ins = sum(1 for person in payers if person.opted_in)
    return AdminOverview(
        week_label=this.week.label,
        week_start=week.monday,
        internal_included=include_internal,
        headline=_headline(this, last),
        funnel=[AdminRow(label=label, this=this.funnel[i], last=last.funnel[i]) for i, (_, label) in enumerate(FUNNEL_STEPS)],
        referrers=_top(this.referrers),
        landing_pages=_top(this.landing_pages),
        exit_pages=_top(this.exit_pages),
        visits=this.visits,
        single_page_visits=this.single_page_visits,
        login_visits=this.login_visits,
        login_visits_completed=this.login_visits_completed,
        failed_login_visits=this.failed_login_visits,
        failed_login_visits_recovered=this.failed_login_visits_recovered,
        returning=this.returning,
        previous_signups=this.previous_signups,
        flagged_users=[
            AdminFlaggedUser(
                user_id=user.user_id,
                username=names.get(user.user_id),
                votes=user.votes,
                visits=user.visits,
                median_response_ms=user.median_response_ms,
                reasons=user.reasons,
            )
            for user in this.flagged_users
        ],
        votes_paid_with_karma=this.votes_paid_with_karma,
        karma_spent=this.karma_spent,
        votes_paid_with_credits=this.votes_paid_with_credits,
        free_votes=this.free_votes,
        store_visits=_top(this.store_visits),
        pool=AdminPool(
            in_pool=pool.in_pool,
            ready=pool.ready,
            waiting=pool.waiting,
            median_days_waiting=pool.median_days_waiting,
            waiting_without_votes_this_week=pool.waiting_without_votes_this_week,
        ),
        would_pay=AdminWouldPay(
            clickers=clickers,
            opt_ins=opt_ins,
            clickers_needed=PAYMENTS_TRIGGER_PAY_CLICKS,
            opt_ins_needed=PAYMENTS_TRIGGER_OPT_INS,
            people=[
                AdminWouldPayPerson(
                    user_id=person.user_id,
                    username=names.get(person.user_id),
                    pay_clicks=person.pay_clicks,
                    opted_in=person.opted_in,
                    last_pack=person.packs[-1] if person.packs else None,
                    came_from=person.came_from[-1] if person.came_from else None,
                    at_karma_test_limit=person.at_karma_test_limit,
                )
                for person in payers
            ],
        ),
        now=_now_counts(session),
        trend=_trend(session, now.astimezone(REPORT_TIMEZONE).date(), exclusions),
        sections=[
            AdminSection(
                title=section.title,
                note=section.note,
                rows=[AdminRow(label=label, this=a, last=b) for label, a, b in section.rows],
                lines=section.lines,
            )
            for section in build_sections(session, week.start, week.end, exclusions.user_ids, now)
        ],
    )
