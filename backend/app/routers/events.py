"""Usage events from the browser (frontend/src/analytics.ts), for metrics
like visits, unique visitors and the order people move through the site.
Events the server records itself are in app.analytics."""
import json
import re
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlmodel import Session

from app.auth import get_current_user_optional
from app.db import get_session
from app.models import Event, User
from app.schemas import EventBatch

router = APIRouter(prefix="/events", tags=["events"])

MAX_PROPERTIES_LENGTH = 1000  # as JSON

# An event can wait in the browser's queue a while (a laptop asleep), but
# not this long; older claims are clamped to it.
MAX_EVENT_AGE = timedelta(hours=1)

# Events per IP address per window, kept in memory: enough for anyone
# clicking about, not for filling the table. Resets when the server restarts,
# which is fine for this.
RATE_LIMIT = 600
RATE_LIMIT_WINDOW_SECONDS = 600
_windows: dict[str, tuple[float, int]] = {}

# Crawlers and scripted browsers aren't visitors.
_BOT_USER_AGENT = re.compile(r"bot|crawl|spider|slurp|headless|preview|python|curl|wget", re.IGNORECASE)


def _over_rate_limit(ip: str, count: int) -> bool:
    now = time.monotonic()
    if len(_windows) > 10_000:  # forget finished windows now and then
        for key, (start, _) in list(_windows.items()):
            if now - start >= RATE_LIMIT_WINDOW_SECONDS:
                del _windows[key]
    start, used = _windows.get(ip, (now, 0))
    if now - start >= RATE_LIMIT_WINDOW_SECONDS:
        start, used = now, 0
    if used + count > RATE_LIMIT:
        return True
    _windows[ip] = (start, used + count)
    return False


@router.post("", status_code=204)
def record_events(
    batch: EventBatch,
    request: Request,
    session: Session = Depends(get_session),
    current_user: User | None = Depends(get_current_user_optional),
):
    if _BOT_USER_AGENT.search(request.headers.get("user-agent") or ""):
        return Response(status_code=204)
    for event in batch.events:
        if len(json.dumps(event.properties)) > MAX_PROPERTIES_LENGTH:
            raise HTTPException(status_code=400, detail="Event properties too large")

    ip = request.client.host if request.client else ""
    if _over_rate_limit(ip, len(batch.events)):
        raise HTTPException(status_code=429, detail="Too many events")

    now = datetime.now(timezone.utc)
    for event in batch.events:
        session.add(
            Event(
                occurred_at=now - min(timedelta(milliseconds=event.ms_ago), MAX_EVENT_AGE),
                visitor_id=batch.visitor_id,
                session_id=batch.session_id,
                user_id=current_user.id if current_user else None,
                name=event.name,
                path=event.path,
                properties=event.properties,
                referrer=event.referrer,
                internal=batch.internal,
            )
        )
    session.commit()
    return Response(status_code=204)
