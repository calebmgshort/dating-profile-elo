from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlmodel import Session, SQLModel, col, or_, select

from app.auth import (
    create_access_token,
    get_current_user,
    get_current_user_optional,
    hash_password,
    verify_password,
)
from app.db import get_session, init_db
from app.elo import STARTING_ELO, VoterAwareSide, confidence_margin, update_ratings_voter_aware
from app.models import Comparison, Photo, User, VoterPhotoInformation
from app.pairing import pick_uncompared_pair
from app.storage import (
    ALLOWED_CONTENT_TYPES,
    delete_photo_file,
    init_storage,
    photo_file_path,
    save_photo_file,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    init_storage()
    yield


app = FastAPI(title="Photo Elo Service", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://localhost:\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)


class UserCreate(SQLModel):
    email: str
    password: str


class UserRead(SQLModel):
    id: str
    email: str


class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead


def _normalize_email(email: str) -> str:
    email = email.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(status_code=400, detail="Invalid email address")
    return email


@app.post("/auth/signup", response_model=Token)
def signup(user_in: UserCreate, session: Session = Depends(get_session)):
    email = _normalize_email(user_in.email)
    if len(user_in.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if len(user_in.password.encode("utf-8")) > 72:
        raise HTTPException(status_code=400, detail="Password must be at most 72 characters")

    existing = session.exec(select(User).where(User.email == email)).first()
    if existing is not None:
        raise HTTPException(status_code=400, detail="An account with that email already exists")

    user = User(email=email, password_hash=hash_password(user_in.password))
    session.add(user)
    session.commit()
    session.refresh(user)

    token = create_access_token(user.id)
    return Token(access_token=token, user=UserRead(id=user.id, email=user.email))


@app.post("/auth/login", response_model=Token)
def login(user_in: UserCreate, session: Session = Depends(get_session)):
    email = _normalize_email(user_in.email)
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None or not verify_password(user_in.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(user.id)
    return Token(access_token=token, user=UserRead(id=user.id, email=user.email))


@app.get("/auth/me", response_model=UserRead)
def read_current_user(current_user: User = Depends(get_current_user)):
    return UserRead(id=current_user.id, email=current_user.email)


@app.post("/photos", response_model=Photo)
async def upload_photo(
    file: UploadFile = File(...),
    is_public: bool = Form(True),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported image type")

    photo = Photo(
        filename="", content_type=file.content_type, owner_id=current_user.id, is_public=is_public
    )
    data = await file.read()
    photo.filename = save_photo_file(photo.id, file.content_type, data)

    session.add(photo)
    session.commit()
    session.refresh(photo)
    return photo


class PhotoWithRank(SQLModel):
    id: str
    filename: str
    content_type: str
    owner_id: str | None
    is_public: bool
    elo: float
    rating_deviation: float
    games_played: int
    created_at: datetime
    rank: int
    total_photos: int
    rank_best: int
    rank_worst: int
    # The system-wide min/max elo, over every photo (public or private, any
    # owner) - not just the ones returned in this response. Lets clients
    # calibrate a rating scale correctly even when the top- or bottom-rated
    # photo isn't one they're allowed to see.
    global_min_elo: float
    global_max_elo: float


def _rank_by_elo(photos: list[Photo]) -> dict[str, int]:
    """Rank photos by elo descending; tied elo values share the same rank."""
    ordered = sorted(photos, key=lambda p: p.elo, reverse=True)
    ranks: dict[str, int] = {}
    for index, photo in enumerate(ordered):
        if index > 0 and photo.elo == ordered[index - 1].elo:
            ranks[photo.id] = ranks[ordered[index - 1].id]
        else:
            ranks[photo.id] = index + 1
    return ranks


def _rank_for_elo_value(all_elos: list[float], value: float) -> int:
    """The rank a photo would have if its elo were exactly `value`: 1 plus
    the count of other photos strictly above it. Used to translate the
    Glicko confidence interval's endpoints into a best-/worst-case rank.
    Capped at the population size, since `all_elos` includes the photo's own
    (non-hypothetical) elo, which can itself count as "above" a hypothetical
    value below its own rating."""
    rank = sum(1 for elo in all_elos if elo > value) + 1
    return min(rank, len(all_elos))


@app.get("/photos", response_model=list[PhotoWithRank])
def list_photos(
    session: Session = Depends(get_session),
    current_user: User | None = Depends(get_current_user_optional),
):
    all_photos = session.exec(select(Photo)).all()
    ranks = _rank_by_elo(all_photos)
    all_elos = [photo.elo for photo in all_photos]
    total_photos = len(all_photos)
    global_min_elo = min(all_elos) if all_elos else STARTING_ELO
    global_max_elo = max(all_elos) if all_elos else STARTING_ELO

    statement = select(Photo)
    if current_user is None:
        statement = statement.where(col(Photo.is_public))
    else:
        statement = statement.where(
            or_(col(Photo.is_public), col(Photo.owner_id) == current_user.id)
        )
    visible_photos = session.exec(statement.order_by(col(Photo.created_at))).all()

    result = []
    for photo in visible_photos:
        margin = confidence_margin(photo.rating_deviation)
        result.append(
            PhotoWithRank(
                **photo.model_dump(),
                rank=ranks[photo.id],
                total_photos=total_photos,
                rank_best=_rank_for_elo_value(all_elos, photo.elo + margin),
                rank_worst=_rank_for_elo_value(all_elos, photo.elo - margin),
                global_min_elo=global_min_elo,
                global_max_elo=global_max_elo,
            )
        )
    return result


@app.get("/photos/{photo_id}", response_model=Photo)
def get_photo(
    photo_id: str,
    session: Session = Depends(get_session),
    current_user: User | None = Depends(get_current_user_optional),
):
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    if not photo.is_public and (current_user is None or current_user.id != photo.owner_id):
        raise HTTPException(status_code=404, detail="Photo not found")
    return photo


class PhotoVisibilityUpdate(SQLModel):
    is_public: bool


@app.patch("/photos/{photo_id}", response_model=Photo)
def update_photo_visibility(
    photo_id: str,
    update: PhotoVisibilityUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    if photo.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="You do not own this photo")

    photo.is_public = update.is_public
    session.add(photo)
    session.commit()
    session.refresh(photo)
    return photo


@app.delete("/photos/{photo_id}", status_code=204)
def delete_photo(
    photo_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    if photo.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="You do not own this photo")

    comparisons = session.exec(
        select(Comparison).where(
            or_(Comparison.winner_id == photo_id, Comparison.loser_id == photo_id)
        )
    ).all()
    for comparison in comparisons:
        other_id = comparison.loser_id if comparison.winner_id == photo_id else comparison.winner_id
        # Keep the comparison around as history for the other photo unless
        # it too has already been deleted, since it has nothing left to
        # reference otherwise.
        if session.get(Photo, other_id) is None:
            session.delete(comparison)

    for row in session.exec(
        select(VoterPhotoInformation).where(VoterPhotoInformation.photo_id == photo_id)
    ).all():
        session.delete(row)

    delete_photo_file(photo.filename)
    session.delete(photo)
    session.commit()
    return Response(status_code=204)


@app.get("/photos/{photo_id}/image")
def get_photo_image(photo_id: str, session: Session = Depends(get_session)):
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    return FileResponse(photo_file_path(photo.filename), media_type=photo.content_type)


@app.get("/photos/{photo_id}/comparisons", response_model=list[Comparison])
def get_photo_comparisons(
    photo_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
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
def get_next_comparison(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    pair = pick_uncompared_pair(session, voter_id=current_user.id)
    if pair is None:
        votable = [
            photo
            for photo in session.exec(select(Photo)).all()
            if photo.owner_id != current_user.id
        ]
        if len(votable) < 2:
            raise HTTPException(
                status_code=404, detail="Need at least 2 photos from other people to compare"
            )
        raise HTTPException(
            status_code=404, detail="You've already compared every available photo pair"
        )
    photo_a, photo_b = pair
    return ComparisonPair(photo_a=photo_a, photo_b=photo_b)


class ComparisonCreate(SQLModel):
    winner_id: str
    loser_id: str
    # When True, winner_id/loser_id are just the two photos compared (order
    # doesn't matter) and both are scored as a tie rather than a win/loss.
    draw: bool = False


def _voter_information(session: Session, photo_id: str, voter_id: str) -> VoterPhotoInformation:
    row = session.get(VoterPhotoInformation, (photo_id, voter_id))
    return row if row is not None else VoterPhotoInformation(photo_id=photo_id, voter_id=voter_id)


@app.post("/comparisons", response_model=Comparison)
def create_comparison(
    comparison_in: ComparisonCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    if comparison_in.winner_id == comparison_in.loser_id:
        raise HTTPException(status_code=400, detail="winner_id and loser_id must differ")

    winner = session.get(Photo, comparison_in.winner_id)
    loser = session.get(Photo, comparison_in.loser_id)
    if winner is None or loser is None:
        raise HTTPException(status_code=404, detail="Photo not found")

    if current_user.id in (winner.owner_id, loser.owner_id):
        raise HTTPException(status_code=403, detail="You can't vote on your own photo")

    winner_information = _voter_information(session, winner.id, current_user.id)
    loser_information = _voter_information(session, loser.id, current_user.id)
    new_winner, new_loser = update_ratings_voter_aware(
        VoterAwareSide(winner.elo, winner.rating_deviation, winner_information.information),
        VoterAwareSide(loser.elo, loser.rating_deviation, loser_information.information),
        score_a=0.5 if comparison_in.draw else 1.0,
    )

    comparison = Comparison(
        voter_id=current_user.id,
        winner_id=winner.id,
        loser_id=loser.id,
        winner_elo_before=winner.elo,
        loser_elo_before=loser.elo,
        winner_elo_after=new_winner.rating,
        loser_elo_after=new_loser.rating,
        winner_rd_before=winner.rating_deviation,
        loser_rd_before=loser.rating_deviation,
        winner_rd_after=new_winner.rating_deviation,
        loser_rd_after=new_loser.rating_deviation,
        draw=comparison_in.draw,
    )

    winner.elo = new_winner.rating
    winner.rating_deviation = new_winner.rating_deviation
    winner.games_played += 1
    winner_information.information = new_winner.voter_information
    loser.elo = new_loser.rating
    loser.rating_deviation = new_loser.rating_deviation
    loser.games_played += 1
    loser_information.information = new_loser.voter_information

    session.add(winner_information)
    session.add(loser_information)
    session.add(winner)
    session.add(loser)
    session.add(comparison)
    session.commit()
    session.refresh(comparison)
    return comparison


@app.get("/comparisons", response_model=list[Comparison])
def list_comparisons(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return session.exec(select(Comparison).order_by(col(Comparison.created_at))).all()
