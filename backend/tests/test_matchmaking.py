import random
from collections import Counter

import pytest

from app.matchmaking import (
    MAX_FREE_PRIORITY,
    MAX_TURNS_BEHIND,
    MIN_FREE_PRIORITY,
    MIN_PAID_BENEFIT,
    OPPONENT_SAMPLE_SIZE,
    PRIORITY,
    SHORTLIST_SIZE,
    TARGET_RATING_DEVIATION,
    Candidate,
    benefit,
    pays_for,
    pick_pair,
    predicted_outcome,
    priority,
    score_pair,
    target_rating_deviation,
)


def _draws(candidates, rng, n=2000, compared=(), **kwargs):
    return [pick_pair(candidates, set(compared), rng, **kwargs) for _ in range(n)]


# ---- priority ----


def test_funded_priority_is_its_currency_s_weight_rising_with_turns_waited():
    fresh = Candidate("k", 1500, 100, funding="karma", votes_since_paid=0)
    behind = Candidate("k2", 1500, 100, funding="karma", votes_since_paid=4)
    credits = Candidate("c", 1500, 100, funding="credits", votes_since_paid=0)
    assert priority(fresh, funded_profiles=2) == PRIORITY["karma"]
    # 4 votes since its last paid one, with 2 funded profiles taking turns: 2 turns behind.
    assert priority(behind, funded_profiles=2) == PRIORITY["karma"] * 3
    assert priority(credits, funded_profiles=2) == PRIORITY["credits"] > PRIORITY["karma"]


def test_turns_behind_are_capped():
    long_wait = Candidate("k", 1500, 100, funding="karma", votes_since_paid=10_000)
    assert priority(long_wait, funded_profiles=1) == PRIORITY["karma"] * (1 + MAX_TURNS_BEHIND)


def test_a_funded_profile_is_owed_votes_even_once_its_result_is_ready():
    ready_funded = Candidate("k", 1500, 40, funding="karma")
    ready_free = Candidate("f", 1500, 40)
    assert priority(ready_funded, 1) == PRIORITY["karma"]
    assert priority(ready_free, 1) == MIN_FREE_PRIORITY


def test_free_priority_is_distance_from_ready():
    target = TARGET_RATING_DEVIATION
    new = Candidate("new", 1500, 350, target_rating_deviation=target)
    nearly = Candidate("nearly", 1500, target * 1.2, target_rating_deviation=target)
    assert priority(nearly, 0) == pytest.approx(1.2**2 - 1)
    assert priority(new, 0) > priority(nearly, 0) > MIN_FREE_PRIORITY


def test_no_free_profile_outranks_a_funded_one():
    new = Candidate("new", 1500, 350, target_rating_deviation=TARGET_RATING_DEVIATION)
    assert priority(new, 0) == MAX_FREE_PRIORITY < PRIORITY["karma"]


# ---- benefit ----


def test_benefit_is_about_one_for_a_fresh_voter_s_close_vote_and_falls_with_repeats():
    assert benefit(Candidate("x", 1500, 100)) == pytest.approx(1.0)
    first, second, fourth = (benefit(Candidate("x", 1500, 100, voter_information=i * 8.3e-6)) for i in (0, 1, 3))
    assert 1.0 > second > fourth
    assert second == pytest.approx(0.73, abs=0.03)
    assert first == pytest.approx(1.0)


def test_benefit_prefers_close_matches_against_well_known_opponents():
    subject = Candidate("s", 1500, 60)
    close_known = Candidate("close_known", 1520, 40)
    far_known = Candidate("far_known", 1900, 40)
    close_new = Candidate("close_new", 1500, 350)
    assert benefit(subject, close_known) > benefit(subject, far_known)
    assert benefit(subject, close_known) > benefit(subject, close_new)


def test_predicted_outcome_is_pulled_toward_even_by_either_side_s_uncertainty():
    known = Candidate("known", 1500, 40)
    stronger = Candidate("stronger", 1700, 40)
    new = Candidate("new", 1500, 350)
    assert predicted_outcome(known, stronger) < predicted_outcome(new, stronger) < 0.5


def test_a_pair_scores_both_sides():
    funded = Candidate("k", 1500, 100, funding="karma")
    new = Candidate("new", 1500, 350, target_rating_deviation=TARGET_RATING_DEVIATION)
    mine, theirs = score_pair(funded, new, funded_profiles=1)
    assert mine == pytest.approx(priority(funded, 1) * benefit(funded, new))
    assert theirs == pytest.approx(priority(new, 1) * benefit(new, funded))


# ---- paying only for votes that count ----


def test_a_funded_profile_pays_only_for_votes_worth_paying_for():
    opponent = Candidate("o", 1500, 60)
    fresh = Candidate("k", 1500, 120, funding="karma")
    said_a_lot = Candidate("k", 1500, 120, funding="karma", voter_information=1e-3)
    assert benefit(fresh, opponent) >= MIN_PAID_BENEFIT and pays_for(fresh, opponent)
    assert benefit(said_a_lot, opponent) < MIN_PAID_BENEFIT and not pays_for(said_a_lot, opponent)
    assert not pays_for(Candidate("free", 1500, 120), opponent)


def test_a_vote_it_wouldn_t_pay_for_gets_a_funded_profile_only_free_priority():
    opponent = Candidate("o", 1500, 60)
    said_a_lot = Candidate("k", 1500, 120, funding="karma", voter_information=1e-3)
    as_free = Candidate("k", 1500, 120, voter_information=1e-3)
    assert score_pair(said_a_lot, opponent, 1) == score_pair(as_free, opponent, 1)


# ---- picking a pair ----


def test_never_repeats_a_pair_this_voter_has_compared():
    a, b, c = (Candidate(i, 1500, 200) for i in "abc")
    rng = random.Random(0)
    pairs = _draws([a, b, c], rng, compared=[frozenset("ab"), frozenset("ac")])
    assert {frozenset((s.id, o.id)) for s, o in pairs} == {frozenset("bc")}
    assert pick_pair([a, b, c], {frozenset("ab"), frozenset("ac"), frozenset("bc")}, rng) is None


def test_funded_profiles_are_shown_more_often_credits_most():
    karma = Candidate("karma", 1500, 120, funding="karma")
    credits = Candidate("credits", 1500, 120, funding="credits")
    free = [Candidate(f"free{i}", 1500, 120) for i in range(4)]
    rng = random.Random(0)

    subjects = Counter(s.id for s, _ in _draws([karma, *free], rng))
    assert subjects["karma"] > 0.5 * sum(subjects.values())

    subjects = Counter(s.id for s, _ in _draws([karma, credits, *free], rng))
    assert subjects["credits"] > subjects["karma"] > max(subjects[f.id] for f in free)


def test_the_side_that_pays_is_the_subject():
    karma = Candidate("karma", 1500, 120, funding="karma")
    ready = Candidate("ready", 1500, 40)
    rng = random.Random(0)
    assert {s.id for s, _ in _draws([karma, ready], rng, n=200)} == {"karma"}


def test_funded_profiles_take_turns():
    waited = Candidate("waited", 1500, 120, funding="karma", votes_since_paid=6)
    just_paid = Candidate("just", 1500, 120, funding="karma", votes_since_paid=0)
    free = Candidate("free", 1500, 40)
    rng = random.Random(0)
    subjects = Counter(s.id for s, _ in _draws([waited, just_paid, free], rng, exploration_rate=0.0))
    assert subjects["waited"] > 2 * subjects["just"]


def test_a_voter_who_has_said_a_lot_about_a_profile_is_steered_elsewhere():
    said_a_lot = Candidate("said_a_lot", 1500, 200, voter_information=1e-3)
    fresh = Candidate("fresh", 1500, 200)
    opponents = [Candidate(f"o{i}", 1500, 60) for i in range(3)]
    rng = random.Random(0)
    subjects = Counter(s.id for s, _ in _draws([said_a_lot, fresh, *opponents], rng))
    assert subjects["fresh"] > 3 * subjects["said_a_lot"]


def test_explores_beyond_the_best_opponent():
    subject = Candidate("s", 1500, 120, funding="karma")
    best = Candidate("best", 1500, 40)
    worst = Candidate("worst", 2300, 40)
    rng = random.Random(0)
    with_exploration = Counter(o.id for _, o in _draws([subject, best, worst], rng))
    without = Counter(o.id for _, o in _draws([subject, best, worst], rng, exploration_rate=0.0))
    assert without["worst"] < with_exploration["worst"]
    assert with_exploration["worst"] > 0.2 * sum(with_exploration.values())


def test_work_per_request_does_not_grow_with_the_pool(monkeypatch):
    import app.matchmaking as matchmaking

    calls = 0
    real = matchmaking.score_pair

    def counting(*args):
        nonlocal calls
        calls += 1
        return real(*args)

    monkeypatch.setattr(matchmaking, "score_pair", counting)
    pool = [Candidate(str(i), 1500 + i % 300, 100 + i % 200) for i in range(2000)]
    pick_pair(pool, set(), random.Random(0))
    assert calls <= SHORTLIST_SIZE * OPPONENT_SAMPLE_SIZE


def test_ready_target_loosens_when_few_people_are_voting():
    assert target_rating_deviation(100) == TARGET_RATING_DEVIATION
    assert target_rating_deviation(10) == TARGET_RATING_DEVIATION
    assert target_rating_deviation(5) > target_rating_deviation(8) > TARGET_RATING_DEVIATION
    # Nobody else to vote: no target tighter than knowing nothing.
    assert target_rating_deviation(0) == pytest.approx(350.0)
