from app.elo import expected_score, k_factor_for, update_ratings


def test_expected_score_equal_ratings_is_even():
    assert expected_score(1500, 1500) == 0.5


def test_expected_score_favors_higher_rating():
    assert expected_score(1800, 1200) > 0.5
    assert expected_score(1200, 1800) < 0.5


def test_k_factor_tiers_by_games_played():
    assert k_factor_for(0) == 40
    assert k_factor_for(9) == 40
    assert k_factor_for(10) == 24
    assert k_factor_for(29) == 24
    assert k_factor_for(30) == 16
    assert k_factor_for(500) == 16


def test_equal_ratings_win_gains_half_k():
    new_winner, new_loser = update_ratings(1500, 1500, winner_k=32, loser_k=32)
    assert new_winner == 1516
    assert new_loser == 1484


def test_upset_win_gains_more_than_expected_win():
    # underdog (1200) beating favorite (1800) should gain far more
    # than the favorite would gain for beating the underdog.
    underdog_gain, _ = update_ratings(1200, 1800, winner_k=32, loser_k=32)
    favorite_gain, _ = update_ratings(1800, 1200, winner_k=32, loser_k=32)

    assert (underdog_gain - 1200) > (favorite_gain - 1800)


def test_ratings_are_zero_sum_when_k_matches():
    new_winner, new_loser = update_ratings(1400, 1600, winner_k=32, loser_k=32)
    winner_delta = new_winner - 1400
    loser_delta = new_loser - 1600
    assert round(winner_delta + loser_delta, 6) == 0


def test_provisional_winner_gains_more_than_established_winner():
    # same ratings, same result, but a provisional (few games) winner
    # should move more than an established winner would for the same upset.
    provisional_gain, _ = update_ratings(1500, 1500, winner_k=40, loser_k=16)
    established_gain, _ = update_ratings(1500, 1500, winner_k=16, loser_k=16)

    assert (provisional_gain - 1500) > (established_gain - 1500)
