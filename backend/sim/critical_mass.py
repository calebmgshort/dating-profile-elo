"""Critical mass: how big (and how busy) the site has to be before credits
buy something worth paying for. Credits buy queue priority, which only
matters once (a) enough different people vote for a result to be reachable
quickly, and (b) profiles are competing for those votes.

    python -m sim.critical_mass                       # every size and scenario, 16 seeds
    python -m sim.critical_mass --sizes 20,50,100 --seeds 4 --scenario busy

Unlike sim.run, which counts votes, this simulates days: N registered users,
each active on a given day with their own probability and casting their own
number of votes per session. It uses the app's real matchmaking
(app.matchmaking.pick_pair and pays_for), voter-aware ratings
(sim.systems.VoterAwareGlicko), ready target (target_rating_deviation over
voters active in the last 30 days) and karma rules (1 karma per vote cast,
2 per paid vote received, 10 to start, one karma test at a time).

Users with a profile keep all their karma allocated to the one they're
testing; after a ready result, some submit a new variant. After a warm-up,
one focal user arrives with a fresh profile, in one of three arms run on
the same seed (so the same world):
    credits: allocates `credits` credits and never votes
    karma:   starts with 10 karma and votes `focal_votes` times every day
    free:    no allocation and never votes
and we measure how long its result takes to be ready.

Results (2026-12-03, 16 seeds; see docs/design/karma-store.md, "When credits
are worth buying"): below ~20 users nothing gets a result quickly however it
pays; from ~50 users (10 voting a day) credits get a result within about a
day; from ~100 they still do with several buyers competing. Credits beat
karma by much only on a busy site; on a healthy one, karma is within ~1.5x.
"""
import argparse
import math
import random
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

from app.elo import INITIAL_RATING_DEVIATION, STARTING_ELO
from app.matchmaking import MAX_TURNS_BEHIND, Candidate, pays_for, pick_pair, target_rating_deviation
from app.models import STARTING_KARMA, VOTE_COST, KARMA

from sim.systems import VoterAwareGlicko

TASTE_SPREAD = 150.0
PROFILE_SPREAD = 200.0
ACTIVE_VOTER_WINDOW_DAYS = 30  # app.pairing.ACTIVE_VOTER_WINDOW
KARMA_PER_PAID_VOTE = VOTE_COST[KARMA]
ARMS = ("credits", "karma", "free")


@dataclass(frozen=True)
class Config:
    n_users: int
    dau_share: float = 0.2          # mean share of registered users active on a given day
    session_mean: float = 15.0      # mean votes per active day
    profile_share: float = 0.7      # users who put a profile up for rating
    variant_rate: float = 0.5       # chance a user submits a new variant after a ready result
    buyer_share: float = 0.0        # share of other profile owners who fund with credits
    buyer_credits: int = 60
    warmup: int = 21                # days before the focal user arrives
    horizon: int = 14               # days after, before giving up
    arm: str = "credits"
    credits: int = 60               # the $10 pack
    focal_votes: int = 15
    seed: int = 0


SCENARIOS = {
    # Most people with a profile also vote a fair amount.
    "healthy": dict(profile_share=0.7, variant_rate=0.5, session_mean=15.0),
    # Lots of variants and lighter voting: profiles compete for votes.
    "busy": dict(profile_share=0.9, variant_rate=0.9, session_mean=8.0),
    # Busy, and 15% of profile owners also buy credits, competing with each other.
    "busy_buyers": dict(profile_share=0.9, variant_rate=0.9, session_mean=8.0, buyer_share=0.15),
}
SIZES = (10, 20, 35, 50, 75, 100, 150, 250, 400)


@dataclass
class _Profile:
    id: str
    owner: int
    true_score: float
    credits: int = 0
    # One currency per profile: a credit-funded one never falls back to karma.
    paid_with_credits: bool = False
    last_paid: int = 0
    submitted_day: float = 0.0
    ready_at: float | None = None
    paid_votes: int = 0
    appearances: int = 0
    voters: set = field(default_factory=set)


@dataclass
class Outcome:
    days_to_ready: float | None     # None: not ready within the horizon
    paid_votes: int                 # paid votes received by the end of the day it was ready
    distinct_voters: int
    focal_votes_cast: int
    active_voters_30d: int
    votes_per_day: float


class Community:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.rng = rng = random.Random(cfg.seed)
        n = cfg.n_users
        # Daily activity: Beta with mean dau_share, skewed (a few daily users, many occasional ones).
        concentration = 1.2
        self.activity = [
            rng.betavariate(cfg.dau_share * concentration, (1 - cfg.dau_share) * concentration) for _ in range(n)
        ]
        sigma = 0.8
        mu = math.log(cfg.session_mean) - sigma**2 / 2
        self.session = [max(1, round(rng.lognormvariate(mu, sigma))) for _ in range(n)]
        self.has_profile = [rng.random() < cfg.profile_share for _ in range(n)]
        self.buyer = [self.has_profile[i] and rng.random() < cfg.buyer_share for i in range(n)]
        self.focal = n  # the focal user's index
        self.karma = [STARTING_KARMA] * (n + 1)
        self.profiles: dict[str, _Profile] = {}
        self.current: dict[int, str] = {}  # owner -> the profile they're testing
        self.wants_variant: set[int] = set()
        self.system = VoterAwareGlicko([])
        self.compared: dict[int, set[frozenset[str]]] = {}
        self.tastes: dict[tuple[int, str], float] = {}
        self.last_vote_day: dict[int, int] = {}
        self.votes = 0
        self.day = 0
        self.focal_profile: _Profile | None = None
        self.focal_votes_cast = 0

    def submit(self, owner: int, when: float, credits: int = 0) -> _Profile:
        profile = _Profile(
            f"p{len(self.profiles)}", owner, self.rng.gauss(STARTING_ELO, PROFILE_SPREAD),
            credits=credits, paid_with_credits=credits > 0, last_paid=self.votes, submitted_day=when,
        )
        self.profiles[profile.id] = profile
        self.system._ratings[profile.id] = (STARTING_ELO, INITIAL_RATING_DEVIATION)
        self.current[owner] = profile.id
        return profile

    def funding(self, profile: _Profile) -> str | None:
        if profile.paid_with_credits:
            return "credits" if profile.credits >= 1 else None
        free_focal = profile.owner == self.focal and self.cfg.arm == "free"
        if self.current.get(profile.owner) == profile.id and self.karma[profile.owner] >= KARMA_PER_PAID_VOTE and not free_focal:
            return "karma"
        return None

    def _perceived(self, voter: int, profile_id: str) -> float:
        key = (voter, profile_id)
        if key not in self.tastes:
            self.tastes[key] = self.rng.gauss(0, TASTE_SPREAD)
        return self.profiles[profile_id].true_score + self.tastes[key]

    def vote(self, voter: int, when: float, target: float) -> bool:
        """One vote by `voter`; False if there's nothing left to show them."""
        funded = sum(1 for p in self.profiles.values() if self.funding(p))
        since_paid_cap = int(MAX_TURNS_BEHIND * max(funded, 1)) + 1
        candidates = []
        for p in self.profiles.values():
            if p.owner == voter:
                continue
            rating, rd = self.system.estimate(p.id)
            funding = self.funding(p)
            candidates.append(Candidate(
                id=p.id, rating=rating, rating_deviation=rd,
                voter_information=self.system.voter_information(str(voter), p.id),
                funding=funding,
                votes_since_paid=min(self.votes - p.last_paid, since_paid_cap) if funding else 0,
                target_rating_deviation=target,
            ))
        compared = self.compared.setdefault(voter, set())
        pair = pick_pair(candidates, compared, self.rng) if len(candidates) >= 2 else None
        if pair is None:
            return False
        subject, opponent = pair
        paid = pays_for(subject, opponent)
        a, b = subject.id, opponent.id
        gap = self._perceived(voter, a) - self._perceived(voter, b)
        winner, loser = (a, b) if self.rng.random() < 1 / (1 + 10 ** (-gap / 400)) else (b, a)
        self.system.record_vote(str(voter), winner, loser)
        compared.add(frozenset((a, b)))
        self.votes += 1
        self.karma[voter] += 1
        self.last_vote_day[voter] = self.day
        if paid:
            payer = self.profiles[a]
            if subject.funding == "credits":
                payer.credits -= 1
            else:
                self.karma[payer.owner] -= KARMA_PER_PAID_VOTE
            payer.last_paid = self.votes
            payer.paid_votes += 1
        for profile_id in (a, b):
            p = self.profiles[profile_id]
            p.appearances += 1
            p.voters.add(voter)
            if p.ready_at is None and self.system.estimate(profile_id)[1] <= target:
                p.ready_at = when
                if p.owner != self.focal and self.rng.random() < self.cfg.variant_rate:
                    self.wants_variant.add(p.owner)
        return True

    def _active_voters(self) -> int:
        return sum(1 for d in self.last_vote_day.values() if self.day - d < ACTIVE_VOTER_WINDOW_DAYS)

    def run(self) -> Outcome:
        cfg, rng = self.cfg, self.rng
        for day in range(cfg.warmup + cfg.horizon):
            self.day = day
            # The ready target for a profile excludes its owner.
            target = target_rating_deviation(max(self._active_voters() - 1, 0))
            if day == cfg.warmup:
                self.focal_profile = self.submit(self.focal, day, credits=cfg.credits if cfg.arm == "credits" else 0)
            # (start time within the day, user, votes this session)
            sessions = [(rng.random(), u, self.session[u]) for u in range(cfg.n_users) if rng.random() < self.activity[u]]
            if day >= cfg.warmup and cfg.arm == "karma":
                sessions.append((0.0 if day == cfg.warmup else rng.random(), self.focal, cfg.focal_votes))
            sessions.sort()
            for start, user, size in sessions:
                if user != self.focal and self.has_profile[user] and (
                    user not in self.current or user in self.wants_variant
                ):
                    self.wants_variant.discard(user)
                    self.submit(user, day + start, credits=cfg.buyer_credits if self.buyer[user] else 0)
                for k in range(size):
                    if not self.vote(user, day + start + k / 1440, target):
                        break
                    if user == self.focal:
                        self.focal_votes_cast += 1
            if self.focal_profile is not None and self.focal_profile.ready_at is not None:
                break
        focal = self.focal_profile
        return Outcome(
            days_to_ready=None if focal.ready_at is None else focal.ready_at - cfg.warmup,
            paid_votes=focal.paid_votes,
            distinct_voters=len(focal.voters),
            focal_votes_cast=self.focal_votes_cast,
            active_voters_30d=self._active_voters(),
            votes_per_day=self.votes / (self.day + 1),
        )


def simulate(cfg: Config) -> Outcome:
    return Community(cfg).run()


def _job(args: tuple[str, int, str, int]) -> tuple[tuple[str, int, str], Outcome]:
    scenario, n, arm, seed = args
    # Big communities reach a steady state sooner, and cost more per day.
    cfg = Config(n_users=n, arm=arm, seed=seed, warmup=21 if n <= 150 else 14, **SCENARIOS[scenario])
    return (scenario, n, arm), simulate(cfg)


def _days(outcomes: list[Outcome]) -> list[float]:
    return sorted(math.inf if o.days_to_ready is None else o.days_to_ready for o in outcomes)


def _format(days: float) -> str:
    if math.isinf(days):
        return "never"
    return f"{days * 24:.0f}h" if days < 2 else f"{days:.1f}d"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", default="all", help=f"comma-separated, or 'all': {', '.join(SCENARIOS)}")
    parser.add_argument("--sizes", default=",".join(map(str, SIZES)), help="registered users, comma-separated")
    parser.add_argument("--seeds", type=int, default=16)
    parser.add_argument("--workers", type=int, default=None)
    args = parser.parse_args()
    scenarios = list(SCENARIOS) if args.scenario == "all" else args.scenario.split(",")
    sizes = [int(n) for n in args.sizes.split(",")]

    jobs = [(s, n, a, seed) for s in scenarios for n in sizes for a in ARMS for seed in range(args.seeds)]
    jobs.sort(key=lambda job: -job[1])  # biggest first, so the pool doesn't end on one long job
    results: dict[tuple[str, int, str], list[Outcome]] = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for key, outcome in pool.map(_job, jobs, chunksize=1):
            results.setdefault(key, []).append(outcome)

    print(f"Days until the focal profile's result is ready: median / 80th percentile ('never' = not within "
          f"{Config.horizon} days). {args.seeds} seeds.")
    for scenario in scenarios:
        print(f"\n== {scenario}: {SCENARIOS[scenario]}")
        header = (f"{'users':>5} {'act30':>5} {'votes/d':>7} | {'credits':>13} {'karma':>13} {'free':>13} | "
                  f"{'x vs karma':>10} {'credits used':>12} {'karma votes':>11} {'voters':>6}")
        print(header)
        print("-" * len(header))
        for n in sizes:
            by_arm = {arm: results[(scenario, n, arm)] for arm in ARMS}
            days = {arm: _days(outcomes) for arm, outcomes in by_arm.items()}
            medians = {arm: statistics.median(d) for arm, d in days.items()}
            p80 = {arm: d[min(len(d) - 1, int(0.8 * len(d)))] for arm, d in days.items()}
            credits = by_arm["credits"]
            speedup = medians["karma"] / medians["credits"] if medians["credits"] and not math.isinf(medians["karma"]) else math.inf
            cells = " ".join(f"{_format(medians[a]) + '/' + _format(p80[a]):>13}" for a in ARMS)
            print(
                f"{n:>5} {statistics.mean(o.active_voters_30d for o in credits):>5.0f} "
                f"{statistics.mean(o.votes_per_day for o in credits):>7.0f} | {cells} | "
                f"{'-' if math.isinf(speedup) else f'{speedup:.1f}':>10} "
                f"{statistics.median(o.paid_votes for o in credits):>12.0f} "
                f"{statistics.median(o.focal_votes_cast for o in by_arm['karma']):>11.0f} "
                f"{statistics.median(o.distinct_voters for o in credits):>6.0f}"
            )


if __name__ == "__main__":
    main()
