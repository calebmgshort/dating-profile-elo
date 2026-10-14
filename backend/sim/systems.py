"""Rating systems under test. Each one only sees the votes, never the truth."""
import math

from app.elo import (
    _LOGISTIC_RATE,
    INITIAL_RATING_DEVIATION,
    STARTING_ELO,
    _impact_factor,
    expected_score,
    update_ratings,
    update_ratings_draw,
)

DEFAULT_TASTE_SPREAD = 150.0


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


class VoterAwareGlicko(RatingSystem):
    """Glicko-1, but each voter's combined influence on a photo is capped.

    A voter's votes on photo p measure *their own* opinion of p, which differs
    from the crowd's average by their taste - spread tau. Repeat votes from
    them sharpen our estimate of their opinion, but can never pin down the
    crowd's opinion to better than +/- tau. So, per (photo, voter):

        I     = sum of 1/d^2 over that voter's votes on the photo
                (the information Glicko would normally credit them with)
        f(I)  = I / (1 + tau^2 * I)
                (what that information is really worth about the crowd's
                opinion: ~I for a single vote, never more than 1/tau^2)

    Each new vote is weighted by how much it raises f, relative to the 1/d^2
    plain Glicko would give it:

        w   = (f(I + 1/d^2) - f(I)) / (1/d^2)        (between 0 and 1)
        RD' = sqrt(1 / (1/RD^2 + w/d^2))
        r'  = r + q * RD'^2 * g(RD_opponent) * w * (actual_score - E)

    With w = 1 these are exactly the plain Glicko updates in app/elo.py.
    Summed over votes, a photo's precision is 1/350^2 + sum over voters of
    f(I_voter): one voter alone can't shrink RD below ~tau, and n voters
    with many votes each shrink it to ~tau/sqrt(n).
    """

    name = "voter_aware"

    def __init__(self, photo_ids: list[str], taste_spread: float = DEFAULT_TASTE_SPREAD):
        self._taste_spread = taste_spread
        self._ratings = {photo_id: (STARTING_ELO, INITIAL_RATING_DEVIATION) for photo_id in photo_ids}
        self._information: dict[tuple[str, str], float] = {}

    def _capped(self, information: float) -> float:
        return information / (1 + self._taste_spread**2 * information)

    def _update_one_side(self, voter_id, photo_id, opponent_id, actual_score):
        rating, rating_deviation = self._ratings[photo_id]
        opponent_rating, opponent_rating_deviation = self._ratings[opponent_id]
        impact = _impact_factor(opponent_rating_deviation)
        predicted_score = expected_score(rating, opponent_rating, opponent_rating_deviation)
        variance = 1 / (_LOGISTIC_RATE**2 * impact**2 * predicted_score * (1 - predicted_score))

        information = self._information.get((photo_id, voter_id), 0.0)
        gain = 1 / variance
        weight = (self._capped(information + gain) - self._capped(information)) / gain

        new_rating_deviation = math.sqrt(1 / (1 / rating_deviation**2 + weight / variance))
        new_rating = rating + _LOGISTIC_RATE * new_rating_deviation**2 * impact * weight * (actual_score - predicted_score)
        return (new_rating, new_rating_deviation), information + gain

    def record_vote(self, voter_id: str, winner_id: str, loser_id: str, draw: bool = False) -> None:
        # Both sides are computed from the pre-vote state, as in app/elo.py.
        winner_score, loser_score = (0.5, 0.5) if draw else (1.0, 0.0)
        new_winner, winner_information = self._update_one_side(voter_id, winner_id, loser_id, winner_score)
        new_loser, loser_information = self._update_one_side(voter_id, loser_id, winner_id, loser_score)
        self._ratings[winner_id], self._ratings[loser_id] = new_winner, new_loser
        self._information[(winner_id, voter_id)] = winner_information
        self._information[(loser_id, voter_id)] = loser_information

    def estimate(self, photo_id: str) -> tuple[float, float]:
        return self._ratings[photo_id]


SYSTEMS = {system.name: system for system in (CurrentGlicko, VoterAwareGlicko)}


def make_system(name: str, photo_ids: list[str], taste_spread: float | None = None) -> RatingSystem:
    """taste_spread is the system's *assumed* tau, which may differ from the
    simulated world's real one; only voter-aware systems use it."""
    if name == VoterAwareGlicko.name and taste_spread is not None:
        return VoterAwareGlicko(photo_ids, taste_spread)
    return SYSTEMS[name](photo_ids)
