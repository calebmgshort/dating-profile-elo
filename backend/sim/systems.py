"""Rating systems under test. Each one only sees the votes, never the truth."""
from app.elo import INITIAL_RATING_DEVIATION, STARTING_ELO, update_ratings, update_ratings_draw


class RatingSystem:
    name = "base"

    def record_vote(self, voter_id: str, winner_id: str, loser_id: str, draw: bool = False) -> None:
        raise NotImplementedError

    def estimate(self, photo_id: str) -> tuple[float, float]:
        """(rating, rating deviation) for one photo."""
        raise NotImplementedError


class CurrentGlicko(RatingSystem):
    """The app's current system: plain Glicko-1 via app.elo, ignoring who
    cast each vote - the same calls backend/app/main.py makes."""

    name = "current_glicko"

    def __init__(self, photo_ids: list[str]):
        self._ratings = {photo_id: (STARTING_ELO, INITIAL_RATING_DEVIATION) for photo_id in photo_ids}

    def record_vote(self, voter_id: str, winner_id: str, loser_id: str, draw: bool = False) -> None:
        winner_rating, winner_rd = self._ratings[winner_id]
        loser_rating, loser_rd = self._ratings[loser_id]
        update = update_ratings_draw if draw else update_ratings
        new_winner_rating, new_winner_rd, new_loser_rating, new_loser_rd = update(
            winner_rating, winner_rd, loser_rating, loser_rd
        )
        self._ratings[winner_id] = (new_winner_rating, new_winner_rd)
        self._ratings[loser_id] = (new_loser_rating, new_loser_rd)

    def estimate(self, photo_id: str) -> tuple[float, float]:
        return self._ratings[photo_id]


SYSTEMS = {CurrentGlicko.name: CurrentGlicko}
