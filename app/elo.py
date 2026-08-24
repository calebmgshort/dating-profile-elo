K_FACTOR = 32
STARTING_ELO = 1500.0


def expected_score(rating: float, opponent_rating: float) -> float:
    return 1 / (1 + 10 ** ((opponent_rating - rating) / 400))


def update_ratings(winner_rating: float, loser_rating: float, k: int = K_FACTOR) -> tuple[float, float]:
    expected_winner = expected_score(winner_rating, loser_rating)
    expected_loser = 1 - expected_winner

    new_winner_rating = winner_rating + k * (1 - expected_winner)
    new_loser_rating = loser_rating + k * (0 - expected_loser)

    return new_winner_rating, new_loser_rating
