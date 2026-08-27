"""Checks that frontend/src/elo.ts (the welcome-page demo's client-side port
of this module) stays numerically in sync with app/elo.py. The two are
maintained by hand as separate files rather than shared code - see the
comment atop frontend/src/elo.ts for why - so this test is what actually
catches the two silently drifting apart, e.g. if a constant or formula gets
tweaked in one file and not the other.

It generates random inputs, computes the expected outputs with this
(Python) implementation, then bundles the TypeScript implementation with
esbuild (already vendored as a transitive dependency of vite - no extra
package install needed) and runs it under plain Node, asserting the two
agree within floating-point tolerance.
"""
import json
import random
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from app.elo import confidence_margin, expected_score, update_ratings, update_ratings_draw

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
COMPARATOR_SCRIPT = FRONTEND_DIR / "scripts" / "eloParityCheck.ts"
ESBUILD_BIN = FRONTEND_DIR / "node_modules" / ".bin" / "esbuild"

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or not ESBUILD_BIN.exists(),
    reason="Node.js and the frontend's esbuild dependency are required for this test",
)


def _generate_cases(count: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    kinds = ["update", "update_draw", "margin", "expected_score"]
    cases = []
    for _ in range(count):
        rating_a = rng.uniform(800, 2200)
        rd_a = rng.uniform(30, 350)
        rating_b = rng.uniform(800, 2200)
        rd_b = rng.uniform(30, 350)
        kind = rng.choice(kinds)
        if kind in ("update", "update_draw"):
            cases.append(
                {"type": kind, "ratingA": rating_a, "rdA": rd_a, "ratingB": rating_b, "rdB": rd_b}
            )
        elif kind == "margin":
            cases.append({"type": "margin", "ratingDeviation": rd_a})
        else:
            cases.append(
                {
                    "type": "expected_score",
                    "rating": rating_a,
                    "opponentRating": rating_b,
                    "opponentRatingDeviation": rd_b,
                }
            )
    return cases


def _python_result(case: dict) -> dict:
    if case["type"] == "update":
        winner_rating, winner_rd, loser_rating, loser_rd = update_ratings(
            case["ratingA"], case["rdA"], case["ratingB"], case["rdB"]
        )
        return {"ratingA": winner_rating, "rdA": winner_rd, "ratingB": loser_rating, "rdB": loser_rd}
    if case["type"] == "update_draw":
        rating_a, rd_a, rating_b, rd_b = update_ratings_draw(
            case["ratingA"], case["rdA"], case["ratingB"], case["rdB"]
        )
        return {"ratingA": rating_a, "rdA": rd_a, "ratingB": rating_b, "rdB": rd_b}
    if case["type"] == "margin":
        return {"margin": confidence_margin(case["ratingDeviation"])}
    return {
        "expectedScore": expected_score(
            case["rating"], case["opponentRating"], case["opponentRatingDeviation"]
        )
    }


def _run_typescript(cases: list[dict]) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        fixture_path = Path(tmp) / "elo_cases.json"
        fixture_path.write_text(json.dumps(cases))
        bundle_path = Path(tmp) / "eloParityCheck.mjs"

        build = subprocess.run(
            [
                str(ESBUILD_BIN),
                str(COMPARATOR_SCRIPT),
                "--bundle",
                "--platform=node",
                "--format=esm",
                f"--outfile={bundle_path}",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert build.returncode == 0, build.stderr

        run = subprocess.run(
            ["node", str(bundle_path), str(fixture_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert run.returncode == 0, run.stderr
        return json.loads(run.stdout)


def test_typescript_port_matches_python_implementation():
    cases = _generate_cases(count=200, seed=1234)
    ts_results = _run_typescript(cases)
    assert len(ts_results) == len(cases)

    for case, ts_result in zip(cases, ts_results):
        py_result = _python_result(case)
        for key, py_value in py_result.items():
            assert ts_result[key] == pytest.approx(py_value, rel=1e-9), (
                f"mismatch for case {case}: python={py_result} typescript={ts_result}"
            )
