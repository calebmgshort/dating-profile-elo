"""Pairing policies: which two photos a voter is shown next.

Photos in the simulator have no owners, so the app's "never show a voter
their own photo" rule doesn't apply here. Each policy returns
(subject, opponent): the subject is the photo the vote is for, whose karma
pays for it. The older policies have no notion of a subject, so theirs is
simply the first photo they pick.

Photos can join partway through a run (add_photo), as new profiles do in
the app.
"""
import random

from app.matchmaking import TARGET_RATING_DEVIATION, Candidate, pick_pair

from sim.systems import RatingSystem


class KarmaLedger:
    """Karma left per photo, standing in for its owner's balance (simulated
    photos have no owners). A photo is in the karma tier while it has at
    least 1 karma; each vote it's the subject of costs 1."""

    def __init__(self, balances: dict[str, int] | None = None):
        self._balances = dict(balances or {})
        self._votes = 0
        self._last_paid: dict[str, int] = {}

    def funding(self, photo_id: str) -> str | None:
        """"karma" while the photo can pay for a vote, as an allocation does
        in the app."""
        return "karma" if self._balances.get(photo_id, 0) >= 1 else None

    def votes_since_paid(self, photo_id: str) -> int:
        """Votes cast since this photo last paid for one (or since the start)."""
        return self._votes - self._last_paid.get(photo_id, 0)

    def charge(self, photo_id: str, paid: bool = True) -> None:
        """Called once per vote with its subject: charges it if the vote is
        worth paying for (app.matchmaking.pays_for) and it can pay."""
        self._votes += 1
        if paid and self.funding(photo_id) is not None:
            self._balances[photo_id] -= 1
            self._last_paid[photo_id] = self._votes


class PairingPolicy:
    name = "base"

    def __init__(
        self, photo_ids: list[str], system: RatingSystem, karma: KarmaLedger,
        target_rating_deviation: float = TARGET_RATING_DEVIATION,
    ):
        self._photo_ids = list(photo_ids)
        self._system = system
        self._karma = karma
        self._target_rating_deviation = target_rating_deviation

    def next_pair(self, voter_id: str, rng: random.Random) -> tuple[str, str] | None:
        """(subject, opponent) for this voter, or None if this voter has nothing left to see."""
        raise NotImplementedError

    def record_pair(self, voter_id: str, photo_a: str, photo_b: str) -> None:
        pass

    def add_photo(self, photo_id: str) -> None:
        self._photo_ids.append(photo_id)


def _fresh_partners(photo_ids: list[str]) -> dict[str, set[str]]:
    return {photo_id: {other for other in photo_ids if other != photo_id} for photo_id in photo_ids}


def _add_to_partners(remaining: dict[str, set[str]], photo_id: str) -> None:
    remaining[photo_id] = set(remaining)
    for other, partners in remaining.items():
        if other != photo_id:
            partners.add(photo_id)


def _pick_from_remaining(remaining: dict[str, set[str]], rng: random.Random) -> tuple[str, str] | None:
    # Matches the app's old pairing rule: a uniformly random anchor among
    # photos that still have an uncompared partner, then a random such partner.
    anchors = [photo_id for photo_id, partners in remaining.items() if partners]
    if not anchors:
        return None
    anchor = rng.choice(anchors)
    return anchor, rng.choice(sorted(remaining[anchor]))


def _mark_compared(remaining: dict[str, set[str]], photo_a: str, photo_b: str) -> None:
    remaining[photo_a].discard(photo_b)
    remaining[photo_b].discard(photo_a)


class GlobalUniquePairs(PairingPolicy):
    """Once anyone has compared a pair, nobody is ever shown it again."""

    name = "global"

    def __init__(self, photo_ids, *args):
        super().__init__(photo_ids, *args)
        self._remaining = _fresh_partners(self._photo_ids)

    def next_pair(self, voter_id, rng):
        return _pick_from_remaining(self._remaining, rng)

    def record_pair(self, voter_id, photo_a, photo_b):
        _mark_compared(self._remaining, photo_a, photo_b)

    def add_photo(self, photo_id):
        super().add_photo(photo_id)
        _add_to_partners(self._remaining, photo_id)


class PerVoterUniquePairs(PairingPolicy):
    """Each voter sees each pair at most once, but different voters can see
    the same pair. Pairs are otherwise random: the app's rule before
    app.matchmaking."""

    name = "per_voter"

    def __init__(self, photo_ids, *args):
        super().__init__(photo_ids, *args)
        self._remaining_by_voter: dict[str, dict[str, set[str]]] = {}

    def _remaining(self, voter_id):
        if voter_id not in self._remaining_by_voter:
            self._remaining_by_voter[voter_id] = _fresh_partners(self._photo_ids)
        return self._remaining_by_voter[voter_id]

    def next_pair(self, voter_id, rng):
        return _pick_from_remaining(self._remaining(voter_id), rng)

    def record_pair(self, voter_id, photo_a, photo_b):
        _mark_compared(self._remaining(voter_id), photo_a, photo_b)

    def add_photo(self, photo_id):
        super().add_photo(photo_id)
        for remaining in self._remaining_by_voter.values():
            _add_to_partners(remaining, photo_id)


class InformativePairs(PerVoterUniquePairs):
    """app.matchmaking: every pair scored by priority x benefit for this
    voter, drawn by score, with random opponents mixed in. Same
    once-per-voter pair rule as per_voter."""

    name = "informative"

    def _candidate(self, voter_id: str, photo_id: str) -> Candidate:
        rating, rating_deviation = self._system.estimate(photo_id)
        return Candidate(
            id=photo_id,
            rating=rating,
            rating_deviation=rating_deviation,
            voter_information=self._system.voter_information(voter_id, photo_id),
            funding=self._karma.funding(photo_id),
            votes_since_paid=self._karma.votes_since_paid(photo_id),
            target_rating_deviation=self._target_rating_deviation,
        )

    def next_pair(self, voter_id, rng):
        remaining = self._remaining(voter_id)
        compared = {
            frozenset((photo_id, other))
            for photo_id in self._photo_ids
            for other in self._photo_ids
            if other != photo_id and other not in remaining[photo_id]
        }
        pair = pick_pair([self._candidate(voter_id, photo_id) for photo_id in self._photo_ids], compared, rng)
        return None if pair is None else (pair[0].id, pair[1].id)


class RandomPairs(PairingPolicy):
    """Any two distinct photos, repeats allowed."""

    name = "random"

    def next_pair(self, voter_id, rng):
        photo_a, photo_b = rng.sample(self._photo_ids, 2)
        return photo_a, photo_b


POLICIES = {
    policy.name: policy
    for policy in (GlobalUniquePairs, PerVoterUniquePairs, InformativePairs, RandomPairs)
}
