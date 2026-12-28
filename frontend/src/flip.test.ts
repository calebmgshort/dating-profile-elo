import { expect, test } from "vitest";

import { pairNames, pickLabel, tabLabel } from "./flip";

const named = (display_name: string) => ({ display_name });

test("the pair is named only when the names tell them apart", () => {
  expect(pairNames(named("Sam "), named("Alex"))).toEqual(["Sam", "Alex"]);
  expect(pairNames(named("Sam"), named("sam "))).toBeNull();
  expect(pairNames(named("Sam"), named(""))).toBeNull();
});

test("the toggle falls back to first and second", () => {
  expect(tabLabel(["Sam", "Alex"], 1)).toBe("Alex");
  expect(tabLabel(null, 0)).toBe("First");
  expect(tabLabel(null, 1)).toBe("Second");
});

test("the pick button sends you to the other card until both are seen", () => {
  expect(pickLabel(["Sam", "Alex"], 0, false)).toBe("See Alex to vote");
  expect(pickLabel(["Sam", "Alex"], 1, false)).toBe("See Sam to vote");
  expect(pickLabel(["Sam", "Alex"], 1, true)).toBe("Pick Alex");
  expect(pickLabel(null, 0, false)).toBe("See the other one to vote");
  expect(pickLabel(null, 0, true)).toBe("Pick this one");
});
