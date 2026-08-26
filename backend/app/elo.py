"""Glicko-1 rating system: Elo plus a per-photo rating deviation (RD), a real
measure of uncertainty that shrinks as comparisons accumulate.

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


def _update_one_side(rating, rating_deviation, opponent_rating, opponent_rating_deviation, actual_score):
    """Updates one player's (rating, RD) after a single game.   (paper, "Step 3")

        d^2 = 1 / (q^2 * g(RD_opponent)^2 * E * (1 - E))
        RD' = sqrt(1 / (1/RD^2 + 1/d^2))
        r'  = r + q * RD'^2 * g(RD_opponent) * (actual_score - E)
    """
    impact = _impact_factor(opponent_rating_deviation)
    predicted_score = expected_score(rating, opponent_rating, opponent_rating_deviation)

    # d^2: how much new information this one game provides (in RD^2 units) —
    # largest for a close, uncertain result (E near 0.5), smallest for a
    # predictable blowout (E near 0 or 1).
    variance = 1 / (_LOGISTIC_RATE**2 * impact**2 * predicted_score * (1 - predicted_score))

    # RD': combine old uncertainty with this game's new information
    # (1/variance is a "precision"; precisions add — same trick as combining
    # independent measurement errors: https://en.wikipedia.org/wiki/Inverse-variance_weighting).
    new_rating_deviation = math.sqrt(1 / (1 / rating_deviation**2 + 1 / variance))
    # r': move the rating by the "surprise" (actual - predicted), scaled by
    # how much we're still allowed to move (new RD^2) and by impact.
    new_rating = rating + _LOGISTIC_RATE * new_rating_deviation**2 * impact * (actual_score - predicted_score)
    return new_rating, new_rating_deviation


def update_ratings(
    winner_rating: float, winner_rating_deviation: float,
    loser_rating: float, loser_rating_deviation: float,
) -> tuple[float, float, float, float]:
    """Applies the Step 3 update above to both sides of one comparison."""
    new_winner_rating, new_winner_rd = _update_one_side(
        winner_rating, winner_rating_deviation, loser_rating, loser_rating_deviation, actual_score=1.0
    )
    new_loser_rating, new_loser_rd = _update_one_side(
        loser_rating, loser_rating_deviation, winner_rating, winner_rating_deviation, actual_score=0.0
    )
    return new_winner_rating, new_winner_rd, new_loser_rating, new_loser_rd


def update_ratings_draw(
    rating_a: float, rating_deviation_a: float,
    rating_b: float, rating_deviation_b: float,
) -> tuple[float, float, float, float]:
    """Applies the Step 3 update above to both sides of a drawn comparison
    (actual_score = 0.5 for both, rather than 1.0/0.0)."""
    new_a_rating, new_a_rd = _update_one_side(
        rating_a, rating_deviation_a, rating_b, rating_deviation_b, actual_score=0.5
    )
    new_b_rating, new_b_rd = _update_one_side(
        rating_b, rating_deviation_b, rating_a, rating_deviation_a, actual_score=0.5
    )
    return new_a_rating, new_a_rd, new_b_rating, new_b_rd


def confidence_margin(rating_deviation: float) -> float:
    """~95% confidence interval half-width: rating +/- (1.96 * RD).

    Not from the Glicko paper itself - RD is defined as a standard deviation,
    and 1.96 standard deviations is the standard way to get ~95% coverage
    from one (https://en.wikipedia.org/wiki/Standard_score)."""
    return CONFIDENCE_INTERVAL_STD_DEVS * rating_deviation
