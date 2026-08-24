STARTING_ELO = 1500.0

PROVISIONAL_GAMES_THRESHOLD = 10
ESTABLISHED_GAMES_THRESHOLD = 30

K_PROVISIONAL = 40
K_INTERMEDIATE = 24
K_ESTABLISHED = 16


def k_factor_for(games_played: int) -> int:
    if games_played < PROVISIONAL_GAMES_THRESHOLD:
        return K_PROVISIONAL
    if games_played < ESTABLISHED_GAMES_THRESHOLD:
        return K_INTERMEDIATE
    return K_ESTABLISHED


def expected_score(rating: float, opponent_rating: float) -> float:
    return 1 / (1 + 10 ** ((opponent_rating - rating) / 400))


def update_ratings(
    winner_rating: float, loser_rating: float, winner_k: int, loser_k: int
) -> tuple[float, float]:
    expected_winner = expected_score(winner_rating, loser_rating)
    expected_loser = 1 - expected_winner

    new_winner_rating = winner_rating + winner_k * (1 - expected_winner)
    new_loser_rating = loser_rating + loser_k * (0 - expected_loser)

    return new_winner_rating, new_loser_rating
