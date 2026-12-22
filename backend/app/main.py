import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

# Local settings (e.g. the mail server) from backend/.env, if there is one.
# Real environment variables win, so a deployed server sets them directly.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from app.db import engine, get_session, init_db  # noqa: E402
from app.notifications import sweep_forever  # noqa: E402
from app.routers import (  # noqa: E402
    admin,
    auth,
    comparisons,
    contact,
    events,
    feedback,
    karma,
    moderation,
    notifications,
    photos,
    profiles,
    store,
    users,
)
from app.server_errors import record_server_error  # noqa: E402
from app.storage import init_storage  # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    init_storage()
    # Sends the hourly notification email digests as they come due. Off in
    # tests (NOTIFICATION_SWEEP=off), which call it directly.
    sweep = None
    if os.environ.get("NOTIFICATION_SWEEP", "on") != "off":
        sweep = asyncio.create_task(sweep_forever(engine))
    yield
    if sweep is not None:
        sweep.cancel()


app = FastAPI(title="Profile Elo Service", lifespan=lifespan)

@app.exception_handler(Exception)
def server_error(request: Request, exc: Exception) -> JSONResponse:
    """Any crash: record it (app.server_errors), so the admins hear about
    it. Starlette still logs the traceback afterwards."""
    route = request.scope.get("route")
    path = getattr(route, "path", None) or request.url.path
    # The app's database, or the test one when a test has swapped it in.
    sessions = request.app.dependency_overrides.get(get_session, get_session)()
    try:
        record_server_error(next(sessions), request.method, path, exc)
    except Exception:
        pass  # record_server_error logs its own failures; this is opening the session.
    finally:
        sessions.close()
    return JSONResponse({"detail": "Internal Server Error"}, status_code=500)


app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://localhost:\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(photos.router)
app.include_router(profiles.router)
app.include_router(comparisons.router)
app.include_router(contact.router)
app.include_router(users.router)
app.include_router(feedback.router)
app.include_router(notifications.router)
app.include_router(moderation.router)
app.include_router(admin.router)
app.include_router(events.router)
app.include_router(karma.router)
app.include_router(store.router)
