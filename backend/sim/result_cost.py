"""Estimates how many votes a profile needs before its result is ready, for
the site to quote until it has enough real results of its own
(app.result_cost). Re-run after changing the rating math, matchmaking or
the ready target:

    python -m sim.result_cost                 # writes app/result_cost_estimate.json
    python -m sim.result_cost --seeds 5 --out /tmp/estimate.json

Counts every vote a profile was in, as the subject or the opponent, using
the site's own rating system and matchmaking, in the scenario closest to a
real community: a few people vote a lot and most vote a little."""
import argparse
import json
import statistics
from pathlib import Path

from sim.run import run_once
from sim.scenarios import SCENARIOS

SCENARIO = "realistic_skew"
SYSTEM = "voter_aware"
PAIRING = "informative"
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "app" / "result_cost_estimate.json"


def build(seeds: int) -> dict:
    votes = []
    profiles = 0
    for seed in range(seeds):
        final = run_once(SCENARIOS[SCENARIO], SYSTEM, PAIRING, seed)[-1]
        votes += final.votes_at_target.values()
        profiles += SCENARIOS[SCENARIO].n_photos
    return {
        "median_votes": round(statistics.median(votes)),
        # The 80th percentile: 4 in 5 results were ready by then.
        "p80_votes": round(statistics.quantiles(votes, n=5)[3]),
        # Profiles that never got there in the run would push these up; the
        # estimate is only honest while this stays at (or near) 1.
        "share_ready": round(len(votes) / profiles, 3),
        "scenario": SCENARIO,
        "seeds": seeds,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, default=20)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    args.out.write_text(json.dumps(build(args.seeds), indent=2) + "\n")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
