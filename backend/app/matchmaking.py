"""Matchmaking: which two profiles a voter is shown next.

Every vote is *for* one profile, the subject; the other profile, the
opponent, is chosen to tell us as much as possible about the subject.

  1. Pick the subject. Profiles fall into tiers, and only the best
     non-empty tier is drawn from:
       0. credits: its owner allocated credits to it (app.allocation)
       1. karma: its owner allocated karma to it
       2. free, still short of the target RD
       3. free, already at the target RD
     A funded profile is owed the votes it was allocated whether or not its
     result is ready, so readiness only orders the free tiers. Within a
     funded tier each profile gets its turn: the longer it has waited since
     its last vote, the likelier it is drawn. Within a free tier the draw
     favours profiles we know least about (high RD). Either way, profiles
     this voter has already said a lot about (low novelty) are drawn less.
  2. Pick the opponent: a weighted draw favouring the opponents one vote
     against would tell us most about the subject (opponent_score), mixed
     with uniformly random opponents, which keep every profile tied to the
     whole pool so its confidence range stays honest.

The subject's allocation is what pays for the vote. Callers
choose which profiles are candidates (e.g. not the voter's own, and not a
pair this voter has already compared); this module only ranks them.
backend/sim compares this against random pairing.
"""
import math
import random
from dataclasses import dataclass

from app.elo import (
    INITIAL_RATING_DEVIATION,
    VOTER_TASTE_SPREAD,
    expected_score,
    game_information,
    vote_weight,
    voter_precision,
)

# In a big pool, a profile's result counts as ready once its RD is this
# small (a ~95% range of about +/-147 points). Roughly 25 votes from
# different voters, against well-matched established opponents, get a new
# profile there.
TARGET_RATING_DEVIATION = 75.0

# A small pool can't get that far: each voter's say on a profile is capped,
# so a handful of voters can't shrink its RD below ~tau/sqrt(voters) however
# much they vote. There, "ready" instead means as certain as this many votes
# from each of them can make it (see target_rating_deviation).
VOTES_PER_VOTER_FOR_READY = 4

# Opponents are drawn with probability proportional to opponent_score^this
# (0 would be uniform), and EXPLORATION_RATE of them uniformly at random.
# Both are deliberately mild. backend/sim shows that tight matching makes RD
# shrink faster than the ratings actually improve: a profile that only ever
# meets neighbours is tied to the rest of the pool only through them, which
# Glicko doesn't account for, so its 95% ranges get too narrow (sharpness 3
# with 5% exploration covered the truth only ~88% of the time). These values
# keep coverage at ~95% in every simulated scenario.
OPPONENT_SHARPNESS = 2.0
EXPLORATION_RATE = 0.5

CREDITS_TIER = 0
KARMA_TIER = 1
FREE_TIER_NEEDS_VOTES = 2
FREE_TIER_READY = 3

_FUNDED_TIERS = {"credits": CREDITS_TIER, "karma": KARMA_TIER}

# The information one close vote against a well-known opponent carries
# (E = 0.5, opponent RD = 0): the yardstick novelty() is measured with.
_TYPICAL_GAME_INFORMATION = game_information(0.0, 0.5)


@dataclass(frozen=True)
class Candidate:
    """One profile, as matchmaking sees it for one particular voter."""

    id: str
    rating: float
    rating_deviation: float
    # How much (sum of 1/d^2) this voter has already told us about this profile.
    voter_information: float = 0.0
    # The currency ("credits" or "karma") its allocation will pay for this
    # vote in, or None if it has nothing allocated.
    funding: str | None = None
    # Seconds since it was last the subject of a vote (or was submitted):
    # how funded profiles take turns.
    waiting_seconds: float = 0.0
    # Its result is ready once its RD is at most this (target_rating_deviation).
    target_rating_deviation: float = TARGET_RATING_DEVIATION


def target_rating_deviation(eligible_voters: int, taste_spread: float = VOTER_TASTE_SPREAD) -> float:
    """The RD at which a profile's result counts as ready, given how many
    people are around to vote on it: TARGET_RATING_DEVIATION, or, when there
    are too few voters to reach that, the RD that VOTES_PER_VOTER_FOR_READY
    typical votes from each of them would give (precisions add: the prior's
    1/350^2 plus each voter's capped f(I), as in app.elo)."""
    per_voter = voter_precision(VOTES_PER_VOTER_FOR_READY * _TYPICAL_GAME_INFORMATION, taste_spread)
    reachable = (1 / INITIAL_RATING_DEVIATION**2 + max(eligible_voters, 0) * per_voter) ** -0.5
    return max(TARGET_RATING_DEVIATION, reachable)


def subject_tier(candidate: Candidate) -> int:
    if candidate.funding is not None:
        return _FUNDED_TIERS[candidate.funding]
    if candidate.rating_deviation > candidate.target_rating_deviation:
        return FREE_TIER_NEEDS_VOTES
    return FREE_TIER_READY


def novelty(voter_information: float, taste_spread: float = VOTER_TASTE_SPREAD) -> float:
    """How much this voter's next vote on a profile would still count, from
    1 (they've never voted on it) toward 0 (they've said all they can).
    It's the voter-aware weight app.elo gives a typical vote."""
    return vote_weight(voter_information, _TYPICAL_GAME_INFORMATION, taste_spread)


def subject_weight(candidate: Candidate) -> float:
    if candidate.funding is not None:
        need = candidate.waiting_seconds + 1.0
    else:
        need = candidate.rating_deviation**2
    return need * novelty(candidate.voter_information)


def pick_subject(candidates: list[Candidate], rng: random.Random) -> Candidate:
    best_tier = min(subject_tier(c) for c in candidates)
    pool = [c for c in candidates if subject_tier(c) == best_tier]
    return rng.choices(pool, weights=[subject_weight(c) for c in pool])[0]


def predicted_outcome(subject: Candidate, opponent: Candidate) -> float:
    """E: the chance the subject wins, pulled toward 50% by *both* profiles'
    uncertainty. (The rating update itself only uses the opponent's RD; for
    choosing a pair, the subject's own uncertainty matters too: a brand-new
    subject could turn out to belong almost anywhere.)"""
    combined_rating_deviation = math.hypot(subject.rating_deviation, opponent.rating_deviation)
    return expected_score(subject.rating, opponent.rating, combined_rating_deviation)


def opponent_score(subject: Candidate, opponent: Candidate) -> float:
    """How much one vote against this opponent would tell us about the
    subject: q^2 * g(RD_opponent)^2 * E * (1 - E). Highest for a coin-flip
    match (E near 0.5) against an opponent whose rating is well known."""
    return game_information(opponent.rating_deviation, predicted_outcome(subject, opponent))


def pick_opponent(
    subject: Candidate, candidates: list[Candidate], rng: random.Random,
    sharpness: float = OPPONENT_SHARPNESS, exploration_rate: float = EXPLORATION_RATE,
) -> Candidate:
    if rng.random() < exploration_rate:
        return rng.choice(candidates)
    scores = [opponent_score(subject, c) for c in candidates]
    best = max(scores)
    return rng.choices(candidates, weights=[(score / best) ** sharpness for score in scores])[0]
