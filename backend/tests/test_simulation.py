"""Calibration checks using the simulator in backend/sim. See sim/__init__.py."""
import pytest

from sim.run import run_scenario
from sim.scenarios import SCENARIOS

SEEDS = 10


def _final_checkpoint(scenario_name: str, pairing: str = "global"):
    _, votes_cast, summaries = run_scenario(SCENARIOS[scenario_name], "current_glicko", pairing, SEEDS)[-1]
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
