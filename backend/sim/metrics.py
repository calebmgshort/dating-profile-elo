"""How well a rating system's estimates match the world's truth.

Ratings only mean something relative to each other, so before comparing
against the truth, estimates are shifted to have the same average as it.
"""
import math
from dataclasses import dataclass

from app.elo import confidence_margin
from app.matchmaking import TARGET_RATING_DEVIATION

from sim.systems import RatingSystem
from sim.world import World


@dataclass
class Metrics:
    # Fraction of photos whose true score is inside rating +/- 1.96*RD. ~0.95 is right.
    coverage_95: float
    # Root-mean-square of (estimate - truth) / RD. ~1.0 is right; above 1
    # means RD is too small (overconfident), below 1 means too cautious.
    z_rms: float
    # Fraction of photos whose true rank is inside the best/worst rank range
    # the gallery shows. ~0.95 is right.
    rank_coverage: float
    # Spearman rank correlation between estimated and true order. 1 is perfect.
    spearman: float
    # Mean |estimate - truth|, in rating points.
    mean_abs_error: float
    # Fraction of photos whose RD is at or below app.matchmaking's target
    # for this many voters, i.e. whose result is "ready". Higher is better.
    ready_share: float
    # Among photos that have reached the target RD, the mean number of votes
    # they'd been in when they first did. Lower is better: fewer votes for
    # the same certainty. NaN if none has reached it yet.
    votes_to_target: float


def _rank_for_value(all_values: list[float], value: float) -> int:
    # Same rule as _rank_for_elo_value in backend/app/main.py.
    rank = sum(1 for other in all_values if other > value) + 1
    return min(rank, len(all_values))


def _average_ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        for position in range(start, end + 1):
            ranks[order[position]] = (start + end) / 2 + 1
        start = end + 1
    return ranks


def _spearman(xs: list[float], ys: list[float]) -> float:
    rank_x, rank_y = _average_ranks(xs), _average_ranks(ys)
    mean_x, mean_y = sum(rank_x) / len(rank_x), sum(rank_y) / len(rank_y)
    covariance = sum((a - mean_x) * (b - mean_y) for a, b in zip(rank_x, rank_y))
    spread_x = math.sqrt(sum((a - mean_x) ** 2 for a in rank_x))
    spread_y = math.sqrt(sum((b - mean_y) ** 2 for b in rank_y))
    if spread_x == 0 or spread_y == 0:
        return 0.0  # e.g. before any votes, when every estimate is tied
    return covariance / (spread_x * spread_y)


def measure(
    world: World, system: RatingSystem, pool_ids: list[str], photo_ids: list[str] | None = None,
    votes_at_target: dict[str, int] | None = None,
    target_rating_deviation: float = TARGET_RATING_DEVIATION,
) -> Metrics:
    """Metrics for photo_ids (default: the whole pool). The shift and the
    rank ranges always come from the whole pool of photos present, so a
    subgroup (e.g. the karma tier) is judged on the same leaderboard."""
    photo_ids = pool_ids if photo_ids is None else photo_ids
    votes_at_target = votes_at_target or {}
    pool_truths = [world.truth(photo_id) for photo_id in pool_ids]
    pool_ratings = [system.estimate(photo_id)[0] for photo_id in pool_ids]
    shift = sum(pool_truths) / len(pool_truths) - sum(pool_ratings) / len(pool_ratings)

    truths = [world.truth(photo_id) for photo_id in photo_ids]
    estimates = [system.estimate(photo_id) for photo_id in photo_ids]
    ratings = [rating for rating, _ in estimates]

    covered = rank_covered = ready = 0
    z_squares = []
    abs_errors = []
    for truth, (rating, rd) in zip(truths, estimates):
        error = rating + shift - truth
        margin = confidence_margin(rd)
        covered += abs(error) <= margin
        z_squares.append((error / rd) ** 2)
        abs_errors.append(abs(error))
        ready += rd <= target_rating_deviation

        # Rank ranges don't depend on the shift: every estimate moves together.
        true_rank = _rank_for_value(pool_truths, truth)
        best_rank = _rank_for_value(pool_ratings, rating + margin)
        worst_rank = _rank_for_value(pool_ratings, rating - margin)
        rank_covered += best_rank <= true_rank <= worst_rank

    reached = [votes_at_target[photo_id] for photo_id in photo_ids if photo_id in votes_at_target]
    count = len(photo_ids)
    return Metrics(
        coverage_95=covered / count,
        z_rms=math.sqrt(sum(z_squares) / count),
        rank_coverage=rank_covered / count,
        spearman=_spearman(ratings, truths),
        mean_abs_error=sum(abs_errors) / count,
        ready_share=ready / count,
        votes_to_target=sum(reached) / len(reached) if reached else math.nan,
    )
