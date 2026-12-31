import { expect, test } from "vitest";

import { pairNames, pickedLine, profileHeading } from "./pairLabels";

const named = (display_name: string) => ({ display_name });

test("the pair is named only when the names tell them apart", () => {
  expect(pairNames(named("Sam "), named("Alex"))).toEqual(["Sam", "Alex"]);
  expect(pairNames(named("Sam"), named("sam "))).toBeNull();
  expect(pairNames(named("Sam"), named(""))).toBeNull();
});

test("the line after a vote says what was picked", () => {
  expect(pickedLine(["Sam", "Alex"], 1)).toBe("You picked Alex");
  expect(pickedLine(null, 1)).toBe("You picked B");
  expect(pickedLine(["Sam", "Alex"], null)).toBe("You called it a tie");
});

test("a heading leaves out what's missing", () => {
  expect(profileHeading({ display_name: "Sam", age: 31 })).toBe("Sam, 31");
  expect(profileHeading({ display_name: "", age: null })).toBe("Unnamed");
});
