import { expect, test } from "vitest";

import { pairNames, pickLabel, pickedLine, seeOtherFirst, swipeHint, swipeOutcome, tabLabel } from "./flip";

const named = (display_name: string) => ({ display_name });

test("the pair is named only when the names tell them apart", () => {
  expect(pairNames(named("Sam "), named("Alex"))).toEqual(["Sam", "Alex"]);
  expect(pairNames(named("Sam"), named("sam "))).toBeNull();
  expect(pairNames(named("Sam"), named(""))).toBeNull();
});

test("labels fall back to first, second and the other one", () => {
  expect(tabLabel(["Sam", "Alex"], 1)).toBe("Alex");
  expect(tabLabel(null, 0)).toBe("First");
  expect(tabLabel(null, 1)).toBe("Second");
  expect(pickLabel(["Sam", "Alex"], 1)).toBe("Pick Alex");
  expect(pickLabel(null, 0)).toBe("Pick this one");
});

test("the hint points to the other card until both are seen", () => {
  expect(swipeHint(["Sam", "Alex"], 0, false)).toBe("Swipe left to see Alex");
  expect(swipeHint(["Sam", "Alex"], 1, false)).toBe("Swipe left to see Sam");
  expect(swipeHint(null, 0, false)).toBe("Swipe left to see the other one");
  expect(swipeHint(["Sam", "Alex"], 0, true)).toBe("Swipe right or tap the heart to pick");
  expect(seeOtherFirst(["Sam", "Alex"], 0)).toBe("See Alex first");
  expect(seeOtherFirst(null, 1)).toBe("See the other one first");
});

test("a drag counts only past the threshold", () => {
  expect(swipeOutcome(-90, 90)).toBe("left");
  expect(swipeOutcome(120, 90)).toBe("right");
  expect(swipeOutcome(89, 90)).toBeNull();
  expect(swipeOutcome(-30, 90)).toBeNull();
});

test("the line after a vote says what was picked", () => {
  expect(pickedLine(["Sam", "Alex"], 1)).toBe("You picked Alex");
  expect(pickedLine(null, 0)).toBe("You picked the first one");
  expect(pickedLine(["Sam", "Alex"], null)).toBe("You couldn't decide");
});
