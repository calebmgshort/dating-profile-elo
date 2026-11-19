// Usage events (page views for now), sent in batches to POST /events for
// metrics like visits and unique visitors. See backend/app/routers/events.py.
import { API_URL, getAuthToken } from "./api";

type EventName = "page_view";

interface QueuedEvent {
  name: EventName;
  path: string;
  properties: Record<string, unknown>;
  referrer: string | null;
  queuedAt: number;
}

const VISITOR_STORAGE_KEY = "analyticsVisitorId";
const SESSION_STORAGE_KEY = "analyticsSession";

// A visit ends after this long without activity; the next event starts a new one.
const SESSION_TIMEOUT_MS = 30 * 60 * 1000;
const FLUSH_INTERVAL_MS = 5000;
// The server takes at most this many per request.
const MAX_BATCH = 50;

let queue: QueuedEvent[] = [];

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
function visitorId(): string {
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

// One per visit. Kept in localStorage rather than sessionStorage, so a
// profile opened in a new tab is part of the same visit. Returns whether
// this event started a new visit.
function touchSession(now: number): { id: string; isNew: boolean } {
  let session = fallbackSession;
  try {
    const stored = readStorage(SESSION_STORAGE_KEY);
    if (stored) {
      session = JSON.parse(stored) as StoredSession;
    }
  } catch {
    // Unreadable: start a new visit.
  }
  const isNew = !session || now - session.lastActivityAt > SESSION_TIMEOUT_MS;
  const id = isNew ? randomId() : session!.id;
  fallbackSession = { id, lastActivityAt: now };
  writeStorage(SESSION_STORAGE_KEY, JSON.stringify(fallbackSession));
  return { id, isNew };
}

// The visit and login the queued events belong to. A batch is sent as one
// of each, so the queue is flushed whenever either changes - otherwise
// events from before a login would be sent as the user who then logged in.
let queueSessionId: string | null = null;
let queueToken: string | null = null;

// Ids in paths become placeholders, so every profile's edit page counts as
// the same page.
export function normalizePath(pathname: string): string {
  return pathname.replace(/^\/profiles\/[^/]+/, "/profiles/:id");
}

// Just the other site's host, and nothing when it's this site.
function externalReferrer(): string | null {
  if (!document.referrer) {
    return null;
  }
  try {
    const url = new URL(document.referrer);
    return url.host === window.location.host ? null : url.host.slice(0, 200);
  } catch {
    return null;
  }
}

export function track(name: EventName, properties: Record<string, unknown> = {}): void {
  const now = Date.now();
  const session = touchSession(now);
  const token = getAuthToken();
  if (session.id !== queueSessionId || token !== queueToken) {
    flush();
    queueSessionId = session.id;
    queueToken = token;
  }
  queue.push({
    name,
    path: normalizePath(window.location.pathname),
    properties,
    referrer: session.isNew ? externalReferrer() : null,
    queuedAt: now,
  });
}

function flush(): void {
  if (queue.length === 0 || !queueSessionId) {
    return;
  }
  const now = Date.now();
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (queueToken) {
    headers.Authorization = `Bearer ${queueToken}`;
  }
  for (let start = 0; start < queue.length; start += MAX_BATCH) {
    const events = queue.slice(start, start + MAX_BATCH).map(({ queuedAt, ...event }) => ({
      ...event,
      ms_ago: now - queuedAt,
    }));
    // keepalive lets the request finish after the tab closes. Lost events
    // aren't worth retrying.
    fetch(`${API_URL}/events`, {
      method: "POST",
      headers,
      body: JSON.stringify({ visitor_id: visitorId(), session_id: queueSessionId, events }),
      keepalive: true,
    }).catch(() => {});
  }
  queue = [];
}

setInterval(flush, FLUSH_INTERVAL_MS);
// The last chance before the tab is closed or put away.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") {
    flush();
  }
});
window.addEventListener("pagehide", flush);
