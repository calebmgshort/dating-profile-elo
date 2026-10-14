"""The fake world: photos with known true scores, voters with fixed tastes,
and the rule for how a voter picks between two photos.

Votes follow exactly the model Glicko assumes (Elo's base-10/400-point
logistic curve), except that each voter sees every photo through their own
personal taste offset. That offset is the only way this world departs from
Glicko's assumptions, so any miscalibration the simulator finds is caused by
voters disagreeing with each other.
"""
import random
from dataclasses import dataclass

from app.elo import STARTING_ELO


@dataclass
class World:
    photo_ids: list[str]
    voter_ids: list[str]
    true_scores: dict[str, float]
    # Fixed for the whole run: a voter who prefers photo A today will tend to
    # prefer it next time too. This is what makes many votes from one person
    # worth less than the same number of votes from many people.
    tastes: dict[tuple[str, str], float]
    # Relative chance each voter is the one casting the next vote.
    activity: dict[str, float]

    def truth(self, photo_id: str) -> float:
        """What the rankings are trying to estimate: the photo's average score
        across the whole user population (true score + mean taste offset)."""
        offsets = [self.tastes[(voter_id, photo_id)] for voter_id in self.voter_ids]
        return self.true_scores[photo_id] + sum(offsets) / len(offsets)

    def perceived_score(self, voter_id: str, photo_id: str) -> float:
        return self.true_scores[photo_id] + self.tastes[(voter_id, photo_id)]

    def cast_vote(self, voter_id: str, photo_a: str, photo_b: str, rng: random.Random) -> tuple[str, str]:
        """Returns (winner, loser), with the same win-probability curve Elo
        and Glicko assume, applied to this voter's perceived scores."""
        gap = self.perceived_score(voter_id, photo_a) - self.perceived_score(voter_id, photo_b)
        probability_a_wins = 1 / (1 + 10 ** (-gap / 400))
        if rng.random() < probability_a_wins:
            return photo_a, photo_b
        return photo_b, photo_a

    def pick_voter(self, rng: random.Random, exclude: set[str]) -> str | None:
        candidates = [voter_id for voter_id in self.voter_ids if voter_id not in exclude]
        if not candidates:
            return None
        weights = [self.activity[voter_id] for voter_id in candidates]
        return rng.choices(candidates, weights=weights)[0]


def build_world(
    rng: random.Random,
    n_photos: int,
    n_voters: int,
    photo_spread: float,
    taste_spread: float,
    activity_weights: list[float],
) -> World:
    photo_ids = [f"p{i}" for i in range(n_photos)]
    voter_ids = [f"v{i}" for i in range(n_voters)]
    true_scores = {photo_id: rng.gauss(STARTING_ELO, photo_spread) for photo_id in photo_ids}
    tastes = {
        (voter_id, photo_id): rng.gauss(0, taste_spread)
        for voter_id in voter_ids
        for photo_id in photo_ids
    }
    activity = dict(zip(voter_ids, activity_weights))
    return World(photo_ids, voter_ids, true_scores, tastes, activity)
