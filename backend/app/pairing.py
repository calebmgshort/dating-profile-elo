"""Choosing the next pair for a voter from the database. The ranking itself
lives in app.matchmaking; this module gathers the candidates and the facts
it needs about them."""
import random
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, col, select

from sqlalchemy import func

from app.allocation import can_pay_for_a_vote, paid_votes_by, pays_for_vote_by
from app.matchmaking import Candidate, pick_opponent, pick_subject, target_rating_deviation
from app.models import SUBMITTED, Comparison, Profile, VoterProfileInformation

# Someone counts as an active voter if they've voted within this window.
# The number of active voters sets how certain a profile can realistically
# get, and so when its result counts as ready.
ACTIVE_VOTER_WINDOW = timedelta(days=30)

_rng = random.Random()


def votable_profiles(session: Session, voter_id: str) -> list[Profile]:
    """Submitted profiles that aren't the voter's own. Variants of the same
    person are deliberately allowed to meet: that pair answers "which version
    of them works better" directly."""
    return [
        profile
        for profile in session.exec(select(Profile).where(Profile.status == SUBMITTED)).all()
        if profile.owner_id != voter_id
    ]


def active_voter_ids(session: Session) -> set[str]:
    cutoff = datetime.now(timezone.utc) - ACTIVE_VOTER_WINDOW
    return set(session.exec(select(Comparison.voter_id).where(col(Comparison.created_at) >= cutoff)).all())


def ready_target(profile: Profile, active_voters: set[str]) -> float:
    """The RD at which this profile's result counts as ready: depends on
    how many active voters other than its owner could vote on it."""
    return target_rating_deviation(len(active_voters - {profile.owner_id}))


def _as_utc(moment: datetime) -> datetime:
    # SQLite hands datetimes back without a timezone; they were stored as UTC.
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def waiting_seconds(session: Session, profiles: list[Profile], now: datetime) -> dict[str, float]:
    """For each funded profile, the seconds since it was last the subject of
    a vote, or since it was submitted if it never has been."""
    funded = [profile for profile in profiles if can_pay_for_a_vote(profile)]
    if not funded:
        return {}
    last_vote = dict(
        session.exec(
            select(Comparison.subject_id, func.max(Comparison.created_at))
            .where(col(Comparison.subject_id).in_([profile.id for profile in funded]))
            .group_by(Comparison.subject_id)
        ).all()
    )
    waits = {}
    for profile in funded:
        since = last_vote.get(profile.id) or profile.submitted_at or profile.created_at
        waits[profile.id] = max((now - _as_utc(since)).total_seconds(), 0.0)
    return waits


def pick_pair(session: Session, voter_id: str) -> tuple[Profile, Profile] | None:
    """(subject, opponent) for this voter via app.matchmaking, never a pair
    they've already compared, or None if there's nothing left to show them.
    Only this voter's own past votes rule a pair out: one person's view of a
    pair says little about the crowd's, so others should still weigh in."""
    profiles = votable_profiles(session, voter_id)
    if len(profiles) < 2:
        return None
    by_id = {profile.id: profile for profile in profiles}

    compared = {
        frozenset(pair)
        for pair in session.exec(
            select(Comparison.winner_id, Comparison.loser_id).where(Comparison.voter_id == voter_id)
        ).all()
    }
    partners = {
        profile_id: [other for other in by_id if other != profile_id and frozenset((profile_id, other)) not in compared]
        for profile_id in by_id
    }

    information = {
        row.profile_id: row.information
        for row in session.exec(
            select(VoterProfileInformation).where(VoterProfileInformation.voter_id == voter_id)
        ).all()
    }
    waits = waiting_seconds(session, profiles, datetime.now(timezone.utc))
    # A funded profile this voter has already given their share of paid
    # votes is free for them, so its allocation goes to other voters.
    paid_by_voter = paid_votes_by(session, voter_id, list(waits))
    active_voters = active_voter_ids(session) | {voter_id}

    def candidate(profile: Profile) -> Candidate:
        return Candidate(
            id=profile.id,
            rating=profile.elo,
            rating_deviation=profile.rating_deviation,
            voter_information=information.get(profile.id, 0.0),
            funding=profile.funding if pays_for_vote_by(profile, paid_by_voter.get(profile.id, 0)) else None,
            waiting_seconds=waits.get(profile.id, 0.0),
            target_rating_deviation=ready_target(profile, active_voters),
        )

    subjects = [candidate(by_id[profile_id]) for profile_id, others in partners.items() if others]
    if not subjects:
        return None
    subject = pick_subject(subjects, _rng)
    opponent = pick_opponent(subject, [candidate(by_id[other]) for other in partners[subject.id]], _rng)
    return by_id[subject.id], by_id[opponent.id]
