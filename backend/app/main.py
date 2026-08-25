from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlmodel import Session, SQLModel, col, select

from app.db import get_session, init_db
from app.elo import update_ratings
from app.models import Comparison, Photo
from app.pairing import pick_uncompared_pair
from app.storage import ALLOWED_CONTENT_TYPES, init_storage, photo_file_path, save_photo_file


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    init_storage()
    yield


app = FastAPI(title="Photo Elo Service", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/photos", response_model=Photo)
async def upload_photo(
    file: UploadFile = File(...), session: Session = Depends(get_session)
):
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported image type")

    photo = Photo(filename="", content_type=file.content_type)
    data = await file.read()
    photo.filename = save_photo_file(photo.id, file.content_type, data)

    session.add(photo)
    session.commit()
    session.refresh(photo)
    return photo


@app.get("/photos", response_model=list[Photo])
def list_photos(session: Session = Depends(get_session)):
    return session.exec(select(Photo).order_by(col(Photo.created_at))).all()


@app.get("/photos/{photo_id}", response_model=Photo)
def get_photo(photo_id: str, session: Session = Depends(get_session)):
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    return photo


@app.get("/photos/{photo_id}/image")
def get_photo_image(photo_id: str, session: Session = Depends(get_session)):
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    return FileResponse(photo_file_path(photo.filename), media_type=photo.content_type)


@app.get("/photos/{photo_id}/comparisons", response_model=list[Comparison])
def get_photo_comparisons(photo_id: str, session: Session = Depends(get_session)):
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")

    statement = select(Comparison).where(
        (Comparison.winner_id == photo_id) | (Comparison.loser_id == photo_id)
    ).order_by(col(Comparison.created_at))
    return session.exec(statement).all()


class ComparisonPair(SQLModel):
    photo_a: Photo
    photo_b: Photo


@app.get("/comparisons/next", response_model=ComparisonPair)
def get_next_comparison(session: Session = Depends(get_session)):
    pair = pick_uncompared_pair(session)
    if pair is None:
        photos = session.exec(select(Photo)).all()
        if len(photos) < 2:
            raise HTTPException(
                status_code=404, detail="Need at least 2 photos to compare"
            )
        raise HTTPException(
            status_code=404, detail="All possible photo pairs have already been compared"
        )
    photo_a, photo_b = pair
    return ComparisonPair(photo_a=photo_a, photo_b=photo_b)


class ComparisonCreate(SQLModel):
    winner_id: str
    loser_id: str


@app.post("/comparisons", response_model=Comparison)
def create_comparison(comparison_in: ComparisonCreate, session: Session = Depends(get_session)):
    if comparison_in.winner_id == comparison_in.loser_id:
        raise HTTPException(status_code=400, detail="winner_id and loser_id must differ")

    winner = session.get(Photo, comparison_in.winner_id)
    loser = session.get(Photo, comparison_in.loser_id)
    if winner is None or loser is None:
        raise HTTPException(status_code=404, detail="Photo not found")

    new_winner_elo, new_winner_rd, new_loser_elo, new_loser_rd = update_ratings(
        winner.elo, winner.rating_deviation, loser.elo, loser.rating_deviation
    )

    comparison = Comparison(
        winner_id=winner.id,
        loser_id=loser.id,
        winner_elo_before=winner.elo,
        loser_elo_before=loser.elo,
        winner_elo_after=new_winner_elo,
        loser_elo_after=new_loser_elo,
        winner_rd_before=winner.rating_deviation,
        loser_rd_before=loser.rating_deviation,
        winner_rd_after=new_winner_rd,
        loser_rd_after=new_loser_rd,
    )

    winner.elo = new_winner_elo
    winner.rating_deviation = new_winner_rd
    winner.games_played += 1
    loser.elo = new_loser_elo
    loser.rating_deviation = new_loser_rd
    loser.games_played += 1

    session.add(winner)
    session.add(loser)
    session.add(comparison)
    session.commit()
    session.refresh(comparison)
    return comparison


@app.get("/comparisons", response_model=list[Comparison])
def list_comparisons(session: Session = Depends(get_session)):
    return session.exec(select(Comparison).order_by(col(Comparison.created_at))).all()
