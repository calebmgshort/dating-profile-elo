"""/admin: the admins' (ADMIN_EMAILS) dashboard - how the site is doing,
reports and what they can do about them (docs/design/qualitative-feedback.md,
"Moderation"), accounts, and Contact page messages."""
import statistics
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlmodel import Session, col, func, or_, select

from app.auth import get_current_user
from app.db import begin_write, get_session
from app.admin_stats import build_overview
from app.notifications import notify
from app.models import (
    REPORT_ACTIONED,
    REPORT_DISMISSED,
    NOTIFY_REPORT_DISMISSED,
    NOTIFY_REPORT_WARNED,
    NOTIFY_SUSPENSION,
    NOTIFY_WARNING,
    REPORT_OPEN,
    SUBMITTED,
    Comparison,
    ContactMessage,
    Feedback,
    FeedbackReply,
    GuestVoter,
    Profile,
    Report,
    User,
)
from app.moderation import email_reporters, email_suspended, email_warned, is_admin
from app.profile_views import to_card
from app.reports import _parse_week
from app.analytics import Visit, get_visit, record_event
from app.guest_votes import review_guest, votes_of
from app.schemas import (
    AdminHeldGuest,
    AdminHeldReview,
    AdminHeldReviewResult,
    AdminMessage,
    AdminOverview,
    AdminUserRow,
    AdminUsersPage,
    ReportRead,
    ReportResolve,
)

router = APIRouter(prefix="/admin", tags=["admin"])

# How many resolved reports the "Resolved" tab shows, newest first.
RESOLVED_SHOWN = 100


def get_admin(current_user: User = Depends(get_current_user)) -> User:
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admins only")
    return current_user


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _target_row(session: Session, report: Report) -> Profile | None:
    """The profile the report is about: the reported one, or the one the
    reported feedback was on."""
    if report.target_type == "profile":
        return session.get(Profile, report.target_id)
    feedback = _reported_feedback(session, report)
    return session.get(Profile, feedback.profile_id) if feedback is not None else None


def _reported_feedback(session: Session, report: Report) -> Feedback | None:
    """The feedback entry a feedback or reply report is about."""
    if report.target_type == "feedback":
        return session.get(Feedback, report.target_id)
    if report.target_type == "reply":
        reply = session.get(FeedbackReply, report.target_id)
        return session.get(Feedback, reply.feedback_id) if reply is not None else None
    return None


def _warnings(session: Session, user_id: str) -> int:
    """Warnings given to an account. One warning resolves every open report
    on the same thing at once, so count distinct resolutions."""
    return session.exec(
        select(func.count(func.distinct(Report.resolved_at))).where(
            Report.target_user_id == user_id, Report.action == "warn"
        )
    ).one()


def _report_read(session: Session, report: Report) -> ReportRead:
    reporter = session.get(User, report.reporter_id) if report.reporter_id else None
    target_user = session.get(User, report.target_user_id)
    resolver = session.get(User, report.resolved_by_id) if report.resolved_by_id else None
    row = _target_row(session, report)
    if report.target_type == "reply":
        reply = session.get(FeedbackReply, report.target_id)
        reported_text = reply.text if reply is not None else None
    elif report.target_type == "feedback":
        feedback = session.get(Feedback, report.target_id)
        reported_text = feedback.text if feedback is not None else None
    else:
        reported_text = None
    open_on_target = session.exec(
        select(func.count())
        .select_from(Report)
        .where(
            Report.target_type == report.target_type,
            Report.target_id == report.target_id,
            Report.status == REPORT_OPEN,
        )
    ).one()
    return ReportRead(
        id=report.id,
        created_at=report.created_at,
        text=report.text,
        reporter_username=reporter.username if reporter else None,
        target_type=report.target_type,
        target_id=report.target_id,
        target_user_id=report.target_user_id,
        target_username=target_user.username,
        card=to_card(row, session) if row is not None else None,
        feedback_text=reported_text,
        target_user_suspended=target_user.suspended_at is not None,
        target_user_warnings=_warnings(session, report.target_user_id),
        open_reports_on_target=open_on_target,
        status=report.status,
        action=report.action,
        resolved_by_username=resolver.username if resolver else None,
        resolved_at=report.resolved_at,
        resolution_note=report.resolution_note,
    )


@router.get("/reports", response_model=list[ReportRead])
def list_reports(
    status: Literal["open", "resolved"] = "open",
    session: Session = Depends(get_session),
    admin: User = Depends(get_admin),
):
    """Open reports oldest first, so none waits longest; or the most
    recently resolved ones."""
    if status == "open":
        statement = select(Report).where(Report.status == REPORT_OPEN).order_by(col(Report.created_at))
    else:
        statement = (
            select(Report)
            .where(Report.status != REPORT_OPEN)
            .order_by(col(Report.resolved_at).desc())
            .limit(RESOLVED_SHOWN)
        )
    return [_report_read(session, report) for report in session.exec(statement).all()]


def _get_report(session: Session, report_id: str) -> Report:
    report = session.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


# The longest message an admin can write when resolving a report.
MAX_MESSAGE_LENGTH = 2000


@router.post("/reports/{report_id}/resolve", response_model=ReportRead)
def resolve_report(
    report_id: str,
    body: ReportResolve,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    admin: User = Depends(get_admin),
):
    """Act on a report. It and every other open report about the same thing
    are resolved together.

    - suspend: the account behind it can't log in and nothing it submitted
      is shown, until lifted. It's emailed the admin's message (required).
      Suspending an already resolved report's account still works (another
      look may call for it); someone already suspended isn't emailed again.
    - warn (open reports only): nothing changes, but the account is emailed
      the admin's message (required) as a warning, and each reporter is
      emailed that it was warned.
    - dismiss (open reports only): nothing changes. Each reporter is
      emailed that, with the admin's message if there is one."""
    report = _get_report(session, report_id)
    if body.action in ("dismiss", "warn") and report.status != REPORT_OPEN:
        raise HTTPException(status_code=400, detail="It's already resolved")
    target_user = session.get(User, report.target_user_id)
    message = body.message.strip()
    if len(message) > MAX_MESSAGE_LENGTH:
        raise HTTPException(status_code=400, detail=f"Keep the message to {MAX_MESSAGE_LENGTH} characters")
    now = _now()

    if body.action in ("warn", "suspend") and not message:
        email = {"warn": "warning", "suspend": "suspension"}[body.action]
        raise HTTPException(status_code=400, detail=f"Write a message to go in the {email} email")
    # Each outcome is also a notification (emailed already, just above or
    # below, so the digest leaves it out).
    if body.action == "warn":
        notify(session, target_user.id, NOTIFY_WARNING, report_id=report.id, message=message, emailed=True)
        background_tasks.add_task(email_warned, session.get_bind(), target_user.id, report.id, message)
    if body.action == "suspend":
        if target_user.suspended_at is None:
            target_user.suspended_at = now
            session.add(target_user)
            notify(session, target_user.id, NOTIFY_SUSPENSION, report_id=report.id, message=message, emailed=True)
            background_tasks.add_task(email_suspended, session.get_bind(), target_user.id, report.id, message)

    siblings = session.exec(
        select(Report).where(
            Report.target_type == report.target_type,
            Report.target_id == report.target_id,
            Report.status == REPORT_OPEN,
        )
    ).all()
    resolved = list({report.id: report, **{r.id: r for r in siblings}}.values())
    for each in resolved:
        each.status = REPORT_DISMISSED if body.action == "dismiss" else REPORT_ACTIONED
        each.action = body.action
        each.resolution_note = message or None
        each.resolved_by_id = admin.id
        each.resolved_at = now
        session.add(each)
        if body.action in ("dismiss", "warn") and each.reporter_id is not None:
            notify(
                session,
                each.reporter_id,
                NOTIFY_REPORT_DISMISSED if body.action == "dismiss" else NOTIFY_REPORT_WARNED,
                report_id=each.id,
                message=message if body.action == "dismiss" and message else None,
                emailed=True,
            )
    session.commit()
    if body.action in ("dismiss", "warn"):
        background_tasks.add_task(
            email_reporters,
            session.get_bind(),
            [r.id for r in resolved],
            body.action,
            message if body.action == "dismiss" else "",
        )
    session.refresh(report)
    return _report_read(session, report)


@router.post("/reports/{report_id}/lift-suspension", response_model=ReportRead)
def lift_suspension(
    report_id: str,
    session: Session = Depends(get_session),
    admin: User = Depends(get_admin),
):
    """Undo suspending the account behind the report. The report stays
    resolved."""
    report = _get_report(session, report_id)
    target_user = session.get(User, report.target_user_id)
    if target_user.suspended_at is None:
        raise HTTPException(status_code=400, detail="They aren't suspended")
    target_user.suspended_at = None
    session.add(target_user)
    session.commit()
    return _report_read(session, report)


# ---- the dashboard ----

# How many accounts the Users tab shows at a time, and Contact messages at all.
USERS_PAGE = 50
MESSAGES_SHOWN = 100


@router.get("/overview", response_model=AdminOverview)
def overview(
    week: str = "this",
    include_internal: bool = False,
    session: Session = Depends(get_session),
    admin: User = Depends(get_admin),
):
    """The weekly usage report's numbers for a week ("this", "last" or any
    date in it), the site right now, and the last 30 days day by day. Your
    own use is left out, as in the report, unless include_internal."""
    now = _now()
    try:
        chosen = _parse_week(week, now)
    except ValueError:
        raise HTTPException(status_code=400, detail='week is "this", "last" or a date, YYYY-MM-DD')
    return build_overview(session, chosen, now, include_internal)


def _counts_by(session: Session, column, ids: list[str], *where) -> dict[str, int]:
    rows = session.exec(select(column, func.count()).where(col(column).in_(ids), *where).group_by(column)).all()
    return dict(rows)


@router.get("/users", response_model=AdminUsersPage)
def list_users(
    q: str = "",
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
    admin: User = Depends(get_admin),
):
    """Accounts, newest first, optionally only those whose username or email
    contains q. Deleted accounts are left out."""
    conditions = [col(User.deleted_at).is_(None)]
    if q.strip():
        pattern = f"%{q.strip().lower()}%"
        conditions.append(or_(col(User.username_key).like(pattern), col(User.email).like(pattern)))
    total = session.exec(select(func.count()).select_from(User).where(*conditions)).one()
    users = session.exec(
        select(User).where(*conditions).order_by(col(User.created_at).desc()).offset(offset).limit(USERS_PAGE)
    ).all()
    ids = [user.id for user in users]
    profiles = _counts_by(session, Profile.owner_id, ids, Profile.status == SUBMITTED)
    votes = _counts_by(session, Comparison.voter_id, ids)
    reports = _counts_by(session, Report.target_user_id, ids)
    open_reports = _counts_by(session, Report.target_user_id, ids, Report.status == REPORT_OPEN)
    warnings = {user_id: _warnings(session, user_id) for user_id in ids}
    return AdminUsersPage(
        total=total,
        users=[
            AdminUserRow(
                id=user.id,
                username=user.username,
                email=user.email,
                created_at=user.created_at,
                is_public=user.is_public,
                is_admin=is_admin(user),
                suspended=user.suspended_at is not None,
                deleted=user.deleted_at is not None,
                submitted_profiles=profiles.get(user.id, 0),
                votes_cast=votes.get(user.id, 0),
                karma=user.karma,
                credits=user.credits,
                reports=reports.get(user.id, 0),
                open_reports=open_reports.get(user.id, 0),
                warnings=warnings[user.id],
            )
            for user in users
        ],
    )


@router.get("/messages", response_model=list[AdminMessage])
def list_messages(session: Session = Depends(get_session), admin: User = Depends(get_admin)):
    """The latest Contact page messages, newest first (each was also emailed
    to CONTACT_EMAIL_TO)."""
    messages = session.exec(
        select(ContactMessage).order_by(col(ContactMessage.created_at).desc()).limit(MESSAGES_SHOWN)
    ).all()
    senders = {
        user.id: user
        for user in session.exec(
            select(User).where(col(User.id).in_({m.user_id for m in messages if m.user_id}))
        ).all()
    }
    return [
        AdminMessage(
            id=message.id,
            created_at=message.created_at,
            message=message.message,
            sender_username=senders[message.user_id].username if message.user_id in senders else None,
            reply_to=senders[message.user_id].email if message.user_id in senders else message.contact_email,
            page=message.page,
            user_agent=message.user_agent,
        )
        for message in messages
    ]


# ---- held votes (docs/design/guest-voting.md) ----


@router.get("/held-votes", response_model=list[AdminHeldGuest])
def list_held_votes(session: Session = Depends(get_session), admin: User = Depends(get_admin)):
    """Guests whose held votes failed the trolling checks, oldest first."""
    guests = session.exec(
        select(GuestVoter).where(col(GuestVoter.review_since).is_not(None)).order_by(col(GuestVoter.review_since))
    ).all()
    rows = []
    for guest in guests:
        votes = votes_of(session, guest.id)
        times = [vote.response_ms for vote in votes if vote.response_ms is not None]
        sided = [vote for vote in votes if not vote.draw and vote.shown_first_id is not None]
        user = session.get(User, guest.user_id) if guest.user_id else None
        rows.append(
            AdminHeldGuest(
                guest_id=guest.id,
                user_id=guest.user_id,
                username=user.username if user else None,
                held_votes=len(votes),
                review_since=guest.review_since,
                reasons=guest.review_reasons,
                median_response_ms=int(statistics.median(times)) if times else None,
                shown_first_share=(
                    sum(vote.winner_id == vote.shown_first_id for vote in sided) / len(sided) if sided else None
                ),
            )
        )
    return rows


@router.post("/held-votes/{guest_id}", response_model=AdminHeldReviewResult)
def review_held_votes(
    guest_id: str,
    body: AdminHeldReview,
    session: Session = Depends(get_session),
    admin: User = Depends(get_admin),
    visit: Visit = Depends(get_visit),
):
    """Apply a flagged guest's held votes, as of now and without the checks,
    or discard them. Either way they're gone from the list."""
    begin_write(session)
    guest = session.get(GuestVoter, guest_id)
    if guest is None or guest.review_since is None:
        raise HTTPException(status_code=404, detail="No held votes waiting for review there")
    user_id = guest.user_id
    counts = review_guest(session, guest, apply=body.action == "apply")
    record_event(
        session, visit, "held_votes_reviewed", admin.id,
        action=body.action, voter=user_id or "", applied=counts.applied, dropped=counts.dropped,
    )
    session.commit()
    return AdminHeldReviewResult(applied=counts.applied, dropped=counts.dropped)

