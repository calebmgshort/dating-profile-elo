import random

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlmodel import Session, col, select

from app.analytics import Visit, get_visit, record_event
from app.auth import get_current_user, get_current_user_optional
from app.db import begin_write, get_session
from app.guest_votes import (
    GUEST_VOTE_LIMIT,
    MAX_HELD_VOTES,
    Voter,
    get_voter,
    held_summary,
    hold_vote,
    latest_held_vote,
)
from app.models import SUBMITTED, Comparison, Profile, User
from app.pairing import compared_pairs, pick_pair, votable_profiles
from app.profile_views import to_card
from app.schemas import ComparisonCreate, ComparisonPair, HeldVoteRead
from app.voting import UNDO_WINDOW, VoteRejected, check_vote, latest_vote, record_vote, undo_vote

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
    return _pair_read(session, voter, profile_a, profile_b, subject.id, held_votes, held_for_review)


def _pair_read(
    session: Session, voter: Voter, profile_a: Profile, profile_b: Profile, subject_id: str,
    held_votes: int | None, held_for_review: bool,
) -> ComparisonPair:
    return ComparisonPair(
        profile_a=to_card(profile_a, session),
        profile_b=to_card(profile_b, session),
        subject_id=subject_id,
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


@router.post("/undo", response_model=ComparisonPair)
def undo_last_vote(
    session: Session = Depends(get_session),
    current_user: User | None = Depends(get_current_user_optional),
    x_guest_token: str | None = Header(default=None),
    visit: Visit = Depends(get_visit),
):
    """Take back the voter's most recent vote, cast in the last UNDO_WINDOW,
    and get its pair back to vote on again, in the order it was shown. 404
    if there's no such vote; 409 if it can no longer be taken back (someone
    has voted on one of the profiles since, or one is gone)."""
    begin_write(session)
    voter = get_voter(session, current_user, x_guest_token)
    nothing = HTTPException(status_code=404, detail="There's no recent vote to undo")
    if voter.held:
        vote = latest_held_vote(session, voter.guest.id, UNDO_WINDOW) if voter.guest is not None else None
        if vote is None:
            raise nothing
        winner, loser = session.get(Profile, vote.winner_id), session.get(Profile, vote.loser_id)
        if winner is None or loser is None or winner.status != SUBMITTED or loser.status != SUBMITTED:
            raise VoteRejected(status_code=409, detail="One of those profiles is gone, so that vote can't be undone")
        session.delete(vote)
        draw, subject_id, shown_first_id = vote.draw, vote.subject_id, vote.shown_first_id
    else:
        comparison = latest_vote(session, voter.user.id)
        if comparison is None:
            raise nothing
        winner, loser = undo_vote(session, voter.user, comparison)
        draw, subject_id, shown_first_id = comparison.draw, comparison.subject_id, comparison.shown_first_id
    record_event(
        session, visit, "vote_undone", voter.user.id if voter.user is not None else None,
        draw=draw, held=voter.held,
    )
    session.commit()
    held_votes, held_for_review = held_summary(session, voter) if voter.held else (None, False)
    profile_a, profile_b = (loser, winner) if shown_first_id == loser.id else (winner, loser)
    return _pair_read(session, voter, profile_a, profile_b, subject_id or winner.id, held_votes, held_for_review)


@router.get("", response_model=list[Comparison])
def list_comparisons(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return session.exec(select(Comparison).order_by(col(Comparison.created_at))).all()
