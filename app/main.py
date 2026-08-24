from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlmodel import Session, SQLModel, col, select

from app.db import get_session, init_db
from app.elo import k_factor_for, update_ratings
from app.models import Match, Player


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Elo Service", lifespan=lifespan)


@app.post("/players", response_model=Player)
def create_player(session: Session = Depends(get_session)):
    player = Player()
    session.add(player)
    session.commit()
    session.refresh(player)
    return player


@app.get("/players", response_model=list[Player])
def list_players(session: Session = Depends(get_session)):
    return session.exec(select(Player).order_by(col(Player.created_at))).all()


@app.get("/players/{player_id}", response_model=Player)
def get_player(player_id: str, session: Session = Depends(get_session)):
    player = session.get(Player, player_id)
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found")
    return player


@app.get("/players/{player_id}/matches", response_model=list[Match])
def get_player_matches(player_id: str, session: Session = Depends(get_session)):
    player = session.get(Player, player_id)
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found")

    statement = select(Match).where(
        (Match.winner_id == player_id) | (Match.loser_id == player_id)
    ).order_by(col(Match.created_at))
    return session.exec(statement).all()


class MatchCreate(SQLModel):
    winner_id: str
    loser_id: str


@app.post("/matches", response_model=Match)
def create_match(match_in: MatchCreate, session: Session = Depends(get_session)):
    if match_in.winner_id == match_in.loser_id:
        raise HTTPException(status_code=400, detail="winner_id and loser_id must differ")

    winner = session.get(Player, match_in.winner_id)
    loser = session.get(Player, match_in.loser_id)
    if winner is None or loser is None:
        raise HTTPException(status_code=404, detail="Player not found")

    winner_k = k_factor_for(winner.games_played)
    loser_k = k_factor_for(loser.games_played)
    new_winner_elo, new_loser_elo = update_ratings(
        winner.elo, loser.elo, winner_k, loser_k
    )

    match = Match(
        winner_id=winner.id,
        loser_id=loser.id,
        winner_elo_before=winner.elo,
        loser_elo_before=loser.elo,
        winner_elo_after=new_winner_elo,
        loser_elo_after=new_loser_elo,
        winner_k_factor=winner_k,
        loser_k_factor=loser_k,
    )

    winner.elo = new_winner_elo
    winner.games_played += 1
    loser.elo = new_loser_elo
    loser.games_played += 1

    session.add(winner)
    session.add(loser)
    session.add(match)
    session.commit()
    session.refresh(match)
    return match


@app.get("/matches", response_model=list[Match])
def list_matches(session: Session = Depends(get_session)):
    return session.exec(select(Match).order_by(col(Match.created_at))).all()
