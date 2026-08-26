import pytest

from app.elo import (
    INITIAL_RATING_DEVIATION,
    _impact_factor,
    confidence_margin,
    expected_score,
    update_ratings,
    update_ratings_draw,
)


# --- _impact_factor -----------------------------------------------------

def test_impact_factor_is_one_at_zero_rd():
    assert _impact_factor(0) == pytest.approx(1.0)


def test_impact_factor_strictly_decreases_as_rd_increases():
    values = [_impact_factor(rd) for rd in [0, 50, 100, 200, 350, 500]]
    assert values == sorted(values, reverse=True)
    assert len(set(values)) == len(values)  # strictly, not just non-increasing


def test_impact_factor_stays_within_zero_to_one():
    for rd in [0, 1, 50, 100, 200, 350, 1000]:
        assert 0 < _impact_factor(rd) <= 1.0


# --- expected_score -------------------------------------------------------

def test_expected_score_equal_ratings_is_even_regardless_of_rd():
    for rd in [0, 100, 350]:
        assert expected_score(1500, 1500, rd) == pytest.approx(0.5)


def test_expected_score_is_symmetric():
    for rd in [0, 100, 350]:
        forward = expected_score(1800, 1200, rd)
        backward = expected_score(1200, 1800, rd)
        assert forward + backward == pytest.approx(1.0)


def test_expected_score_favors_higher_rating():
    assert expected_score(1800, 1200, 100) > 0.5
    assert expected_score(1200, 1800, 100) < 0.5


def test_expected_score_is_discounted_toward_even_as_opponent_rd_grows():
    # same rating gap, but the opponent's RD increases -> prediction should
    # be pulled closer to a coin flip, since we trust the gap less.
    certain_opponent = expected_score(1800, 1200, 0)
    uncertain_opponent = expected_score(1800, 1200, 350)
    assert certain_opponent > uncertain_opponent > 0.5


# --- update_ratings ---------------------------------------------------------

def test_winner_rating_increases_and_loser_decreases():
    new_winner_elo, _, new_loser_elo, _ = update_ratings(1500, 200, 1500, 200)
    assert new_winner_elo > 1500
    assert new_loser_elo < 1500


def test_both_rds_strictly_shrink_after_a_comparison():
    _, new_winner_rd, _, new_loser_rd = update_ratings(1500, 350, 1500, 350)
    assert new_winner_rd < 350
    assert new_loser_rd < 350


def test_established_photo_moves_less_than_fresh_photo_for_same_result():
    # both face an identical opponent and get the identical result (a win);
    # only their own starting RD differs.
    fresh_gain, _, _, _ = update_ratings(1500, INITIAL_RATING_DEVIATION, 1500, 100)
    established_gain, _, _, _ = update_ratings(1500, 50, 1500, 100)
    assert (fresh_gain - 1500) > (established_gain - 1500)


def test_upset_win_gains_more_than_expected_win():
    # underdog (1200) beating favorite (1800) should gain far more than the
    # favorite would gain for beating the underdog, at equal RD.
    underdog_gain, _, _, _ = update_ratings(1200, 200, 1800, 200)
    favorite_gain, _, _, _ = update_ratings(1800, 200, 1200, 200)
    assert (underdog_gain - 1200) > (favorite_gain - 1800)


def test_rd_never_increases_across_a_long_sequence_of_games():
    rating, rd = 1500.0, INITIAL_RATING_DEVIATION
    opponent_rating, opponent_rd = 1500.0, 100.0
    previous_rd = rd
    for i in range(50):
        rating, rd, _, _ = update_ratings(rating, rd, opponent_rating, opponent_rd)
        assert rd <= previous_rd
        previous_rd = rd
    assert rd < INITIAL_RATING_DEVIATION


# --- update_ratings_draw -----------------------------------------------------

def test_draw_between_equal_ratings_leaves_ratings_unchanged():
    new_a_elo, _, new_b_elo, _ = update_ratings_draw(1500, 200, 1500, 200)
    assert new_a_elo == pytest.approx(1500)
    assert new_b_elo == pytest.approx(1500)


def test_draw_both_rds_strictly_shrink():
    _, new_a_rd, _, new_b_rd = update_ratings_draw(1500, 350, 1500, 350)
    assert new_a_rd < 350
    assert new_b_rd < 350


def test_draw_between_unequal_ratings_pulls_them_together():
    # a draw is a worse-than-expected result for the favorite and a
    # better-than-expected result for the underdog, so ratings converge.
    new_a_elo, _, new_b_elo, _ = update_ratings_draw(1800, 200, 1200, 200)
    assert new_a_elo < 1800
    assert new_b_elo > 1200


def test_draw_is_symmetric():
    a_first_a, a_first_a_rd, a_first_b, a_first_b_rd = update_ratings_draw(1800, 150, 1200, 250)
    b_first_b, b_first_b_rd, b_first_a, b_first_a_rd = update_ratings_draw(1200, 250, 1800, 150)
    assert a_first_a == pytest.approx(b_first_a)
    assert a_first_b == pytest.approx(b_first_b)
    assert a_first_a_rd == pytest.approx(b_first_a_rd)
    assert a_first_b_rd == pytest.approx(b_first_b_rd)


# --- confidence_margin -------------------------------------------------------

def test_confidence_margin_is_196_times_rd():
    assert confidence_margin(100) == pytest.approx(1.96 * 100)


def test_confidence_margin_is_zero_at_zero_rd():
    assert confidence_margin(0) == 0


def test_confidence_margin_is_linear_in_rd():
    assert confidence_margin(200) == pytest.approx(2 * confidence_margin(100))


# --- concrete reference values ------------------------------------------

def test_two_fresh_photos_first_comparison_reference_values():
    # both start at the paper's default rating/RD (1500, 350); computed by
    # running update_ratings itself and pinned here as a regression check.
    new_winner_elo, new_winner_rd, new_loser_elo, new_loser_rd = update_ratings(
        1500, 350, 1500, 350
    )
    assert new_winner_elo == pytest.approx(1662.212, abs=0.001)
    assert new_loser_elo == pytest.approx(1337.788, abs=0.001)
    assert new_winner_rd == pytest.approx(290.2305, abs=0.001)
    assert new_loser_rd == pytest.approx(290.2305, abs=0.001)
