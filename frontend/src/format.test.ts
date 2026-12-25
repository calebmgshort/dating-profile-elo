import { expect, test } from "vitest";

import { ageOn } from "./age";
import type { Profile } from "./api";
import { cmToFeetInches, feetInchesToCm, formatHeight } from "./height";
import { rankLabel } from "./ranking";
import { formatDollars } from "./store";

test("age goes up on the birthday, not before", () => {
  expect(ageOn("2000-06-15", new Date(2018, 5, 14))).toBe(17);
  expect(ageOn("2000-06-15", new Date(2018, 5, 15))).toBe(18);
  expect(ageOn("2000-06-15", new Date(2018, 0, 31))).toBe(17);
});

test("a height entered in feet and inches reads back the same", () => {
  for (let inches = 48; inches < 96; inches++) {
    const entered = { feet: Math.floor(inches / 12), inches: inches % 12 };
    expect(cmToFeetInches(feetInchesToCm(entered.feet, entered.inches))).toEqual(entered);
  }
  // Rounds up to 6′ 0″, never 5′ 12″.
  expect(formatHeight(182, "ftin")).toBe("6′ 0″");
});

function ranked(rank: number, total: number): Profile {
  return { ranking: { rank, total_profiles: total, rank_best: rank, rank_worst: rank } } as Profile;
}

test("the bottom half never sees its exact rank", () => {
  expect(rankLabel(ranked(5, 10))).toBe("Rank #5 of 10 · Top 50%");
  expect(rankLabel(ranked(6, 10))).toBe("Bottom 50%");
  expect(rankLabel(ranked(1, 1))).toBeUndefined();
});

test("prices show cents only when there are some", () => {
  expect(formatDollars(500)).toBe("$5");
  expect(formatDollars(1250)).toBe("$12.50");
});
