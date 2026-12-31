import { expect, test } from "vitest";

import { pairNames, pickLabel, pickedLine, profileHeading } from "./pairLabels";

const named = (display_name: string) => ({ display_name });

test("the pair is named only when the names tell them apart", () => {
  expect(pairNames(named("Sam "), named("Alex"))).toEqual(["Sam", "Alex"]);
  expect(pairNames(named("Sam"), named("sam "))).toBeNull();
  expect(pairNames(named("Sam"), named(""))).toBeNull();
});

test("the pick button falls back to this one", () => {
  expect(pickLabel(["Sam", "Alex"], 1)).toBe("Pick Alex");
  expect(pickLabel(null, 0)).toBe("Pick this one");
});

test("the line after a vote says what was picked", () => {
  expect(pickedLine(["Sam", "Alex"], 1)).toBe("You picked Alex");
  expect(pickedLine(["Sam", "Alex"], 1, true)).toBe("You picked Alex");
  expect(pickedLine(null, 0)).toBe("You picked the first one");
  expect(pickedLine(null, 1, true)).toBe("You picked B");
  expect(pickedLine(["Sam", "Alex"], null)).toBe("You couldn't decide");
  expect(pickedLine(["Sam", "Alex"], null, true)).toBe("You called it a tie");
});

test("a heading leaves out what's missing", () => {
  expect(profileHeading({ display_name: "Sam", age: 31 })).toBe("Sam, 31");
  expect(profileHeading({ display_name: "", age: null })).toBe("Unnamed");
});
