import { expect, test } from "vitest";

import { albumHintDone, finishAlbumHint } from "./albumHint";

test("the album hint goes away for good after the first page through", () => {
  expect(albumHintDone()).toBe(false);
  finishAlbumHint();
  expect(albumHintDone()).toBe(true);
  finishAlbumHint();
  expect(albumHintDone()).toBe(true);
});
