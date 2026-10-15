import random

from sqlmodel import Session, select

from app.models import SUBMITTED, Comparison, Profile


def votable_profiles(session: Session, voter_id: str) -> list[Profile]:
    """Submitted profiles that aren't the voter's own. Variants of the same
    man are deliberately allowed to meet: that pair answers "which version of
    him works better" directly."""
    return [
        profile
        for profile in session.exec(select(Profile).where(Profile.status == SUBMITTED)).all()
        if profile.owner_id != voter_id
    ]


def pick_uncompared_pair(session: Session, voter_id: str) -> tuple[Profile, Profile] | None:
    profiles = votable_profiles(session, voter_id)
    if len(profiles) < 2:
        return None

    by_id = {profile.id: profile for profile in profiles}
    candidates = list(by_id.keys())
    random.shuffle(candidates)

    for anchor_id in candidates:
        # Only this voter's own past votes rule a pair out. One person's view
        # of a pair says little about the crowd's, so other voters should
        # still get to weigh in on it.
        compared_rows = session.exec(
            select(Comparison.winner_id, Comparison.loser_id).where(
                Comparison.voter_id == voter_id,
                (Comparison.winner_id == anchor_id) | (Comparison.loser_id == anchor_id),
            )
        ).all()
        already = {other for pair in compared_rows for other in pair if other != anchor_id}
        remaining = [pid for pid in by_id if pid != anchor_id and pid not in already]
        if remaining:
            return by_id[anchor_id], by_id[random.choice(remaining)]

    return None
