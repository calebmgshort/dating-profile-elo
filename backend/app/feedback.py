"""Feedback reputation and which profile the feedback queue shows next
(docs/design/feedback-reputation.md).

Each owner's `standing` is a give-to-get ratio over the last WINDOW:

    given    = feedback they wrote, HELPFUL_WEIGHT each if marked helpful, else 1
    received = feedback on any of their profiles
    standing = (given + BASE) / (received + 1)

The queue serves the owner with the highest standing first, then their
profile with the least feedback. Standing is never shown to anyone."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, col, func, select

from app.models import SUBMITTED, Feedback, FeedbackSkip, Profile, User

# Decision F1: starting values, to revisit once there's real data.
BASE = 1
HELPFUL_WEIGHT = 2
# Decision F2.
WINDOW = timedelta(days=30)
SKIP_PERIOD = timedelta(days=7)

# Far beyond honest use; stops scripts.
DAILY_LIMIT = 30
MAX_LENGTH = 2000

# Said on /how-it-works, the queue's empty state and the feedback pages.
PUBLIC_RULE = (
    "Every profile gets feedback. People who give feedback, especially feedback owners find "
    "helpful, get feedback on their own profiles sooner."
)


def _utc(moment: datetime) -> datetime:
    """SQLite hands datetimes back without a time zone; they're all UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


@dataclass
class Standing:
    given: float
    received: int

    @property
    def value(self) -> float:
        return (self.given + BASE) / (self.received + 1)


def standings(session: Session, owner_ids: set[str], now: datetime) -> dict[str, Standing]:
    """Each owner's standing: two grouped counts over the window."""
    if not owner_ids:
        return {}
    since = now - WINDOW
    given: Counter = Counter()
    for writer_id, helpful_at in session.exec(
        select(Feedback.writer_id, Feedback.helpful_at).where(
            col(Feedback.writer_id).in_(owner_ids), Feedback.created_at >= since
        )
    ).all():
        given[writer_id] += HELPFUL_WEIGHT if helpful_at is not None else 1
    received = dict(
        session.exec(
            select(Profile.owner_id, func.count())
            .join(Feedback, col(Feedback.profile_id) == col(Profile.id))
            .where(col(Profile.owner_id).in_(owner_ids), Feedback.created_at >= since)
            .group_by(Profile.owner_id)
        ).all()
    )
    return {owner_id: Standing(given[owner_id], received.get(owner_id, 0)) for owner_id in owner_ids}


def next_profile(session: Session, giver: User, now: datetime) -> Profile | None:
    """The profile the feedback queue shows `giver` next, or None if there's
    nothing left for them."""
    already = select(Feedback.profile_id).where(Feedback.writer_id == giver.id)
    skipped = select(FeedbackSkip.profile_id).where(
        FeedbackSkip.giver_id == giver.id, FeedbackSkip.skipped_at > now - SKIP_PERIOD
    )
    candidates = session.exec(
        select(Profile)
        .join(User, col(User.id) == col(Profile.owner_id))
        .where(
            Profile.status == SUBMITTED,
            Profile.owner_id != giver.id,
            col(User.suspended_at).is_(None),
            col(Profile.id).not_in(already),
            col(Profile.id).not_in(skipped),
        )
    ).all()
    if not candidates:
        return None

    owner_ids = {profile.owner_id for profile in candidates}
    standing = standings(session, owner_ids, now)
    # Ties between owners go to whoever has waited longest since their last
    # feedback, or since they first submitted if they've had none.
    last_received = dict(
        session.exec(
            select(Profile.owner_id, func.max(Feedback.created_at))
            .join(Feedback, col(Feedback.profile_id) == col(Profile.id))
            .where(col(Profile.owner_id).in_(owner_ids))
            .group_by(Profile.owner_id)
        ).all()
    )
    first_submitted: dict[str, datetime] = {}
    for profile in candidates:
        submitted = _utc(profile.submitted_at or profile.created_at)
        if profile.owner_id not in first_submitted or submitted < first_submitted[profile.owner_id]:
            first_submitted[profile.owner_id] = submitted

    def waiting_since(owner_id: str) -> datetime:
        last = last_received.get(owner_id)
        return _utc(last) if last is not None else first_submitted[owner_id]

    owner_id = min(owner_ids, key=lambda o: (-standing[o].value, waiting_since(o), o))

    theirs = [profile for profile in candidates if profile.owner_id == owner_id]
    counts = dict(
        session.exec(
            select(Feedback.profile_id, func.count())
            .where(col(Feedback.profile_id).in_([p.id for p in theirs]))
            .group_by(Feedback.profile_id)
        ).all()
    )
    return min(
        theirs,
        key=lambda p: (counts.get(p.id, 0), _utc(p.submitted_at or p.created_at), p.id),
    )
