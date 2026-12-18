"""Rating systems under test. Each one only sees the votes, never the truth."""
from app.elo import (
    INITIAL_RATING_DEVIATION,
    STARTING_ELO,
    VOTER_TASTE_SPREAD,
    VoterAwareSide,
    update_ratings,
    update_ratings_draw,
    update_ratings_voter_aware,
)


class RatingSystem:
    name = "base"

    def record_vote(self, voter_id: str, winner_id: str, loser_id: str, draw: bool = False) -> None:
        raise NotImplementedError

    def estimate(self, photo_id: str) -> tuple[float, float]:
        """(rating, rating deviation) for one photo."""
        raise NotImplementedError

    def voter_information(self, voter_id: str, photo_id: str) -> float:
        """How much this voter's votes have told the system about this photo
        (sum of 1/d^2). Systems that ignore who voted report 0."""
        return 0.0


class CurrentGlicko(RatingSystem):
    """Plain Glicko-1 via app.elo, ignoring who cast each vote. The app
    used this before switching to VoterAwareGlicko; it's kept as the
    baseline that shows why (see tests/test_simulation.py)."""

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


class VoterAwareGlicko(RatingSystem):
    """The voter-aware update the app uses: app.elo.update_ratings_voter_aware,
    which caps each voter's combined influence on a photo (see its docstring)."""

    name = "voter_aware"

    def __init__(self, photo_ids: list[str], taste_spread: float = VOTER_TASTE_SPREAD):
        self._taste_spread = taste_spread
        self._ratings = {photo_id: (STARTING_ELO, INITIAL_RATING_DEVIATION) for photo_id in photo_ids}
        self._information: dict[tuple[str, str], float] = {}

    def _side(self, voter_id: str, photo_id: str) -> VoterAwareSide:
        return VoterAwareSide(*self._ratings[photo_id], self._information.get((photo_id, voter_id), 0.0))

    def record_vote(self, voter_id: str, winner_id: str, loser_id: str, draw: bool = False) -> None:
        new_winner, new_loser = update_ratings_voter_aware(
            self._side(voter_id, winner_id), self._side(voter_id, loser_id),
            score_a=0.5 if draw else 1.0, taste_spread=self._taste_spread,
        )
        for photo_id, side in ((winner_id, new_winner), (loser_id, new_loser)):
            self._ratings[photo_id] = (side.rating, side.rating_deviation)
            self._information[(photo_id, voter_id)] = side.voter_information

    def estimate(self, photo_id: str) -> tuple[float, float]:
        return self._ratings[photo_id]

    def voter_information(self, voter_id: str, photo_id: str) -> float:
        return self._information.get((photo_id, voter_id), 0.0)


SYSTEMS = {system.name: system for system in (CurrentGlicko, VoterAwareGlicko)}


def make_system(name: str, photo_ids: list[str], taste_spread: float | None = None) -> RatingSystem:
    """taste_spread is the system's *assumed* tau, which may differ from the
    simulated world's real one; only voter-aware systems use it."""
    if name == VoterAwareGlicko.name and taste_spread is not None:
        return VoterAwareGlicko(photo_ids, taste_spread)
    return SYSTEMS[name](photo_ids)
