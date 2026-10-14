"""Runs scenarios over many random seeds and prints a results table.

    python -m sim.run                                   # every scenario
    python -m sim.run --scenario heavy_voter --seeds 50
    python -m sim.run --scenario crowd,heavy_voter --tau 0,75,150,300
    python -m sim.run --pairing per_voter
    python -m sim.run --system current_glicko,voter_aware --system-tau 100
"""
import argparse
import math
import random
from dataclasses import dataclass, fields

from sim.metrics import Metrics, measure
from sim.pairing import POLICIES
from sim.scenarios import SCENARIOS, Scenario
from sim.systems import SYSTEMS, make_system
from sim.world import build_world


@dataclass
class CheckpointResult:
    target_votes: int
    votes_cast: int
    metrics: Metrics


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
    pairing = POLICIES[pairing_name](world.photo_ids)

    results = []
    votes_cast = 0
    exhausted_voters: set[str] = set()
    for target in scenario.checkpoints:
        while votes_cast < target:
            voter_id = world.pick_voter(rng, exclude=exhausted_voters)
            if voter_id is None:
                break  # nobody has any pair left to vote on
            pair = pairing.next_pair(voter_id, rng)
            if pair is None:
                exhausted_voters.add(voter_id)
                continue
            winner_id, loser_id = world.cast_vote(voter_id, *pair, rng)
            system.record_vote(voter_id, winner_id, loser_id)
            pairing.record_pair(voter_id, *pair)
            votes_cast += 1
        results.append(CheckpointResult(target, votes_cast, measure(world, system)))
    return results


@dataclass
class Summary:
    """Mean and standard deviation of one metric across seeds."""

    mean: float
    spread: float

    def format(self, decimals: int) -> str:
        return f"{self.mean:.{decimals}f}±{self.spread:.{decimals}f}"


def _summarize(values: list[float]) -> Summary:
    mean = sum(values) / len(values)
    spread = math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))
    return Summary(mean, spread)


def run_scenario(
    scenario: Scenario, system_name: str, pairing_name: str, seeds: int, system_tau: float | None = None
) -> list[tuple[int, float, dict[str, Summary]]]:
    """For each checkpoint: (target votes, mean votes actually cast,
    {metric name: Summary across seeds})."""
    runs = [run_once(scenario, system_name, pairing_name, seed, system_tau) for seed in range(seeds)]
    rows = []
    for index, target in enumerate(scenario.checkpoints):
        at_checkpoint = [run[index] for run in runs]
        votes_cast = sum(result.votes_cast for result in at_checkpoint) / len(at_checkpoint)
        summaries = {
            metric.name: _summarize([getattr(result.metrics, metric.name) for result in at_checkpoint])
            for metric in fields(Metrics)
        }
        rows.append((target, votes_cast, summaries))
    return rows


# (metric, column header, decimal places)
_COLUMNS = [
    ("coverage_95", "95% cover", 2),
    ("z_rms", "z rms", 2),
    ("rank_coverage", "rank cover", 2),
    ("spearman", "spearman", 2),
    ("mean_abs_error", "abs err", 0),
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
    header = f"{'votes':>6} {'cast':>6} " + " ".join(f"{label:>13}" for _, label, _ in _COLUMNS)
    print(header)
    print("-" * len(header))
    for target, votes_cast, summaries in run_scenario(scenario, system_name, pairing_name, seeds, system_tau):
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
    parser.add_argument("--pairing", default="global", choices=sorted(POLICIES))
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
            _print_table(scenario, system_name, args.pairing, args.seeds, args.system_tau)


if __name__ == "__main__":
    main()
