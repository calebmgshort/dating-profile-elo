import uuid
from datetime import datetime, timezone

from sqlmodel import Field, SQLModel

from app.elo import INITIAL_RATING_DEVIATION, STARTING_ELO


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(SQLModel, table=True):
    id: str = Field(default_factory=_new_id, primary_key=True)
    email: str = Field(unique=True, index=True)
    password_hash: str
    created_at: datetime = Field(default_factory=_utcnow)


class Photo(SQLModel, table=True):
    id: str = Field(default_factory=_new_id, primary_key=True)
    filename: str
    content_type: str
    owner_id: str | None = Field(default=None, foreign_key="user.id", index=True)
    is_public: bool = Field(default=True)
    elo: float = STARTING_ELO
    rating_deviation: float = INITIAL_RATING_DEVIATION
    games_played: int = 0
    created_at: datetime = Field(default_factory=_utcnow)


class Comparison(SQLModel, table=True):
    id: str = Field(default_factory=_new_id, primary_key=True)
    # Who cast this vote. Every vote is tied to a logged-in user; anonymous
    # users can't vote.
    voter_id: str = Field(foreign_key="user.id", index=True)
    winner_id: str = Field(foreign_key="photo.id")
    loser_id: str = Field(foreign_key="photo.id")
    winner_elo_before: float
    loser_elo_before: float
    winner_elo_after: float
    loser_elo_after: float
    winner_rd_before: float
    loser_rd_before: float
    winner_rd_after: float
    loser_rd_after: float
    draw: bool = Field(default=False)
    created_at: datetime = Field(default_factory=_utcnow)
