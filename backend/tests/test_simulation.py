"""Calibration checks using the simulator in backend/sim. See sim/__init__.py."""
import random

import pytest

from app.elo import INITIAL_RATING_DEVIATION
from sim import critical_mass
from sim.run import run_scenario, run_scenario_groups
from sim.scenarios import SCENARIOS
from sim.systems import CurrentGlicko, VoterAwareGlicko

SEEDS = 10


def _final_checkpoint(scenario_name: str, pairing: str = "global", system: str = "current_glicko"):
    _, votes_cast, summaries = run_scenario(SCENARIOS[scenario_name], system, pairing, SEEDS)[-1]
    return votes_cast, summaries


def test_glicko_is_calibrated_when_everyone_agrees():
    # Guards the simulator itself: with no taste differences, the fake world
    # matches Glicko's assumptions exactly, so its 95% ranges should be right.
    _, summaries = _final_checkpoint("control")
    assert 0.90 <= summaries["coverage_95"].mean <= 0.99
    assert 0.80 <= summaries["z_rms"].mean <= 1.20
    assert summaries["spearman"].mean > 0.9


def test_global_pair_exclusion_caps_votes_at_number_of_pairs():
    # Today's pairing rule never shows a pair twice to anyone, so 50 photos
    # allow only 50*49/2 = 1225 votes in total.
    votes_cast, _ = _final_checkpoint("control", pairing="global")
    assert votes_cast == 1225


def test_per_voter_pair_exclusion_does_not_cap_votes():
    votes_cast, _ = _final_checkpoint("control", pairing="per_voter")
    assert votes_cast == SCENARIOS["control"].n_votes


@pytest.mark.xfail(
    strict=True,
    reason="Plain Glicko ignores who voted, so one heavy voter's taste makes it overconfident",
)
def test_glicko_is_calibrated_with_one_heavy_voter():
    _, summaries = _final_checkpoint("heavy_voter")
    assert summaries["coverage_95"].mean >= 0.90


def test_voter_aware_glicko_is_calibrated_with_one_heavy_voter():
    _, summaries = _final_checkpoint("heavy_voter", system="voter_aware")
    assert summaries["coverage_95"].mean >= 0.90
    assert 0.80 <= summaries["z_rms"].mean <= 1.20


def test_voter_aware_glicko_with_zero_taste_spread_is_plain_glicko():
    photo_ids = [f"p{i}" for i in range(10)]
    voter_ids = ["a", "b", "c"]
    plain = CurrentGlicko(photo_ids)
    voter_aware = VoterAwareGlicko(photo_ids, taste_spread=0.0)
    rng = random.Random(0)
    for _ in range(200):
        winner_id, loser_id = rng.sample(photo_ids, 2)
        voter_id = rng.choice(voter_ids)
        plain.record_vote(voter_id, winner_id, loser_id)
        voter_aware.record_vote(voter_id, winner_id, loser_id)
    for photo_id in photo_ids:
        assert voter_aware.estimate(photo_id) == pytest.approx(plain.estimate(photo_id))


def test_one_voter_alone_cannot_shrink_rd_below_taste_spread():
    taste_spread = 150.0
    photo_ids = ["target"] + [f"p{i}" for i in range(500)]
    system = VoterAwareGlicko(photo_ids, taste_spread)
    for opponent_id in photo_ids[1:]:
        system.record_vote("only_voter", "target", opponent_id)
    # Precision is 1/350^2 + (at most) 1/tau^2, so RD can't fall below this.
    floor = (1 / INITIAL_RATING_DEVIATION**2 + 1 / taste_spread**2) ** -0.5
    _, rating_deviation = system.estimate("target")
    assert rating_deviation > floor
    assert rating_deviation < floor * 1.05  # ...but does get close to it


@pytest.mark.slow
def test_informative_pairing_stays_calibrated():
    # Matching close opponents too tightly made 95% ranges overconfident;
    # app.matchmaking's settings are chosen to keep them honest.
    for scenario_name in ("crowd", "heavy_voter"):
        _, summaries = _final_checkpoint(scenario_name, pairing="informative", system="voter_aware")
        assert summaries["coverage_95"].mean >= 0.90
        assert 0.80 <= summaries["z_rms"].mean <= 1.20


def _checkpoint(scenario_name: str, pairing: str, votes: int, group: str = "all"):
    rows = run_scenario_groups(SCENARIOS[scenario_name], "voter_aware", pairing, SEEDS)[group]
    return next(summaries for target, _, summaries in rows if target == votes)


@pytest.mark.slow
def test_informative_pairing_serves_the_karma_tier_first():
    random_pairs = _checkpoint("karma_minority", "per_voter", 500, group="karma")
    informative = _checkpoint("karma_minority", "informative", 500, group="karma")
    assert informative["ready_share"].mean > 0.8 > random_pairs["ready_share"].mean
    assert informative["mean_abs_error"].mean < random_pairs["mean_abs_error"].mean - 15
    assert informative["coverage_95"].mean >= 0.90


@pytest.mark.slow
def test_informative_pairing_catches_up_profiles_that_join_late():
    random_pairs = _checkpoint("arrivals", "per_voter", 2000)
    informative = _checkpoint("arrivals", "informative", 2000)
    assert informative["ready_share"].mean > random_pairs["ready_share"].mean
    assert informative["mean_abs_error"].mean < random_pairs["mean_abs_error"].mean


def test_credits_buy_nothing_in_a_tiny_community():
    # sim.critical_mass: with 10 users (~2 voting a day) there aren't enough
    # different voters for any result to be ready within a week, paid or not.
    for seed in range(2):
        outcome = critical_mass.simulate(critical_mass.Config(n_users=10, arm="credits", horizon=7, seed=seed))
        assert outcome.days_to_ready is None


@pytest.mark.slow
def test_credits_beat_karma_on_a_busy_site_with_enough_voters():
    busy = critical_mass.SCENARIOS["busy"]
    for seed in range(2):
        days = {
            arm: critical_mass.simulate(critical_mass.Config(n_users=50, arm=arm, seed=seed, **busy)).days_to_ready
            for arm in ("credits", "karma")
        }
        assert days["credits"] is not None and days["credits"] < 2.5
        assert days["karma"] is None or days["karma"] > days["credits"]
