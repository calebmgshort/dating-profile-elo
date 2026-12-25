import random

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlmodel import Session, col, select

from app.analytics import Visit, get_visit, record_event
from app.auth import get_current_user, get_current_user_optional
from app.db import begin_write, get_session
from app.guest_votes import GUEST_VOTE_LIMIT, MAX_HELD_VOTES, Voter, get_voter, held_summary, hold_vote
from app.models import Comparison, User
from app.pairing import compared_pairs, pick_pair, votable_profiles
from app.profile_views import to_card
from app.schemas import ComparisonCreate, ComparisonPair, HeldVoteRead
from app.voting import check_vote, record_vote

router = APIRouter(prefix="/comparisons", tags=["comparisons"])


@router.get("/next", response_model=ComparisonPair)
def get_next_comparison(
    session: Session = Depends(get_session),
    voter: Voter = Depends(get_voter),
):
    user_id = voter.user.id if voter.user is not None else None
    guest_id = voter.guest.id if voter.guest is not None else None
    held_votes, held_for_review = held_summary(session, voter) if voter.held else (None, False)
    if voter.held and held_votes >= MAX_HELD_VOTES:
        raise HTTPException(status_code=403, detail=GUEST_VOTE_LIMIT)
    pair = pick_pair(session, voter_id=user_id, guest_id=guest_id, held=voter.held)
    if pair is None:
        if len(votable_profiles(session, user_id)) < 2:
            raise HTTPException(
                status_code=404,
                detail="Need at least 2 submitted profiles from other people to compare",
            )
        raise HTTPException(
            status_code=404, detail="You've already compared every available profile pair"
        )
    session.commit()  # get_voter may have linked the guest to the account
    subject, opponent = pair
    profile_a, profile_b = (subject, opponent) if random.random() < 0.5 else (opponent, subject)
    return ComparisonPair(
        profile_a=to_card(profile_a, session),
        profile_b=to_card(profile_b, session),
        subject_id=subject.id,
        voter_karma=voter.user.karma if voter.user is not None else 0,
        held_votes=held_votes,
        max_held_votes=MAX_HELD_VOTES if voter.held else None,
        held_for_review=held_for_review,
    )


@router.post("", response_model=Comparison | HeldVoteRead)
def create_comparison(
    comparison_in: ComparisonCreate,
    request: Request,
    session: Session = Depends(get_session),
    current_user: User | None = Depends(get_current_user_optional),
    x_guest_token: str | None = Header(default=None),
    visit: Visit = Depends(get_visit),
):
    """Count the vote, or hold it if the voter's votes can't count yet
    (app.guest_votes). Either way, a voter gets one vote on each pair."""
    # Before reading the ratings and balances this vote changes, the pairs
    # they've already compared and the guest it may be held under. (That's why
    # get_voter is called here rather than being a dependency.)
    begin_write(session)
    voter = get_voter(session, current_user, x_guest_token)
    details = dict(
        draw=comparison_in.draw,
        subject_id=comparison_in.subject_id,
        shown_first_id=comparison_in.shown_first_id,
        response_ms=comparison_in.response_ms,
    )
    if voter.held:
        _, held_votes = hold_vote(
            session, request, voter,
            winner_id=comparison_in.winner_id, loser_id=comparison_in.loser_id, **details,
        )
        record_event(
            session, visit, "vote", voter.user.id if voter.user is not None else None,
            draw=comparison_in.draw, held=True,
        )
        session.commit()
        return HeldVoteRead(held_votes=held_votes)

    user = voter.user
    winner, loser = check_vote(
        session, comparison_in.winner_id, comparison_in.loser_id,
        subject_id=comparison_in.subject_id, shown_first_id=comparison_in.shown_first_id, voter_user_id=user.id,
    )
    if frozenset((winner.id, loser.id)) in compared_pairs(session, user.id):
        raise HTTPException(status_code=409, detail="You've already compared these two")
    comparison = record_vote(session, user, winner, loser, **details)
    record_event(session, visit, "vote", user.id, draw=comparison_in.draw)
    session.commit()
    session.refresh(comparison)
    return comparison


@router.get("", response_model=list[Comparison])
def list_comparisons(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return session.exec(select(Comparison).order_by(col(Comparison.created_at))).all()
