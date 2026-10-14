"""Pairing policies: which two photos a voter is shown next.

Photos in the simulator have no owners, so the app's "never show a voter
their own photo" rule doesn't apply here.
"""
import random


class PairingPolicy:
    name = "base"

    def next_pair(self, voter_id: str, rng: random.Random) -> tuple[str, str] | None:
        """A pair for this voter, or None if this voter has nothing left to see."""
        raise NotImplementedError

    def record_pair(self, voter_id: str, photo_a: str, photo_b: str) -> None:
        pass


def _fresh_partners(photo_ids: list[str]) -> dict[str, set[str]]:
    return {photo_id: {other for other in photo_ids if other != photo_id} for photo_id in photo_ids}


def _pick_from_remaining(remaining: dict[str, set[str]], rng: random.Random) -> tuple[str, str] | None:
    # Matches backend/app/pairing.py: a uniformly random anchor among photos
    # that still have an uncompared partner, then a random such partner.
    anchors = [photo_id for photo_id, partners in remaining.items() if partners]
    if not anchors:
        return None
    anchor = rng.choice(anchors)
    return anchor, rng.choice(sorted(remaining[anchor]))


def _mark_compared(remaining: dict[str, set[str]], photo_a: str, photo_b: str) -> None:
    remaining[photo_a].discard(photo_b)
    remaining[photo_b].discard(photo_a)


class GlobalUniquePairs(PairingPolicy):
    """Today's rule in backend/app/pairing.py: once anyone has compared a
    pair, nobody is ever shown it again."""

    name = "global"

    def __init__(self, photo_ids: list[str]):
        self._remaining = _fresh_partners(photo_ids)

    def next_pair(self, voter_id, rng):
        return _pick_from_remaining(self._remaining, rng)

    def record_pair(self, voter_id, photo_a, photo_b):
        _mark_compared(self._remaining, photo_a, photo_b)


class PerVoterUniquePairs(PairingPolicy):
    """Each voter sees each pair at most once, but different voters can see
    the same pair."""

    name = "per_voter"

    def __init__(self, photo_ids: list[str]):
        self._photo_ids = photo_ids
        self._remaining_by_voter: dict[str, dict[str, set[str]]] = {}

    def _remaining(self, voter_id):
        if voter_id not in self._remaining_by_voter:
            self._remaining_by_voter[voter_id] = _fresh_partners(self._photo_ids)
        return self._remaining_by_voter[voter_id]

    def next_pair(self, voter_id, rng):
        return _pick_from_remaining(self._remaining(voter_id), rng)

    def record_pair(self, voter_id, photo_a, photo_b):
        _mark_compared(self._remaining(voter_id), photo_a, photo_b)


class RandomPairs(PairingPolicy):
    """Any two distinct photos, repeats allowed."""

    name = "random"

    def __init__(self, photo_ids: list[str]):
        self._photo_ids = photo_ids

    def next_pair(self, voter_id, rng):
        photo_a, photo_b = rng.sample(self._photo_ids, 2)
        return photo_a, photo_b


POLICIES = {policy.name: policy for policy in (GlobalUniquePairs, PerVoterUniquePairs, RandomPairs)}
