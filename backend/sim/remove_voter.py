"""How much do ratings move when one voter's votes are removed and the rest
replayed? (docs/design/guest-voting.md, "Measure first: removing a
suspended voter's votes".) Also: how well do the held-vote trolling checks
tell trolls from ordinary voters?

    python -m sim.remove_voter                       # every pool and kind, 20 seeds
    python -m sim.remove_voter --seeds 5 --pool small --kind troll_underdog

Each run builds a world, has its voters cast votes with the app's pairing
(sim.pairing.InformativePairs, i.e. app.matchmaking), with voter v0 being
the one later removed. Then it replays the same vote sequence twice with
the app's rating update: with every vote, and without v0's. That is exactly
what recompute_ratings would do after a suspension: everyone else's votes,
and the pairs they were shown, stay as they were.

Kinds of removed voter:
  typical            votes like everyone else, as often as everyone else
  heavy              votes like everyone else, but casts 20% of all votes
  troll_shown_first  always picks whichever profile was shown first
                     (to ratings this is the same as picking at random)
  troll_underdog     always picks the profile with the lower current rating
  troll_grudge       votes against one chosen profile whenever it's shown,
                     at random otherwise
Trolls cast 100 votes, the most a guest can hold.

The simulator has no response times, so the "fast" check isn't measured.
"""
import argparse
import math
import random
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

from app.elo import confidence_margin, expected_score
from app.matchmaking import target_rating_deviation

from sim.pairing import InformativePairs, KarmaLedger
from sim.systems import VoterAwareGlicko
from sim.world import World, build_world

REMOVED = "v0"
N_PHOTOS = 50
N_VOTES = 2000
PHOTO_SPREAD = 200.0
TASTE_SPREAD = 150.0
TROLL_VOTES = 100
HEAVY_SHARE = 0.2

# The trolling checks, as proposed in the design doc.
SHOWN_FIRST_MIN_VOTES = 20
SHOWN_FIRST_SHARE = 0.9
FAVOURITE_EXPECTED = 0.8
FAVOURITE_MIN_VOTES = 15
FAVOURITE_MAX_AGREEMENT = 0.6  # chosen from this script's own results; see the design doc

POOLS = {"small": 20, "crowd": 100}  # number of voters
KINDS = ("typical", "heavy", "troll_shown_first", "troll_underdog", "troll_grudge")


@dataclass
class Vote:
    voter_id: str
    winner_id: str
    loser_id: str
    shown_first_id: str


@dataclass
class RunResult:
    removed_votes: int
    # Per photo, |rating with - rating without|, split by whether the removed
    # voter voted on it.
    touched_shift: list[float]
    other_shift: list[float]
    touched_outside_range: int
    other_outside_range: int
    touched_crossed_half: int
    other_crossed_half: int
    # Per photo, the largest change to any before/after value stored with
    # one of its votes: how far its rating chart moves.
    touched_chart: list[float]
    other_chart: list[float]
    # Mean |rating - truth| over touched photos, with and without the voter.
    touched_error_with: float
    touched_error_without: float
    # The trolling checks: (enough votes to check, flagged) for the removed
    # voter, and the same counts over every other voter.
    removed_shown_first: tuple[bool, bool]
    removed_favourite: tuple[bool, bool]
    removed_favourite_votes: int
    others_shown_first: tuple[int, int] = (0, 0)
    others_favourite: tuple[int, int] = (0, 0)


def _activity(pool_voters: int, kind: str) -> list[float]:
    if kind == "typical":
        share = 1 / pool_voters
    elif kind == "heavy":
        share = HEAVY_SHARE
    else:
        share = TROLL_VOTES / N_VOTES
    return [share] + [(1 - share) / (pool_voters - 1)] * (pool_voters - 1)


def _troll_pick(kind: str, a: str, b: str, shown_first: str, system: VoterAwareGlicko, grudge: str,
                rng: random.Random) -> str:
    if kind == "troll_shown_first":
        return shown_first
    if kind == "troll_underdog":
        return a if system.estimate(a)[0] < system.estimate(b)[0] else b
    if grudge in (a, b):
        return b if grudge == a else a
    return a if rng.random() < 0.5 else b


def cast_votes(world: World, kind: str, pool_voters: int, rng: random.Random) -> list[Vote]:
    system = VoterAwareGlicko(world.photo_ids)
    pairing = InformativePairs(world.photo_ids, system, KarmaLedger(), target_rating_deviation(pool_voters))
    grudge = rng.choice(world.photo_ids)
    votes: list[Vote] = []
    exhausted: set[str] = set()
    while len(votes) < N_VOTES:
        voter_id = world.pick_voter(rng, exclude=exhausted)
        if voter_id is None:
            break
        if voter_id == REMOVED and kind.startswith("troll") and \
                sum(v.voter_id == REMOVED for v in votes) >= TROLL_VOTES:
            exhausted.add(voter_id)  # a guest stops at the cap
            continue
        pair = pairing.next_pair(voter_id, rng)
        if pair is None:
            exhausted.add(voter_id)
            continue
        a, b = pair
        shown_first = a if rng.random() < 0.5 else b
        if voter_id == REMOVED and kind.startswith("troll"):
            winner = _troll_pick(kind, a, b, shown_first, system, grudge, rng)
            loser = b if winner == a else a
        else:
            winner, loser = world.cast_vote(voter_id, a, b, rng)
        system.record_vote(voter_id, winner, loser)
        pairing.record_pair(voter_id, a, b)
        votes.append(Vote(voter_id, winner, loser, shown_first))
    return votes


def replay(votes: list[Vote], photo_ids: list[str], skip: str | None):
    """The final system, and for each replayed vote (by index) the stored
    (winner before, loser before, winner after, loser after) ratings."""
    system = VoterAwareGlicko(photo_ids)
    history: dict[int, tuple[float, float, float, float]] = {}
    for index, vote in enumerate(votes):
        if vote.voter_id == skip:
            continue
        before = system.estimate(vote.winner_id)[0], system.estimate(vote.loser_id)[0]
        system.record_vote(vote.voter_id, vote.winner_id, vote.loser_id)
        after = system.estimate(vote.winner_id)[0], system.estimate(vote.loser_id)[0]
        history[index] = before + after
    return system, history


def _top_half(system: VoterAwareGlicko, photo_ids: list[str]) -> set[str]:
    """Same rule as RankContext.in_top_half: rank (1 = best) with 2 * rank <= n + 1."""
    ordered = sorted(photo_ids, key=lambda p: -system.estimate(p)[0])
    return {p for rank, p in enumerate(ordered, start=1) if 2 * rank <= len(photo_ids) + 1}


def _mean_error(world: World, system: VoterAwareGlicko, photo_ids: list[str], group: set[str]) -> float:
    """Mean |estimate - truth| over group, after shifting estimates to the truth's average."""
    shift = statistics.mean(world.truth(p) for p in photo_ids) - statistics.mean(
        system.estimate(p)[0] for p in photo_ids
    )
    return statistics.mean(abs(system.estimate(p)[0] + shift - world.truth(p)) for p in group)


def _checks(votes: list[Vote], system: VoterAwareGlicko, ready_rd: float) -> tuple[tuple[bool, bool], tuple[bool, bool], int]:
    """(shown-first: enough votes, flagged), (against-the-crowd: enough, flagged),
    and how many votes qualified for the latter. Ratings are taken as they
    stand at screening time."""
    shown_first = sum(v.winner_id == v.shown_first_id for v in votes)
    enough_shown = len(votes) >= SHOWN_FIRST_MIN_VOTES
    share = shown_first / len(votes) if votes else 0.5
    flag_shown = enough_shown and (share >= SHOWN_FIRST_SHARE or share <= 1 - SHOWN_FIRST_SHARE)

    agreed = qualified = 0
    for vote in votes:
        winner_rating, winner_rd = system.estimate(vote.winner_id)
        loser_rating, loser_rd = system.estimate(vote.loser_id)
        if winner_rd > ready_rd or loser_rd > ready_rd:
            continue
        if expected_score(winner_rating, loser_rating, loser_rd) >= FAVOURITE_EXPECTED:
            qualified += 1
            agreed += 1
        elif expected_score(loser_rating, winner_rating, winner_rd) >= FAVOURITE_EXPECTED:
            qualified += 1
    enough_fav = qualified >= FAVOURITE_MIN_VOTES
    flag_fav = enough_fav and agreed / qualified <= FAVOURITE_MAX_AGREEMENT
    return (enough_shown, flag_shown), (enough_fav, flag_fav), qualified


def run_once(pool: str, kind: str, seed: int) -> RunResult:
    pool_voters = POOLS[pool]
    rng = random.Random(seed)
    world = build_world(rng, N_PHOTOS, pool_voters, PHOTO_SPREAD, TASTE_SPREAD, _activity(pool_voters, kind))
    votes = cast_votes(world, kind, pool_voters, rng)
    photos = world.photo_ids
    with_all, history_with = replay(votes, photos, skip=None)
    without, history_without = replay(votes, photos, skip=REMOVED)

    removed_votes = [v for v in votes if v.voter_id == REMOVED]
    touched = {p for v in removed_votes for p in (v.winner_id, v.loser_id)}
    others = set(photos) - touched

    shift = {p: abs(with_all.estimate(p)[0] - without.estimate(p)[0]) for p in photos}
    outside = {p for p in photos if shift[p] > confidence_margin(without.estimate(p)[1])}
    crossed = _top_half(with_all, photos) ^ _top_half(without, photos)

    chart = {p: 0.0 for p in photos}
    for index, after_removal in history_without.items():
        vote = votes[index]
        before_removal = history_with[index]
        for photo, i in ((vote.winner_id, 0), (vote.loser_id, 1)):
            moved = max(abs(before_removal[i] - after_removal[i]), abs(before_removal[i + 2] - after_removal[i + 2]))
            chart[photo] = max(chart[photo], moved)

    # Screening happens before the voter's votes count, so against the
    # ratings without them.
    ready_rd = target_rating_deviation(pool_voters)
    removed_shown, removed_fav, removed_qualified = _checks(removed_votes, without, ready_rd)
    others_shown = [0, 0]
    others_fav = [0, 0]
    by_voter: dict[str, list[Vote]] = {}
    for vote in votes:
        if vote.voter_id != REMOVED:
            by_voter.setdefault(vote.voter_id, []).append(vote)
    for voter_votes in by_voter.values():
        shown, fav, _ = _checks(voter_votes, without, ready_rd)
        others_shown[0] += shown[0]
        others_shown[1] += shown[1]
        others_fav[0] += fav[0]
        others_fav[1] += fav[1]

    return RunResult(
        removed_votes=len(removed_votes),
        touched_shift=[shift[p] for p in touched],
        other_shift=[shift[p] for p in others],
        touched_outside_range=len(outside & touched),
        other_outside_range=len(outside & others),
        touched_crossed_half=len(crossed & touched),
        other_crossed_half=len(crossed & others),
        touched_chart=[chart[p] for p in touched],
        other_chart=[chart[p] for p in others],
        touched_error_with=_mean_error(world, with_all, photos, touched) if touched else math.nan,
        touched_error_without=_mean_error(world, without, photos, touched) if touched else math.nan,
        removed_shown_first=removed_shown,
        removed_favourite=removed_fav,
        removed_favourite_votes=removed_qualified,
        others_shown_first=tuple(others_shown),
        others_favourite=tuple(others_fav),
    )


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return math.nan
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


@dataclass
class Summary:
    runs: list[RunResult] = field(default_factory=list)

    def line(self, side: str) -> str:
        shifts = [s for r in self.runs for s in getattr(r, f"{side}_shift")]
        charts = [s for r in self.runs for s in getattr(r, f"{side}_chart")]
        photos = len(shifts)
        outside = sum(getattr(r, f"{side}_outside_range") for r in self.runs)
        crossed = sum(getattr(r, f"{side}_crossed_half") for r in self.runs)
        if not photos:
            return f"  {side:<8} (none)"
        return (
            f"  {side:<8} {photos / len(self.runs):>5.1f} photos/run | rating shift median "
            f"{statistics.median(shifts):5.1f}  p95 {_percentile(shifts, 0.95):5.1f}  max {max(shifts):6.1f} | "
            f"outside ±95% {outside / photos:6.1%} | crossed top-half line {crossed / photos:6.1%} | "
            f"chart moves p95 {_percentile(charts, 0.95):5.1f}  max {max(charts):6.1f}"
        )


def _print(pool: str, kind: str, summary: Summary) -> None:
    runs = summary.runs
    print(f"\n== pool={pool} ({POOLS[pool]} voters)  removed={kind}  "
          f"votes removed/run={statistics.mean(r.removed_votes for r in runs):.0f}  seeds={len(runs)}")
    print(summary.line("touched"))
    print(summary.line("other"))
    errors = [(r.touched_error_with, r.touched_error_without) for r in runs if not math.isnan(r.touched_error_with)]
    if errors:
        with_mean = statistics.mean(e[0] for e in errors)
        without_mean = statistics.mean(e[1] for e in errors)
        print(f"  touched photos' mean |error| vs truth: with the voter {with_mean:.1f}, without {without_mean:.1f}"
              f" ({'removal helps' if without_mean < with_mean else 'removal hurts'} by {abs(with_mean - without_mean):.1f})")

    def rate(pairs: list[tuple[bool, bool]]) -> str:
        checked = [flagged for enough, flagged in pairs if enough]
        if not checked:
            return "never enough votes to check"
        return f"flagged {sum(checked)}/{len(checked)} checked runs"

    print(f"  checks on the removed voter: shown-first {rate([r.removed_shown_first for r in runs])}; "
          f"against-the-crowd {rate([r.removed_favourite for r in runs])} "
          f"(qualifying votes/run {statistics.mean(r.removed_favourite_votes for r in runs):.1f})")
    shown_checked = sum(r.others_shown_first[0] for r in runs)
    shown_flagged = sum(r.others_shown_first[1] for r in runs)
    fav_checked = sum(r.others_favourite[0] for r in runs)
    fav_flagged = sum(r.others_favourite[1] for r in runs)
    print(f"  false alarms on ordinary voters: shown-first {shown_flagged}/{shown_checked} checked; "
          f"against-the-crowd {fav_flagged}/{fav_checked} checked")


def _set_max_agreement(value: float) -> None:
    global FAVOURITE_MAX_AGREEMENT
    FAVOURITE_MAX_AGREEMENT = value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pool", default="all", help=f"comma-separated, or 'all': {', '.join(POOLS)}")
    parser.add_argument("--kind", default="all", help=f"comma-separated, or 'all': {', '.join(KINDS)}")
    parser.add_argument("--seeds", type=int, default=20)
    parser.add_argument(
        "--max-agreement", type=float, default=FAVOURITE_MAX_AGREEMENT,
        help="the against-the-crowd check flags a voter agreeing with clear favourites this often or less",
    )
    parser.add_argument("--workers", type=int, default=None, help="parallel processes (default: one per CPU)")
    args = parser.parse_args()

    pools = list(POOLS) if args.pool == "all" else args.pool.split(",")
    kinds = list(KINDS) if args.kind == "all" else args.kind.split(",")
    jobs = [(pool, kind, seed) for pool in pools for kind in kinds for seed in range(args.seeds)]
    summaries = {(pool, kind): Summary() for pool in pools for kind in kinds}
    with ProcessPoolExecutor(
        max_workers=args.workers, initializer=_set_max_agreement, initargs=(args.max_agreement,)
    ) as executor:
        for (pool, kind, _), result in zip(jobs, executor.map(run_once, *zip(*jobs))):
            summaries[(pool, kind)].runs.append(result)

    print(f"{N_PHOTOS} photos, {N_VOTES} votes, taste spread {TASTE_SPREAD:g}, app pairing and rating update.")
    print("touched = photos the removed voter voted on; other = every other photo.")
    for pool in pools:
        for kind in kinds:
            _print(pool, kind, summaries[(pool, kind)])


if __name__ == "__main__":
    main()
