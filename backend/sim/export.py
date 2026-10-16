"""Writes the simulator's results to JSON for the frontend's How It Works page,
so the numbers shown there come straight from this code rather than being
copied by hand. Re-run after changing the rating math or the scenarios:

    python -m sim.export                     # writes frontend/src/simulationResults.json
    python -m sim.export --seeds 10 --out /tmp/results.json
"""
import argparse
import json
from pathlib import Path

from app.elo import VOTER_TASTE_SPREAD
from sim.run import run_scenario
from sim.scenarios import SCENARIOS

# Random pairs, each voter seeing each pair at most once: this page is about
# the rating math, so it's kept apart from matchmaking (which the
# "informative" policy simulates; see python -m sim.run --pairing).
PAIRING = "per_voter"
SYSTEMS = ("current_glicko", "voter_aware")
DEFAULT_OUT = Path(__file__).resolve().parents[2] / "frontend" / "src" / "simulationResults.json"


def build(seeds: int) -> dict:
    scenarios = []
    for scenario in SCENARIOS.values():
        results = {}
        for system_name in SYSTEMS:
            results[system_name] = [
                {
                    "votes": target,
                    **{name: round(summary.mean, 4) for name, summary in summaries.items()},
                    **{f"{name}_spread": round(summary.spread, 4) for name, summary in summaries.items()},
                }
                for target, _, summaries in run_scenario(scenario, system_name, PAIRING, seeds)
            ]
        scenarios.append({
            "name": scenario.name,
            "description": scenario.description,
            "n_photos": scenario.n_photos,
            "n_voters": scenario.n_voters,
            "taste_spread": scenario.taste_spread,
            "results": results,
        })
    return {
        "seeds": seeds,
        "pairing": PAIRING,
        "assumed_taste_spread": VOTER_TASTE_SPREAD,
        "scenarios": scenarios,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, default=50)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    args.out.write_text(json.dumps(build(args.seeds), indent=2) + "\n")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
