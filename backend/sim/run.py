"""Runs scenarios over many random seeds and prints a results table.

    python -m sim.run                                   # every scenario
    python -m sim.run --scenario heavy_voter --seeds 50
    python -m sim.run --scenario crowd,heavy_voter --tau 0,75,150,300
    python -m sim.run --pairing per_voter,informative
    python -m sim.run --system current_glicko,voter_aware --system-tau 100
"""
import argparse
import math
import random
from dataclasses import dataclass, fields

from app.matchmaking import Candidate, pays_for, target_rating_deviation

from sim.metrics import Metrics, measure
from sim.pairing import POLICIES, KarmaLedger
from sim.scenarios import SCENARIOS, Scenario
from sim.systems import SYSTEMS, make_system
from sim.world import build_world


@dataclass
class CheckpointResult:
    target_votes: int
    votes_cast: int
    # Metrics per group of photos present at the checkpoint: "all", plus
    # "karma" and "free" when the scenario has a karma tier.
    groups: dict[str, Metrics]
    # For each photo whose result was ready by this checkpoint, how many
    # votes it had been in when it first was.
    votes_at_target: dict[str, int]

    @property
    def metrics(self) -> Metrics:
        return self.groups["all"]


def run_once(
    scenario: Scenario, system_name: str, pairing_name: str, seed: int, system_tau: float | None = None
) -> list[CheckpointResult]:
    rng = random.Random(seed)
    world = build_world(
        rng,
        n_photos=scenario.n_photos,
        n_voters=scenario.n_voters,
        photo_spread=scenario.photo_spread,
        taste_spread=scenario.taste_spread,
        activity_weights=list(scenario.activity),
    )
    system = make_system(system_name, world.photo_ids, system_tau)
    karma_ids = {world.photo_ids[i] for i in scenario.karma_photo_indexes()}
    karma = KarmaLedger({photo_id: scenario.karma_per_active for photo_id in karma_ids})
    arrivals = sorted(zip(scenario.arrival_votes(), world.photo_ids))
    present = [photo_id for votes, photo_id in arrivals if votes == 0]
    pending = [(votes, photo_id) for votes, photo_id in arrivals if votes > 0]
    # Every simulated voter can vote on every photo.
    target_rd = target_rating_deviation(scenario.n_voters)
    pairing = POLICIES[pairing_name](present, system, karma, target_rd)

    appearances = {photo_id: 0 for photo_id in world.photo_ids}
    votes_at_target: dict[str, int] = {}
    results = []
    votes_cast = 0
    exhausted_voters: set[str] = set()
    for target in scenario.checkpoints:
        while votes_cast < target:
            while pending and pending[0][0] <= votes_cast:
                _, photo_id = pending.pop(0)
                present.append(photo_id)
                pairing.add_photo(photo_id)
                exhausted_voters.clear()  # a new photo gives everyone something new to see
            voter_id = world.pick_voter(rng, exclude=exhausted_voters)
            if voter_id is None:
                break  # nobody has any pair left to vote on
            pair = pairing.next_pair(voter_id, rng)
            if pair is None:
                exhausted_voters.add(voter_id)
                continue
            subject_id, opponent_id = pair
            # Whether the subject pays is decided on the ratings before the vote, as in the app.
            paid = pays_for(
                Candidate(subject_id, *system.estimate(subject_id), system.voter_information(voter_id, subject_id),
                          funding=karma.funding(subject_id)),
                Candidate(opponent_id, *system.estimate(opponent_id)),
            )
            winner_id, loser_id = world.cast_vote(voter_id, *pair, rng)
            system.record_vote(voter_id, winner_id, loser_id)
            pairing.record_pair(voter_id, *pair)
            karma.charge(subject_id, paid)
            votes_cast += 1
            for photo_id in pair:
                appearances[photo_id] += 1
                if photo_id not in votes_at_target and system.estimate(photo_id)[1] <= target_rd:
                    votes_at_target[photo_id] = appearances[photo_id]
        groups = {"all": measure(world, system, present, None, votes_at_target, target_rd)}
        if karma_ids:
            for name, members in (("karma", karma_ids), ("free", set(world.photo_ids) - karma_ids)):
                group_ids = [photo_id for photo_id in present if photo_id in members]
                groups[name] = measure(world, system, present, group_ids, votes_at_target, target_rd)
        results.append(CheckpointResult(target, votes_cast, groups, dict(votes_at_target)))
    return results


@dataclass
class Summary:
    """Mean and standard deviation of one metric across seeds (seeds where
    it's undefined, NaN, are left out)."""

    mean: float
    spread: float

    def format(self, decimals: int) -> str:
        if math.isnan(self.mean):
            return "-"
        return f"{self.mean:.{decimals}f}±{self.spread:.{decimals}f}"


def _summarize(values: list[float]) -> Summary:
    values = [v for v in values if not math.isnan(v)]
    if not values:
        return Summary(math.nan, math.nan)
    mean = sum(values) / len(values)
    spread = math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))
    return Summary(mean, spread)


Rows = list[tuple[int, float, dict[str, Summary]]]


def run_scenario_groups(
    scenario: Scenario, system_name: str, pairing_name: str, seeds: int, system_tau: float | None = None
) -> dict[str, Rows]:
    """For each photo group, for each checkpoint: (target votes, mean votes
    actually cast, {metric name: Summary across seeds})."""
    runs = [run_once(scenario, system_name, pairing_name, seed, system_tau) for seed in range(seeds)]
    grouped: dict[str, Rows] = {}
    for group in runs[0][0].groups:
        rows = []
        for index, target in enumerate(scenario.checkpoints):
            at_checkpoint = [run[index] for run in runs]
            votes_cast = sum(result.votes_cast for result in at_checkpoint) / len(at_checkpoint)
            summaries = {
                metric.name: _summarize([getattr(result.groups[group], metric.name) for result in at_checkpoint])
                for metric in fields(Metrics)
            }
            rows.append((target, votes_cast, summaries))
        grouped[group] = rows
    return grouped


def run_scenario(
    scenario: Scenario, system_name: str, pairing_name: str, seeds: int, system_tau: float | None = None
) -> Rows:
    """run_scenario_groups for the whole pool of photos."""
    return run_scenario_groups(scenario, system_name, pairing_name, seeds, system_tau)["all"]


# (metric, column header, decimal places)
_COLUMNS = [
    ("coverage_95", "95% cover", 2),
    ("z_rms", "z rms", 2),
    ("rank_coverage", "rank cover", 2),
    ("spearman", "spearman", 2),
    ("mean_abs_error", "abs err", 0),
    ("ready_share", "ready", 2),
    ("votes_to_target", "votes to rdy", 1),
]


def _print_table(
    scenario: Scenario, system_name: str, pairing_name: str, seeds: int, system_tau: float | None
) -> None:
    print(f"\n== {scenario.name}: {scenario.description}")
    print(
        f"   system={system_name}{'' if system_tau is None else f'(tau={system_tau:g})'} "
        f"pairing={pairing_name} seeds={seeds} "
        f"photos={scenario.n_photos} voters={scenario.n_voters} tau={scenario.taste_spread:g}"
    )
    for group, rows in run_scenario_groups(scenario, system_name, pairing_name, seeds, system_tau).items():
        if group != "all":
            print(f"   -- {group} tier only")
        header = f"{'votes':>6} {'cast':>6} " + " ".join(f"{label:>13}" for _, label, _ in _COLUMNS)
        print(header)
        print("-" * len(header))
        for target, votes_cast, summaries in rows:
            cells = " ".join(f"{summaries[key].format(decimals):>13}" for key, _, decimals in _COLUMNS)
            print(f"{target:>6} {votes_cast:>6.0f} {cells}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", default="all", help=f"comma-separated, or 'all': {', '.join(SCENARIOS)}")
    parser.add_argument("--system", default="current_glicko", help=f"comma-separated: {', '.join(SYSTEMS)}")
    parser.add_argument(
        "--system-tau", type=float, default=None,
        help="the taste spread voter-aware systems assume (default 150), separate from the world's real one",
    )
    parser.add_argument("--pairing", default="global", help=f"comma-separated: {', '.join(POLICIES)}")
    parser.add_argument("--seeds", type=int, default=50)
    parser.add_argument("--tau", default=None, help="comma-separated taste spreads to override each scenario's")
    args = parser.parse_args()

    names = list(SCENARIOS) if args.scenario == "all" else args.scenario.split(",")
    scenarios = [SCENARIOS[name] for name in names]
    if args.tau is not None:
        scenarios = [s.with_taste_spread(float(tau)) for s in scenarios for tau in args.tau.split(",")]

    print("Good values: 95% cover ~0.95, z rms ~1.00, rank cover ~0.95, spearman near 1, abs err low.")
    for scenario in scenarios:
        for system_name in args.system.split(","):
            for pairing_name in args.pairing.split(","):
                _print_table(scenario, system_name, pairing_name, args.seeds, args.system_tau)


if __name__ == "__main__":
    main()
