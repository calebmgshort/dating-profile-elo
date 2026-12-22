// Who's visiting, as far as usage metrics go: random ids the browser makes up,
// sent with usage events (analytics.ts) and with every API call (api.ts), so
// events the server records itself line up with the browser's.
//
// Only when analytics are allowed (analyticsAllowed): not when the browser
// sends Global Privacy Control, and in Europe only after the visitor says
// yes (AnalyticsConsentBanner). Otherwise no ids are kept or sent.

const VISITOR_STORAGE_KEY = "analyticsVisitorId";
const SESSION_STORAGE_KEY = "analyticsSession";
const INTERNAL_STORAGE_KEY = "analyticsInternal";
// "yes" or "no", once the visitor has chosen (the banner, or the Privacy page).
const CONSENT_STORAGE_KEY = "analyticsConsent";

// A visit ends after this long without activity; the next event starts a new one.
const SESSION_TIMEOUT_MS = 30 * 60 * 1000;

function randomId(): string {
  return crypto.randomUUID().replace(/-/g, "");
}

// localStorage can be unavailable (some private modes) or throw; then ids
// just last as long as the page.
function readStorage(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Not saved; see readStorage.
  }
}

let fallbackVisitorId: string | null = null;

// One per browser, kept for good: the stand-in for "a person".
export function visitorId(): string {
  let id = readStorage(VISITOR_STORAGE_KEY) ?? fallbackVisitorId;
  if (!id) {
    id = randomId();
    writeStorage(VISITOR_STORAGE_KEY, id);
  }
  fallbackVisitorId = id;
  return id;
}

interface StoredSession {
  id: string;
  lastActivityAt: number;
}

let fallbackSession: StoredSession | null = null;
let startedThisPageLoad = false;

// One per visit, and this counts as activity in it. Kept in localStorage
// rather than sessionStorage, so a profile opened in a new tab is part of
// the same visit.
export function touchSession(): string {
  const now = Date.now();
  let session = fallbackSession;
  try {
    const stored = readStorage(SESSION_STORAGE_KEY);
    if (stored) {
      session = JSON.parse(stored) as StoredSession;
    }
  } catch {
    // Unreadable: start a new visit.
  }
  if (!session || now - session.lastActivityAt > SESSION_TIMEOUT_MS) {
    session = { id: randomId(), lastActivityAt: now };
    startedThisPageLoad = true;
  }
  fallbackSession = { id: session.id, lastActivityAt: now };
  writeStorage(SESSION_STORAGE_KEY, JSON.stringify(fallbackSession));
  return session.id;
}

// Whether a visit began since this page was loaded, rather than carrying on
// from another tab or before a reload: then the page's referrer is where the
// visit came from.
export function visitStartedThisPageLoad(): boolean {
  return startedThisPageLoad;
}

// ---- consent ----

// Time zones of the EU and EEA, the UK and Switzerland, where analytics wait
// for a yes. The site can't see where visitors are, so the browser's time
// zone stands in for it.
const EUROPEAN_ATLANTIC_ZONES = new Set([
  "Atlantic/Azores",
  "Atlantic/Canary",
  "Atlantic/Faroe",
  "Atlantic/Madeira",
  "Atlantic/Reykjavik",
]);

function inEurope(): boolean {
  try {
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone ?? "";
    return zone.startsWith("Europe/") || EUROPEAN_ATLANTIC_ZONES.has(zone);
  } catch {
    return false;
  }
}

// The browser's "don't sell or share my data" signal, which counts as a no.
export function globalPrivacyControl(): boolean {
  return (navigator as Navigator & { globalPrivacyControl?: boolean }).globalPrivacyControl === true;
}

function consentChoice(): "yes" | "no" | null {
  const value = readStorage(CONSENT_STORAGE_KEY);
  return value === "yes" || value === "no" ? value : null;
}

export function analyticsAllowed(): boolean {
  if (globalPrivacyControl()) {
    return false;
  }
  const choice = consentChoice();
  return choice ? choice === "yes" : !inEurope();
}

// Whether to show the banner: in Europe, before any choice.
export function shouldAskConsent(): boolean {
  return !globalPrivacyControl() && consentChoice() === null && inEurope();
}

const consentListeners = new Set<() => void>();

export function onConsentChange(listener: () => void): () => void {
  consentListeners.add(listener);
  return () => consentListeners.delete(listener);
}

function forgetIds(): void {
  for (const key of [VISITOR_STORAGE_KEY, SESSION_STORAGE_KEY]) {
    try {
      localStorage.removeItem(key);
    } catch {
      // Nothing stored to remove.
    }
  }
  fallbackVisitorId = null;
  fallbackSession = null;
}

export function setAnalyticsConsent(allowed: boolean): void {
  writeStorage(CONSENT_STORAGE_KEY, allowed ? "yes" : "no");
  if (!allowed) {
    forgetIds();
  }
  consentListeners.forEach((listener) => listener());
}

// A browser that isn't tracked keeps no ids, including ones from before.
if (!analyticsAllowed()) {
  forgetIds();
}

// Visiting any page with ?internal=1 marks this browser as the site owner's
// for good, so reports can leave its events out; ?internal=0 unmarks it.
const internalParam = new URLSearchParams(window.location.search).get("internal");
if (internalParam === "1") {
  writeStorage(INTERNAL_STORAGE_KEY, "1");
} else if (internalParam === "0") {
  try {
    localStorage.removeItem(INTERNAL_STORAGE_KEY);
  } catch {
    // Nothing stored to remove.
  }
}

export function isInternal(): boolean {
  return readStorage(INTERNAL_STORAGE_KEY) === "1";
}
