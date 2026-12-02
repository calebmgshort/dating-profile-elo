"""Matchmaking: which two profiles a voter is shown next.

Every possible pair gets a score, and the pair is drawn at random with
probability proportional to score^PAIR_SHARPNESS:

    score(x, y | voter) = priority(x) * benefit(x | voter, y)
                        + priority(y) * benefit(y | voter, x)

  - benefit: how much this one vote would tell us about the profile, as a
    share of the best a vote can do (a fresh voter's close match against a
    well-known opponent is about 1). It's lower for a lopsided match, an
    opponent whose own rating is a guess, and a voter who has already said
    a lot about the profile: the same voter-aware rule app.elo rates with,
    so a voter's repeat opinions on one profile fade toward 0.
  - priority: how much the profile is owed a vote right now.
      * Funded (its owner allocated karma or credits, app.allocation):
        PRIORITY[currency] * (1 + turns it's behind), so funded profiles
        take turns and one that has waited longer comes up sooner. A funded
        profile is owed its votes whether or not its result is ready. But
        it only pays for a vote worth at least MIN_PAID_BENEFIT to it
        (pays_for); for a weaker one it's treated as free, priority and all.
      * Free: how far it is from a ready result, (RD / target)^2 - 1, kept
        between a small floor (ready profiles still get the occasional
        vote) and 1 (below any funded profile).

Both sides of a vote learn from it, so the pair is scored as a whole. The
side contributing more to the score is the subject, and its allocation (if
any) pays for the vote if it's worth paying for; the opponent's vote is free.

To keep each request cheap however big the pool gets, only the
SHORTLIST_SIZE most promising subjects are considered, each against at most
OPPONENT_SAMPLE_SIZE opponents. And EXPLORATION_RATE of the time the opponent
is then swapped for a uniformly random one: backend/sim showed that a
profile which only ever meets close neighbours gets confidence ranges that
are too narrow, and random opponents keep it tied to the whole pool.

Callers choose the candidates (e.g. not the voter's own profiles) and say
which pairs this voter has already compared; a voter is never shown the
same pair twice.
"""
import math
import random
from collections.abc import Collection
from dataclasses import dataclass

from app.elo import (
    INITIAL_RATING_DEVIATION,
    VOTER_TASTE_SPREAD,
    expected_score,
    game_information,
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

# How strongly a funded profile is favoured, per currency. Free profiles'
# priority is at most MAX_FREE_PRIORITY, so karma's 3 puts a funded profile
# well ahead of every free one, without making a near-useless vote on it
# beat a useful one elsewhere.
# The credits value is from the prototype simulation and untuned: settle it
# with the simulator before credits go on sale (docs/design/karma-store.md, D8).
PRIORITY = {"credits": 30.0, "karma": 3.0}
# A funded profile's priority grows by 1x for each turn it's behind, up to this.
MAX_TURNS_BEHIND = 5.0
# A free profile's priority is its distance from ready, between these: a
# ready one still gets the occasional vote, and a brand-new one (whose
# distance can be ~20 in a big pool) never outranks a funded profile.
MIN_FREE_PRIORITY = 0.05
MAX_FREE_PRIORITY = 1.0

# A funded profile only pays for (and only gets its funded priority from) a
# vote worth at least this much to it, in benefit's units (a fresh voter's
# close vote is 1). Weaker votes, such as a voter's 5th-6th opinion on it or
# a lopsided match against an unknown opponent, are free: owners pay only
# for votes that count. Typical votes, including most against a random
# opponent (~0.5-0.65), are still paid.
MIN_PAID_BENEFIT = 0.3

# Pairs are drawn with probability proportional to score^this: favours the
# best pairs strongly without always taking the single best.
PAIR_SHARPNESS = 2.0
# The share of opponents swapped for a uniformly random one. Deliberately
# high: backend/sim shows tight matching makes RD shrink faster than the
# ratings actually improve (sharp matching with 5% exploration covered the
# truth only ~88% of the time); this keeps coverage at ~95%.
EXPLORATION_RATE = 0.5

# Work per request: this many subjects, each scored against at most this
# many opponents, whatever the size of the pool.
SHORTLIST_SIZE = 12
OPPONENT_SAMPLE_SIZE = 50

# The information one close vote against a well-known opponent carries
# (E = 0.5, opponent RD = 0), and what it's worth from a fresh voter: the
# yardstick benefit is measured against.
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
    # For a funded profile: how many votes have been cast on the site since
    # it last had a paid vote (or was submitted).
    votes_since_paid: int = 0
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


def priority(candidate: Candidate, funded_profiles: int, paying: bool = True) -> float:
    """How much the profile is owed a vote right now. funded_profiles is how
    many candidates are funded: with n of them taking turns, each is due a
    paid vote about every n votes. paying=False: a funded profile's priority
    for a vote it wouldn't pay for, the same as if it were free."""
    if candidate.funding is not None and paying:
        turns_behind = min(MAX_TURNS_BEHIND, candidate.votes_since_paid / max(funded_profiles, 1))
        return PRIORITY[candidate.funding] * (1 + turns_behind)
    need = (candidate.rating_deviation / candidate.target_rating_deviation) ** 2 - 1
    return min(MAX_FREE_PRIORITY, max(MIN_FREE_PRIORITY, need))


def predicted_outcome(subject: Candidate, opponent: Candidate) -> float:
    """E: the chance the subject wins, pulled toward 50% by *both* profiles'
    uncertainty. (The rating update itself only uses the opponent's RD; for
    choosing a pair, the subject's own uncertainty matters too: a brand-new
    subject could turn out to belong almost anywhere.)"""
    combined_rating_deviation = math.hypot(subject.rating_deviation, opponent.rating_deviation)
    return expected_score(subject.rating, opponent.rating, combined_rating_deviation)


def _new_precision(voter_information: float, game_info: float, taste_spread: float) -> float:
    return voter_precision(voter_information + game_info, taste_spread) - voter_precision(voter_information, taste_spread)


def benefit(candidate: Candidate, opponent: Candidate | None = None, taste_spread: float = VOTER_TASTE_SPREAD) -> float:
    """How much this voter's vote against `opponent` would tell us about the
    candidate, relative to a fresh voter's close vote against a well-known
    opponent (about 1; falls with each repeat from the same voter, a lopsided
    match or an uncertain opponent). Without an opponent: a typical close vote."""
    game_info = (
        _TYPICAL_GAME_INFORMATION if opponent is None
        else game_information(opponent.rating_deviation, predicted_outcome(candidate, opponent))
    )
    return _new_precision(candidate.voter_information, game_info, taste_spread) / _new_precision(
        0.0, _TYPICAL_GAME_INFORMATION, taste_spread
    )


def pays_for(candidate: Candidate, opponent: Candidate) -> bool:
    """Whether the candidate's allocation pays for this voter's vote against
    `opponent`: it's funded, and the vote is worth paying for. (Whether the
    allocation has enough left is the caller's business: Candidate.funding
    is only set when it does.)"""
    return candidate.funding is not None and benefit(candidate, opponent) >= MIN_PAID_BENEFIT


def score_pair(a: Candidate, b: Candidate, funded_profiles: int) -> tuple[float, float]:
    """Each side's share of the pair's score: (priority(a) * benefit(a | b),
    priority(b) * benefit(b | a)), where a funded side only counts as funded
    if it would pay for this vote. The pair's score is their sum."""
    benefit_a, benefit_b = benefit(a, b), benefit(b, a)
    return (
        priority(a, funded_profiles, paying=benefit_a >= MIN_PAID_BENEFIT) * benefit_a,
        priority(b, funded_profiles, paying=benefit_b >= MIN_PAID_BENEFIT) * benefit_b,
    )


def _pair_key(a: str, b: str) -> frozenset[str]:
    return frozenset((a, b))


def pick_pair(
    candidates: list[Candidate], compared: Collection[frozenset[str]], rng: random.Random,
    exploration_rate: float = EXPLORATION_RATE,
) -> tuple[Candidate, Candidate] | None:
    """(subject, opponent) for this voter, never a pair in `compared` (the
    frozensets of profile ids they've already compared), or None if every
    pair has been."""
    funded_profiles = sum(1 for c in candidates if c.funding is not None)

    def partners(subject: Candidate) -> list[Candidate]:
        return [c for c in candidates if c.id != subject.id and _pair_key(subject.id, c.id) not in compared]

    # Shortlist: the subjects most worth a vote, judged on a typical close
    # vote, among those with someone new left to meet.
    def promise(c: Candidate) -> float:
        typical = benefit(c)
        return priority(c, funded_profiles, paying=typical >= MIN_PAID_BENEFIT) * typical

    ranked = sorted(candidates, key=promise, reverse=True)
    shortlist: list[tuple[Candidate, list[Candidate]]] = []
    for candidate in ranked:
        options = partners(candidate)
        if options:
            shortlist.append((candidate, options))
            if len(shortlist) == SHORTLIST_SIZE:
                break
    if not shortlist:
        return None

    pairs: list[tuple[Candidate, Candidate]] = []
    weights: list[float] = []
    seen: set[frozenset[str]] = set()
    for candidate, options in shortlist:
        if len(options) > OPPONENT_SAMPLE_SIZE:
            options = rng.sample(options, OPPONENT_SAMPLE_SIZE)
        for other in options:
            key = _pair_key(candidate.id, other.id)
            if key in seen:  # both on the shortlist: score it once
                continue
            seen.add(key)
            mine, theirs = score_pair(candidate, other, funded_profiles)
            pairs.append((candidate, other) if mine >= theirs else (other, candidate))
            weights.append(max(mine + theirs, 1e-12) ** PAIR_SHARPNESS)
    subject, opponent = rng.choices(pairs, weights=weights)[0]
    if rng.random() < exploration_rate:
        opponent = rng.choice(partners(subject))
    return subject, opponent
