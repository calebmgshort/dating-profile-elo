// Run by backend/tests/test_elo_parity.py to check that this file's port of
// the Glicko-1 math stays in sync with backend/app/elo.py. Reads a JSON
// array of cases from the path given as argv[2], computes each one with
// this TypeScript implementation, and writes the results as JSON to stdout
// for the Python test to compare against its own (Python) computation.
import { readFile } from "node:fs/promises";

import {
  confidenceMargin,
  expectedScore,
  updateRatings,
  updateRatingsDraw,
} from "../src/elo";

interface UpdateCase {
  type: "update" | "update_draw";
  ratingA: number;
  rdA: number;
  ratingB: number;
  rdB: number;
}

interface MarginCase {
  type: "margin";
  ratingDeviation: number;
}

interface ExpectedScoreCase {
  type: "expected_score";
  rating: number;
  opponentRating: number;
  opponentRatingDeviation: number;
}

type Case = UpdateCase | MarginCase | ExpectedScoreCase;

async function main() {
  const fixturePath = process.argv[2];
  if (!fixturePath) {
    console.error("usage: tsx eloParityCheck.ts <fixture.json>");
    process.exit(1);
  }

  const cases: Case[] = JSON.parse(await readFile(fixturePath, "utf-8"));

  const results = cases.map((c) => {
    switch (c.type) {
      case "update": {
        const [ratingA, rdA, ratingB, rdB] = updateRatings(c.ratingA, c.rdA, c.ratingB, c.rdB);
        return { ratingA, rdA, ratingB, rdB };
      }
      case "update_draw": {
        const [ratingA, rdA, ratingB, rdB] = updateRatingsDraw(c.ratingA, c.rdA, c.ratingB, c.rdB);
        return { ratingA, rdA, ratingB, rdB };
      }
      case "margin":
        return { margin: confidenceMargin(c.ratingDeviation) };
      case "expected_score":
        return { expectedScore: expectedScore(c.rating, c.opponentRating, c.opponentRatingDeviation) };
    }
  });

  process.stdout.write(JSON.stringify(results));
}

main();
