"""Glicko-1 rating system: Elo plus a per-profile rating deviation (RD), a real
measure of uncertainty that shrinks as comparisons accumulate - extended so
that each voter's combined influence on a profile is capped, since voters'
tastes differ (update_ratings_voter_aware).

Reference (the source of every formula below, using its own notation):
  Mark Glickman, "The Glicko System" - http://www.glicko.net/glicko/glicko.pdf
Background reading:
  https://en.wikipedia.org/wiki/Glicko_rating_system
  https://en.wikipedia.org/wiki/Standard_score  (for the 1.96 in confidence_margin)

Each function's docstring gives the paper's equation (paper symbols: r/RD for
rating/rating deviation, q, g(RD), E, d^2) next to the code, so the two can be
cross-referenced directly instead of taking the translation on faith.
"""
import math
from dataclasses import dataclass

STARTING_ELO = 1500.0
INITIAL_RATING_DEVIATION = 350.0  # the paper's suggested starting RD for a new, unrated player
CONFIDENCE_INTERVAL_STD_DEVS = 1.96  # standard deviations covering ~95% of a normal distribution

# q = ln(10) / 400                                          (paper, "Step 1")
# The logistic curve's rate parameter, in natural-log terms: converts a gap
# on Elo's familiar base-10/400-point scale into the units the surrounding
# calculus (RD updates, variance) is derived in.
_LOGISTIC_RATE = math.log(10) / 400


def _impact_factor(rating_deviation: float) -> float:
    """g(RD) = 1 / sqrt(1 + 3*q^2*RD^2 / pi^2)                (paper, "Step 2")

    How much weight a result against this opponent should carry: discounted
    toward 0 the less certain we are of the opponent's own rating (high RD),
    full weight (1) once their RD is 0."""
    return 1 / math.sqrt(1 + 3 * _LOGISTIC_RATE**2 * rating_deviation**2 / math.pi**2)


def expected_score(rating: float, opponent_rating: float, opponent_rating_deviation: float) -> float:
    """E = 1 / (1 + 10^(-g(RD_opponent) * (r - r_opponent) / 400))   (paper, "Step 2")

    Same win-probability curve as plain Elo, except the rating gap is
    shrunk by g(RD_opponent) when the opponent's own rating is uncertain."""
    impact = _impact_factor(opponent_rating_deviation)
    return 1 / (1 + 10 ** (-impact * (rating - opponent_rating) / 400))


# tau: how far one voter's taste typically differs from the crowd's average,
# in rating points. Nobody knows the real value yet; backend/sim shows that
# guessing too high only makes confidence ranges a bit wider than needed,
# while guessing too low drifts back toward plain Glicko's overconfidence,
# so this errs on the high side. Revisit once real votes can estimate it.
VOTER_TASTE_SPREAD = 150.0


def voter_precision(voter_information: float, taste_spread: float) -> float:
    """f(I) = I / (1 + tau^2 * I)

    I is the information (sum of 1/d^2) one voter's votes on a profile carry
    about *their own* opinion of it. Their opinion differs from the crowd's
    by their taste (spread tau), so what it's really worth about the crowd's
    opinion is f(I): about I for a single vote, but never more than 1/tau^2
    however many times they vote. Not from the Glicko paper - this is the
    standard way independent errors combine (variances add: 1/I + tau^2)."""
    return voter_information / (1 + taste_spread**2 * voter_information)


def vote_weight(voter_information: float, game_information: float, taste_spread: float) -> float:
    """w = (f(I + 1/d^2) - f(I)) / (1/d^2): the share of one vote's
    information 1/d^2 that's new, given how much this voter has already told
    us about this profile (I). 1 for a voter's first vote on a profile, less
    for each repeat; always 1 when taste_spread = 0."""
    return (
        voter_precision(voter_information + game_information, taste_spread)
        - voter_precision(voter_information, taste_spread)
    ) / game_information


def game_information(opponent_rating_deviation: float, predicted_score: float) -> float:
    """1/d^2 = q^2 * g(RD_opponent)^2 * E * (1 - E)            (paper, "Step 3")

    How much one game tells us about a player: most for a close result
    against a well-known opponent, least for a predictable blowout or an
    opponent whose own rating is a guess."""
    impact = _impact_factor(opponent_rating_deviation)
    return _LOGISTIC_RATE**2 * impact**2 * predicted_score * (1 - predicted_score)


def _update_one_side(
    rating, rating_deviation, opponent_rating, opponent_rating_deviation, actual_score,
    voter_information=0.0, taste_spread=0.0,
):
    """Updates one player's (rating, RD) after a single game.   (paper, "Step 3")

        d^2 = 1 / (q^2 * g(RD_opponent)^2 * E * (1 - E))
        RD' = sqrt(1 / (1/RD^2 + w/d^2))
        r'  = r + q * RD'^2 * g(RD_opponent) * w * (actual_score - E)

    w is this vote's weight - our addition, not the paper's. It's the share
    of the vote's information 1/d^2 that's new, given how much this voter
    has already told us about this profile (voter_information):

        w = (f(I + 1/d^2) - f(I)) / (1/d^2)

    A voter's first vote on a profile counts nearly fully, their repeats less
    and less. With taste_spread = 0, w = 1 and this is exactly the paper's
    update. Returns (new rating, new RD, new voter_information).
    """
    impact = _impact_factor(opponent_rating_deviation)
    predicted_score = expected_score(rating, opponent_rating, opponent_rating_deviation)

    # d^2: how much new information this one game provides (in RD^2 units) —
    # largest for a close, uncertain result (E near 0.5), smallest for a
    # predictable blowout (E near 0 or 1).
    information = game_information(opponent_rating_deviation, predicted_score)
    variance = 1 / information
    weight = vote_weight(voter_information, information, taste_spread)

    # RD': combine old uncertainty with this game's new information
    # (1/variance is a "precision"; precisions add — same trick as combining
    # independent measurement errors: https://en.wikipedia.org/wiki/Inverse-variance_weighting).
    new_rating_deviation = math.sqrt(1 / (1 / rating_deviation**2 + weight / variance))
    # r': move the rating by the "surprise" (actual - predicted), scaled by
    # how much we're still allowed to move (new RD^2), by impact, and by
    # how much of this vote is new information.
    new_rating = rating + _LOGISTIC_RATE * new_rating_deviation**2 * impact * weight * (actual_score - predicted_score)
    return new_rating, new_rating_deviation, voter_information + information


def update_ratings(
    winner_rating: float, winner_rating_deviation: float,
    loser_rating: float, loser_rating_deviation: float,
) -> tuple[float, float, float, float]:
    """Applies the paper's Step 3 update to both sides of one comparison,
    ignoring who voted (plain Glicko-1; the welcome-page demo uses this)."""
    new_winner_rating, new_winner_rd, _ = _update_one_side(
        winner_rating, winner_rating_deviation, loser_rating, loser_rating_deviation, actual_score=1.0
    )
    new_loser_rating, new_loser_rd, _ = _update_one_side(
        loser_rating, loser_rating_deviation, winner_rating, winner_rating_deviation, actual_score=0.0
    )
    return new_winner_rating, new_winner_rd, new_loser_rating, new_loser_rd


def update_ratings_draw(
    rating_a: float, rating_deviation_a: float,
    rating_b: float, rating_deviation_b: float,
) -> tuple[float, float, float, float]:
    """Applies the Step 3 update above to both sides of a drawn comparison
    (actual_score = 0.5 for both, rather than 1.0/0.0)."""
    new_a_rating, new_a_rd, _ = _update_one_side(
        rating_a, rating_deviation_a, rating_b, rating_deviation_b, actual_score=0.5
    )
    new_b_rating, new_b_rd, _ = _update_one_side(
        rating_b, rating_deviation_b, rating_a, rating_deviation_a, actual_score=0.5
    )
    return new_a_rating, new_a_rd, new_b_rating, new_b_rd


@dataclass(frozen=True)
class VoterAwareSide:
    """One profile's side of a vote: its rating and RD, plus voter_information -
    how much (sum of 1/d^2) *this voter* has already told us about it."""

    rating: float
    rating_deviation: float
    voter_information: float = 0.0


def update_ratings_voter_aware(
    side_a: VoterAwareSide, side_b: VoterAwareSide, score_a: float,
    taste_spread: float = VOTER_TASTE_SPREAD,
) -> tuple[VoterAwareSide, VoterAwareSide]:
    """The app's rating update: Step 3 with each vote weighted by how much
    new information it adds about the crowd's opinion (see _update_one_side).
    score_a is 1.0 if A won, 0.5 for a draw. Both sides are computed from the
    pre-vote state.

    Summed over votes, a profile's precision (1/RD^2) is 1/350^2 plus f(I) for
    each voter, so one voter alone can't shrink RD below ~tau, and n voters
    with many votes each shrink it to ~tau/sqrt(n). backend/sim checks that
    the resulting 95% ranges hold the truth ~95% of the time."""
    new_a = _update_one_side(
        side_a.rating, side_a.rating_deviation, side_b.rating, side_b.rating_deviation,
        score_a, side_a.voter_information, taste_spread,
    )
    new_b = _update_one_side(
        side_b.rating, side_b.rating_deviation, side_a.rating, side_a.rating_deviation,
        1.0 - score_a, side_b.voter_information, taste_spread,
    )
    return VoterAwareSide(*new_a), VoterAwareSide(*new_b)


def confidence_margin(rating_deviation: float) -> float:
    """~95% confidence interval half-width: rating +/- (1.96 * RD).

    Not from the Glicko paper itself - RD is defined as a standard deviation,
    and 1.96 standard deviations is the standard way to get ~95% coverage
    from one (https://en.wikipedia.org/wiki/Standard_score)."""
    return CONFIDENCE_INTERVAL_STD_DEVS * rating_deviation
