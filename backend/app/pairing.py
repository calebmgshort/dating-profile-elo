import random

from sqlmodel import Session, select

from app.models import Comparison, Photo


def pick_uncompared_pair(session: Session) -> tuple[Photo, Photo] | None:
    photos = session.exec(select(Photo)).all()
    if len(photos) < 2:
        return None

    by_id = {photo.id: photo for photo in photos}
    candidates = list(by_id.keys())
    random.shuffle(candidates)

    for anchor_id in candidates:
        compared_rows = session.exec(
            select(Comparison.winner_id, Comparison.loser_id).where(
                (Comparison.winner_id == anchor_id) | (Comparison.loser_id == anchor_id)
            )
        ).all()
        already = {other for pair in compared_rows for other in pair if other != anchor_id}
        remaining = [pid for pid in by_id if pid != anchor_id and pid not in already]
        if remaining:
            return by_id[anchor_id], by_id[random.choice(remaining)]

    return None
