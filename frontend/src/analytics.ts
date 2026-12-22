// Usage events - page views and clicks on elements with a data-track
// attribute - sent in batches to POST /events for metrics like visits, unique
// visitors and the order people move through the site. See
// backend/app/routers/events.py; the server records the events that matter
// most (signups, votes, ...) itself.
import { API_URL, getAuthToken } from "./api";
import { analyticsAllowed, isInternal, onConsentChange, touchSession, visitorId, visitStartedThisPageLoad } from "./visit";

// Mirrors EventName in backend/app/schemas.py.
type EventName = "page_view" | "click";

interface QueuedEvent {
  name: EventName;
  path: string;
  properties: Record<string, unknown>;
  referrer: string | null;
  queuedAt: number;
}

const FLUSH_INTERVAL_MS = 5000;
// The server takes at most this many per request.
const MAX_BATCH = 50;

let queue: QueuedEvent[] = [];
// The first page view of each page load says where the visit came from.
let firstPageView = true;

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
  if (!analyticsAllowed()) {
    return;
  }
  const sessionId = touchSession();
  const token = getAuthToken();
  if (sessionId !== queueSessionId || token !== queueToken) {
    flush();
    queueSessionId = sessionId;
    queueToken = token;
  }
  let referrer = null;
  if (name === "page_view" && firstPageView) {
    firstPageView = false;
    referrer = visitStartedThisPageLoad() ? externalReferrer() : null;
  }
  queue.push({
    name,
    path: normalizePath(window.location.pathname),
    properties,
    referrer,
    queuedAt: Date.now(),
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
      body: JSON.stringify({
        visitor_id: visitorId(),
        session_id: queueSessionId,
        events,
        internal: isInternal(),
      }),
      keepalive: true,
    }).catch(() => {});
  }
  queue = [];
}

// A click on, or inside, an element with data-track="vote_pick" records a
// click event with target "vote_pick". Its other data-track-* attributes are
// added as properties: data-track-side="first" adds side "first".
function trackClick(event: MouseEvent): void {
  const element = event.target instanceof Element ? event.target.closest<HTMLElement>("[data-track]") : null;
  if (!element) {
    return;
  }
  const properties: Record<string, string> = {};
  for (const [key, value] of Object.entries(element.dataset)) {
    if (key === "track") {
      properties.target = value ?? "";
    } else if (key.startsWith("track")) {
      properties[key.charAt(5).toLowerCase() + key.slice(6)] = value ?? "";
    }
  }
  track("click", properties);
}

// Saying no drops anything not sent yet.
onConsentChange(() => {
  if (!analyticsAllowed()) {
    queue = [];
  }
});

// Capturing, so it sees the click before any handler can stop it.
document.addEventListener("click", trackClick, { capture: true });
setInterval(flush, FLUSH_INTERVAL_MS);
// The last chance before the tab is closed or put away.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") {
    flush();
  }
});
window.addEventListener("pagehide", flush);
