"""Recomputes every photo's rating from scratch by replaying the stored votes
in order. Needed once after switching to the voter-aware update (existing
ratings came from plain Glicko), and again whenever VOTER_TASTE_SPREAD is
changed, so the new value applies to past votes too.

    cd backend && .venv/bin/python -m app.replay

Each comparison's recorded before/after ratings are rewritten to match the
replay, so a photo's history stays consistent with its current rating.
"""
from sqlmodel import Session, col, delete, select

from app.elo import INITIAL_RATING_DEVIATION, STARTING_ELO, VOTER_TASTE_SPREAD, VoterAwareSide, update_ratings_voter_aware
from app.models import Comparison, Photo, VoterPhotoInformation


def recompute_ratings(session: Session, taste_spread: float = VOTER_TASTE_SPREAD) -> int:
    """Returns the number of votes replayed."""
    photos = {photo.id: photo for photo in session.exec(select(Photo)).all()}
    comparisons = session.exec(select(Comparison).order_by(col(Comparison.created_at))).all()

    # Keyed by photo id rather than Photo, since a comparison can outlive one
    # of its photos (see delete_photo) and still counts toward the other.
    ratings: dict[str, tuple[float, float]] = {}
    games_played: dict[str, int] = {}
    information: dict[tuple[str, str], float] = {}

    def side(photo_id: str, voter_id: str) -> VoterAwareSide:
        rating, rating_deviation = ratings.get(photo_id, (STARTING_ELO, INITIAL_RATING_DEVIATION))
        return VoterAwareSide(rating, rating_deviation, information.get((photo_id, voter_id), 0.0))

    for comparison in comparisons:
        winner = side(comparison.winner_id, comparison.voter_id)
        loser = side(comparison.loser_id, comparison.voter_id)
        new_winner, new_loser = update_ratings_voter_aware(
            winner, loser, score_a=0.5 if comparison.draw else 1.0, taste_spread=taste_spread
        )

        comparison.winner_elo_before, comparison.winner_rd_before = winner.rating, winner.rating_deviation
        comparison.loser_elo_before, comparison.loser_rd_before = loser.rating, loser.rating_deviation
        comparison.winner_elo_after, comparison.winner_rd_after = new_winner.rating, new_winner.rating_deviation
        comparison.loser_elo_after, comparison.loser_rd_after = new_loser.rating, new_loser.rating_deviation
        session.add(comparison)

        for photo_id, new_side in ((comparison.winner_id, new_winner), (comparison.loser_id, new_loser)):
            ratings[photo_id] = (new_side.rating, new_side.rating_deviation)
            games_played[photo_id] = games_played.get(photo_id, 0) + 1
            information[(photo_id, comparison.voter_id)] = new_side.voter_information

    for photo_id, photo in photos.items():
        photo.elo, photo.rating_deviation = ratings.get(photo_id, (STARTING_ELO, INITIAL_RATING_DEVIATION))
        photo.games_played = games_played.get(photo_id, 0)
        session.add(photo)

    session.exec(delete(VoterPhotoInformation))
    for (photo_id, voter_id), value in information.items():
        if photo_id in photos:
            session.add(VoterPhotoInformation(photo_id=photo_id, voter_id=voter_id, information=value))

    session.commit()
    return len(comparisons)


if __name__ == "__main__":
    from app.db import engine, init_db

    init_db()
    with Session(engine) as session:
        replayed = recompute_ratings(session)
    print(f"Replayed {replayed} votes.")
