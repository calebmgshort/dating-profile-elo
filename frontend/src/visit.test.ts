// What the privacy policy promises about analytics: no ids are kept in a
// browser that hasn't allowed them.
import { afterEach, expect, test, vi } from "vitest";

/** Loads visit.ts afresh, as opening the page would, in a pretend browser. */
async function openPage({ zone = "America/Los_Angeles", gpc = false, stored = {} as Record<string, string> } = {}) {
  const storage = new Map(Object.entries(stored));
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => void storage.set(key, value),
    removeItem: (key: string) => void storage.delete(key),
  });
  vi.stubGlobal("navigator", { globalPrivacyControl: gpc });
  vi.stubGlobal("window", { location: { search: "" } });
  vi.spyOn(Intl, "DateTimeFormat").mockReturnValue({
    resolvedOptions: () => ({ timeZone: zone }),
  } as Intl.DateTimeFormat);
  vi.resetModules();
  return { storage, visit: await import("./visit") };
}

const IDS = { analyticsVisitorId: "v", analyticsSession: "s" };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("outside Europe analytics are on, without asking", async () => {
  const { visit } = await openPage();
  expect(visit.analyticsAllowed()).toBe(true);
  expect(visit.shouldAskConsent()).toBe(false);
});

test.each(["Europe/Berlin", "Europe/London", "Atlantic/Canary"])("in %s they wait for a yes", async (zone) => {
  const { visit, storage } = await openPage({ zone, stored: IDS });
  expect(visit.analyticsAllowed()).toBe(false);
  expect(visit.shouldAskConsent()).toBe(true);
  expect(storage.size).toBe(0);

  visit.setAnalyticsConsent(true);
  expect(visit.analyticsAllowed()).toBe(true);
  expect(visit.shouldAskConsent()).toBe(false);
});

test("Global Privacy Control wins over an earlier yes", async () => {
  const { visit, storage } = await openPage({ gpc: true, stored: { ...IDS, analyticsConsent: "yes" } });
  expect(visit.analyticsAllowed()).toBe(false);
  expect(visit.shouldAskConsent()).toBe(false);
  expect([...storage.keys()]).toEqual(["analyticsConsent"]);
});

test("turning analytics off forgets the ids", async () => {
  const { visit, storage } = await openPage();
  visit.visitorId();
  visit.touchSession();
  expect(storage.size).toBe(2);
  visit.setAnalyticsConsent(false);
  expect([...storage]).toEqual([["analyticsConsent", "no"]]);
});
