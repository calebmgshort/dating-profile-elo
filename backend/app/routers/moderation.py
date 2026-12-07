"""Reporting (docs/design/qualitative-feedback.md, section 6). Admins see
the reports in app.routers.admin."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlmodel import Session, col, func, select

from app.analytics import Visit, get_visit, record_event
from app.auth import get_current_user
from app.db import get_session
from app.models import REPORT_OPEN, SUBMITTED, Feedback, FeedbackReply, Profile, Report, User
from app.moderation import email_report
from app.schemas import ReportCreate

router = APIRouter(tags=["moderation"])

MAX_REPORT_LENGTH = 2000

# Plenty for anyone reporting in good faith; stops one account flooding the
# admins' inbox.
REPORT_RATE_LIMIT = 20
RATE_LIMIT_WINDOW = timedelta(hours=1)


def _since_window() -> datetime:
    return datetime.now(timezone.utc) - RATE_LIMIT_WINDOW


def _target_user_id(session: Session, target_type: str, target_id: str, reporter: User) -> str | None:
    """Whose the target is, if it's something the reporter can report: a
    submitted profile, a live account, or feedback on one of the reporter's
    own profiles, or the other person's reply in one of the reporter's
    threads (only the owner and the writer ever see feedback)."""
    if target_type == "feedback":
        feedback = session.get(Feedback, target_id)
        if feedback is None or feedback.text is None:
            return None
        profile = session.get(Profile, feedback.profile_id)
        return feedback.writer_id if profile.owner_id == reporter.id else None
    if target_type == "reply":
        # By the other person in the thread: they're the only one who sees it.
        reply = session.get(FeedbackReply, target_id)
        if reply is None or reply.text is None or reply.author_id == reporter.id:
            return None
        feedback = session.get(Feedback, reply.feedback_id)
        profile = session.get(Profile, feedback.profile_id)
        return reply.author_id if reporter.id in (profile.owner_id, feedback.writer_id) else None
    if target_type == "profile":
        profile = session.get(Profile, target_id)
        return profile.owner_id if profile is not None and profile.status == SUBMITTED else None
    user = session.get(User, target_id)
    return user.id if user is not None and user.deleted_at is None else None


@router.post("/reports", status_code=204)
def create_report(
    body: ReportCreate,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """Report a profile, a user (their username), feedback on your own
    profile, or a reply to you in a thread. It changes nothing by
    itself: only an admin's suspension takes anyone out of sight. Reporting
    the same thing again while the first report is open does nothing."""
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Please say what's wrong")
    if len(text) > MAX_REPORT_LENGTH:
        raise HTTPException(status_code=400, detail=f"Please keep it under {MAX_REPORT_LENGTH} characters")

    target_user_id = _target_user_id(session, body.target_type, body.target_id, current_user)
    if target_user_id is None:
        raise HTTPException(status_code=404, detail="Nothing to report there")
    if target_user_id == current_user.id:
        raise HTTPException(status_code=400, detail="You can't report your own account")

    already = session.exec(
        select(Report).where(
            Report.reporter_id == current_user.id,
            Report.target_type == body.target_type,
            Report.target_id == body.target_id,
            Report.status == REPORT_OPEN,
        )
    ).first()
    if already is not None:
        return Response(status_code=204)

    recent = session.exec(
        select(func.count())
        .select_from(Report)
        .where(Report.reporter_id == current_user.id, col(Report.created_at) > _since_window())
    ).one()
    if recent >= REPORT_RATE_LIMIT:
        raise HTTPException(status_code=429, detail="That's a lot of reports at once. Please try again later.")

    report = Report(
        reporter_id=current_user.id,
        target_type=body.target_type,
        target_id=body.target_id,
        target_user_id=target_user_id,
        text=text,
    )
    session.add(report)
    record_event(session, visit, "report_sent", current_user.id, target_type=body.target_type)
    session.commit()
    background_tasks.add_task(email_report, session.get_bind(), report.id)
    return Response(status_code=204)
