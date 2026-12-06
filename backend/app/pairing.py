"""Choosing the next pair for a voter from the database. The ranking itself
lives in app.matchmaking; this module gathers the candidates and the facts
it needs about them."""
import math
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_
from sqlmodel import Session, col, select

from app.allocation import can_pay_for_a_vote
from app.matchmaking import MAX_TURNS_BEHIND, Candidate, target_rating_deviation
from app.matchmaking import pick_pair as choose_pair
from app.models import SUBMITTED, Comparison, Profile, VoterProfileInformation
from app.moderation import suspended_user_ids

# Someone counts as an active voter if they've voted within this window.
# The number of active voters sets how certain a profile can realistically
# get, and so when its result counts as ready.
ACTIVE_VOTER_WINDOW = timedelta(days=30)

_rng = random.Random()


def votable_profiles(session: Session, voter_id: str) -> list[Profile]:
    """Submitted profiles that aren't the voter's own, nor a suspended
    account's. Variants of the same person are deliberately allowed to
    meet: that pair answers "which version of them works better" directly."""
    left_out = {voter_id} | suspended_user_ids(session)
    return [
        profile
        for profile in session.exec(
            select(Profile).where(Profile.status == SUBMITTED)
        ).all()
        if profile.owner_id not in left_out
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


def votes_since_paid(session: Session, profiles: list[Profile]) -> dict[str, int]:
    """For each funded profile, how many votes have been cast on the site
    since its last paid vote, or since it was submitted if it hasn't had
    one. Matchmaking only needs this up to MAX_TURNS_BEHIND turns of all the
    funded profiles, so it counts no further than that."""
    funded = [profile for profile in profiles if can_pay_for_a_vote(profile)]
    if not funded:
        return {}
    last_paid = dict(
        session.exec(
            select(Comparison.subject_id, func.max(Comparison.created_at))
            .where(
                col(Comparison.subject_id).in_([profile.id for profile in funded]),
                or_(col(Comparison.karma_charged) > 0, col(Comparison.credits_charged) > 0),
            )
            .group_by(Comparison.subject_id)
        ).all()
    )
    limit = math.ceil(MAX_TURNS_BEHIND * len(funded)) + 1
    recent = [
        _as_utc(moment)
        for moment in session.exec(
            select(Comparison.created_at).order_by(col(Comparison.created_at).desc()).limit(limit)
        ).all()
    ]
    counts = {}
    for profile in funded:
        since = _as_utc(last_paid.get(profile.id) or profile.submitted_at or profile.created_at)
        counts[profile.id] = sum(1 for moment in recent if moment > since)
    return counts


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
    information = {
        row.profile_id: row.information
        for row in session.exec(
            select(VoterProfileInformation).where(VoterProfileInformation.voter_id == voter_id)
        ).all()
    }
    since_paid = votes_since_paid(session, profiles)
    active_voters = active_voter_ids(session) | {voter_id}

    candidates = [
        Candidate(
            id=profile.id,
            rating=profile.elo,
            rating_deviation=profile.rating_deviation,
            voter_information=information.get(profile.id, 0.0),
            funding=profile.funding if can_pay_for_a_vote(profile) else None,
            votes_since_paid=since_paid.get(profile.id, 0),
            target_rating_deviation=ready_target(profile, active_voters),
        )
        for profile in profiles
    ]
    pair = choose_pair(candidates, compared, _rng)
    if pair is None:
        return None
    subject, opponent = pair
    return by_id[subject.id], by_id[opponent.id]
