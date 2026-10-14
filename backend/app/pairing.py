import random

from sqlmodel import Session, select

from app.models import Comparison, Photo


def pick_uncompared_pair(session: Session, voter_id: str) -> tuple[Photo, Photo] | None:
    # Voting always requires a logged-in user, so there is always a voter to
    # exclude here - a voter is never shown their own photos, since they can't
    # vote on a pair that includes one.
    photos = [
        photo
        for photo in session.exec(select(Photo)).all()
        if photo.owner_id != voter_id
    ]
    if len(photos) < 2:
        return None

    by_id = {photo.id: photo for photo in photos}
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
