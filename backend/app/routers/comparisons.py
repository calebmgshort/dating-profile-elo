import random

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, col, select

from app.analytics import Visit, get_visit, record_event
from app.auth import get_current_user
from app.db import get_session
from app.elo import VoterAwareSide, update_ratings_voter_aware
from app.models import SUBMITTED, Comparison, Profile, User, VoterProfileInformation
from app.pairing import pick_pair, votable_profiles
from app.profile_views import to_card
from app.schemas import ComparisonCreate, ComparisonPair

router = APIRouter(prefix="/comparisons", tags=["comparisons"])


@router.get("/next", response_model=ComparisonPair)
def get_next_comparison(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    pair = pick_pair(session, voter_id=current_user.id)
    if pair is None:
        if len(votable_profiles(session, current_user.id)) < 2:
            raise HTTPException(
                status_code=404,
                detail="Need at least 2 submitted profiles from other people to compare",
            )
        raise HTTPException(
            status_code=404, detail="You've already compared every available profile pair"
        )
    subject, opponent = pair
    profile_a, profile_b = (subject, opponent) if random.random() < 0.5 else (opponent, subject)
    return ComparisonPair(
        profile_a=to_card(profile_a, session),
        profile_b=to_card(profile_b, session),
        subject_id=subject.id,
        voter_karma=current_user.karma,
    )


def _voter_information(session: Session, profile_id: str, voter_id: str) -> VoterProfileInformation:
    row = session.get(VoterProfileInformation, (profile_id, voter_id))
    if row is None:
        row = VoterProfileInformation(profile_id=profile_id, voter_id=voter_id)
    return row


def _settle_karma(session: Session, voter: User, subject_id: str | None) -> bool:
    """The voter earns 1 karma. The subject's owner pays 1, but only if they
    have it and the profile is active - an inactive profile, or one whose
    owner is out of karma, got this vote for free. Returns whether they paid."""
    voter.karma += 1
    session.add(voter)
    subject = session.get(Profile, subject_id) if subject_id is not None else None
    if subject is None or not subject.is_active:
        return False
    owner = session.get(User, subject.owner_id)
    if owner is None or owner.karma < 1:
        return False
    owner.karma -= 1
    session.add(owner)
    return True


@router.post("", response_model=Comparison)
def create_comparison(
    comparison_in: ComparisonCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    if comparison_in.winner_id == comparison_in.loser_id:
        raise HTTPException(status_code=400, detail="winner_id and loser_id must differ")

    winner = session.get(Profile, comparison_in.winner_id)
    loser = session.get(Profile, comparison_in.loser_id)
    if winner is None or loser is None:
        raise HTTPException(status_code=404, detail="Profile not found")

    if current_user.id in (winner.owner_id, loser.owner_id):
        raise HTTPException(status_code=403, detail="You can't vote on your own profile")
    if winner.status != SUBMITTED or loser.status != SUBMITTED:
        raise HTTPException(status_code=409, detail="Only submitted profiles can be voted on")
    compared_ids = (winner.id, loser.id)
    if comparison_in.subject_id is not None and comparison_in.subject_id not in compared_ids:
        raise HTTPException(status_code=400, detail="subject_id must be one of the two profiles")
    if comparison_in.shown_first_id is not None and comparison_in.shown_first_id not in compared_ids:
        raise HTTPException(status_code=400, detail="shown_first_id must be one of the two profiles")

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
        subject_id=comparison_in.subject_id,
        response_ms=comparison_in.response_ms,
        shown_first_id=comparison_in.shown_first_id,
    )
    comparison.karma_charged = _settle_karma(session, current_user, comparison_in.subject_id)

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
    record_event(session, visit, "vote", current_user.id, draw=comparison_in.draw)
    session.commit()
    session.refresh(comparison)
    return comparison


@router.get("", response_model=list[Comparison])
def list_comparisons(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return session.exec(select(Comparison).order_by(col(Comparison.created_at))).all()
