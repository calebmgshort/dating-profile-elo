from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db import init_db
from app.routers import auth, comparisons, photos, profiles
from app.storage import init_storage


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    init_storage()
    yield


app = FastAPI(title="Profile Elo Service", lifespan=lifespan)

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
