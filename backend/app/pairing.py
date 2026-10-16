"""Choosing the next pair for a voter from the database. The ranking itself
lives in app.matchmaking; this module gathers the candidates and the facts
it needs about them."""
import random
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, col, select

from app.matchmaking import Candidate, pick_opponent, pick_subject, target_rating_deviation
from app.models import SUBMITTED, Comparison, Profile, User, VoterProfileInformation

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
    owner_ids = {profile.owner_id for profile in profiles}
    karma = {
        user.id: user.karma for user in session.exec(select(User).where(col(User.id).in_(owner_ids))).all()
    }
    active_voters = active_voter_ids(session) | {voter_id}

    def candidate(profile: Profile) -> Candidate:
        return Candidate(
            id=profile.id,
            rating=profile.elo,
            rating_deviation=profile.rating_deviation,
            voter_information=information.get(profile.id, 0.0),
            in_karma_tier=profile.is_active and karma.get(profile.owner_id, 0) >= 1,
            target_rating_deviation=ready_target(profile, active_voters),
        )

    subjects = [candidate(by_id[profile_id]) for profile_id, others in partners.items() if others]
    if not subjects:
        return None
    subject = pick_subject(subjects, _rng)
    opponent = pick_opponent(subject, [candidate(by_id[other]) for other in partners[subject.id]], _rng)
    return by_id[subject.id], by_id[opponent.id]
