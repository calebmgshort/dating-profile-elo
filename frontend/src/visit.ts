// Who's visiting, as far as usage metrics go: random ids the browser makes up,
// sent with usage events (analytics.ts) and with every API call (api.ts), so
// events the server records itself line up with the browser's.

const VISITOR_STORAGE_KEY = "analyticsVisitorId";
const SESSION_STORAGE_KEY = "analyticsSession";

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
