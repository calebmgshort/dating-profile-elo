import { expect, test } from "vitest";

import { flipLabel, placeToKeep } from "./flip";

test("the flip button names the other profile only when that tells them apart", () => {
  const named = (display_name: string) => ({ display_name });
  expect(flipLabel(named("Sam"), named("Alex"))).toBe("Flip to Alex");
  expect(flipLabel(named("Sam"), named("sam "))).toBe("Flip to other");
  expect(flipLabel(named("Sam"), named(""))).toBe("Flip to other");
});

test("a flip holds still the first part on screen, or the last if all start above it", () => {
  const photo = { section: "photo", top: -300 };
  const chips = { section: "chips", top: 180 };
  const bio = { section: "bio", top: 240 };
  expect(placeToKeep([photo, chips, bio])).toEqual(chips);
  expect(placeToKeep([photo, { ...chips, top: -90 }, { ...bio, top: -30 }])).toEqual({ section: "bio", top: -30 });
  expect(placeToKeep([])).toBeNull();
});
