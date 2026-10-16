import random
from collections import Counter

import pytest

from app.matchmaking import (
    FREE_TIER,
    KARMA_TIER_NEEDS_VOTES,
    KARMA_TIER_READY,
    TARGET_RATING_DEVIATION,
    Candidate,
    novelty,
    opponent_score,
    pick_opponent,
    pick_subject,
    predicted_outcome,
    subject_tier,
    target_rating_deviation,
)


def test_tiers_put_karma_before_free_and_unfinished_before_ready():
    needs_votes = Candidate("a", 1500, TARGET_RATING_DEVIATION + 1, in_karma_tier=True)
    ready = Candidate("b", 1500, TARGET_RATING_DEVIATION, in_karma_tier=True)
    free = Candidate("c", 1500, 350)
    assert subject_tier(needs_votes) == KARMA_TIER_NEEDS_VOTES
    assert subject_tier(ready) == KARMA_TIER_READY
    assert subject_tier(free) == FREE_TIER


def test_pick_subject_only_draws_from_the_best_tier():
    # A free profile we know nothing about still loses to a karma-tier
    # profile that has already reached the target.
    ready = Candidate("ready", 1500, 50, in_karma_tier=True)
    free = Candidate("free", 1500, 350)
    rng = random.Random(0)
    assert {pick_subject([ready, free], rng).id for _ in range(50)} == {"ready"}


def test_pick_subject_favours_uncertain_profiles_this_voter_is_new_to():
    uncertain = Candidate("uncertain", 1500, 300)
    settled = Candidate("settled", 1500, 100)
    seen_a_lot = Candidate("seen_a_lot", 1500, 300, voter_information=1e-3)
    rng = random.Random(0)
    counts = Counter(pick_subject([uncertain, settled, seen_a_lot], rng).id for _ in range(2000))
    assert counts["uncertain"] > 3 * counts["settled"]
    assert counts["uncertain"] > 3 * counts["seen_a_lot"]


def test_novelty_is_one_for_a_new_voter_and_falls_with_repeats():
    assert novelty(0.0) == pytest.approx(1.0, abs=0.2)
    assert novelty(0.0) > novelty(1e-5) > novelty(1e-4)
    assert novelty(1e-4, taste_spread=0.0) == pytest.approx(1.0)


def test_predicted_outcome_is_pulled_toward_even_by_either_side_s_uncertainty():
    known = Candidate("known", 1500, 40)
    stronger = Candidate("stronger", 1700, 40)
    new = Candidate("new", 1500, 350)
    assert predicted_outcome(known, stronger) < predicted_outcome(new, stronger) < 0.5


def test_opponent_score_prefers_close_and_well_known_opponents():
    subject = Candidate("s", 1500, 60)
    close_known = Candidate("close_known", 1520, 40)
    far_known = Candidate("far_known", 1900, 40)
    close_new = Candidate("close_new", 1500, 350)
    assert opponent_score(subject, close_known) > opponent_score(subject, far_known)
    assert opponent_score(subject, close_known) > opponent_score(subject, close_new)


def test_pick_opponent_explores_beyond_the_best_match():
    subject = Candidate("s", 1500, 60)
    best = Candidate("best", 1500, 40)
    worst = Candidate("worst", 2300, 40)
    rng = random.Random(0)
    counts = Counter(pick_opponent(subject, [best, worst], rng).id for _ in range(2000))
    assert counts["best"] > counts["worst"] > 0
    rng = random.Random(0)
    no_exploration = Counter(
        pick_opponent(subject, [best, worst], rng, exploration_rate=0.0).id for _ in range(2000)
    )
    assert no_exploration["worst"] < counts["worst"]


def test_ready_target_loosens_when_few_people_are_voting():
    assert target_rating_deviation(100) == TARGET_RATING_DEVIATION
    assert target_rating_deviation(10) == TARGET_RATING_DEVIATION
    assert target_rating_deviation(5) > target_rating_deviation(8) > TARGET_RATING_DEVIATION
    # Nobody else to vote: no target tighter than knowing nothing.
    assert target_rating_deviation(0) == pytest.approx(350.0)
