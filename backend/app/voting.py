"""Checking a vote and counting it: shared by votes cast live
(app.routers.comparisons) and held votes applied later
(app.guest_votes.apply_held_votes), so the two can't drift apart."""
from datetime import datetime

from fastapi import HTTPException
from sqlmodel import Session

from app.allocation import settle_vote
from app.elo import VoterAwareSide, update_ratings_voter_aware
from app.models import SUBMITTED, Comparison, Profile, User, VoterProfileInformation


class VoteRejected(HTTPException):
    """A vote that can't be counted, with the status and message the API
    answers with. Applying held votes catches it and drops the vote."""


def check_vote(
    session: Session,
    winner_id: str,
    loser_id: str,
    *,
    subject_id: str | None,
    shown_first_id: str | None,
    voter_user_id: str | None,
) -> tuple[Profile, Profile]:
    """The two profiles, if this is a vote anyone may cast: two different
    submitted profiles, neither the voter's own, with subject and shown-first
    (if given) among them. Raises VoteRejected otherwise."""
    if winner_id == loser_id:
        raise VoteRejected(status_code=400, detail="winner_id and loser_id must differ")
    winner = session.get(Profile, winner_id)
    loser = session.get(Profile, loser_id)
    if winner is None or loser is None:
        raise VoteRejected(status_code=404, detail="Profile not found")
    if voter_user_id is not None and voter_user_id in (winner.owner_id, loser.owner_id):
        raise VoteRejected(status_code=403, detail="You can't vote on your own profile")
    if winner.status != SUBMITTED or loser.status != SUBMITTED:
        raise VoteRejected(status_code=409, detail="Only submitted profiles can be voted on")
    compared_ids = (winner.id, loser.id)
    if subject_id is not None and subject_id not in compared_ids:
        raise VoteRejected(status_code=400, detail="subject_id must be one of the two profiles")
    if shown_first_id is not None and shown_first_id not in compared_ids:
        raise VoteRejected(status_code=400, detail="shown_first_id must be one of the two profiles")
    return winner, loser


def _voter_information(session: Session, profile_id: str, voter_id: str) -> VoterProfileInformation:
    row = session.get(VoterProfileInformation, (profile_id, voter_id))
    if row is None:
        row = VoterProfileInformation(profile_id=profile_id, voter_id=voter_id)
    return row


def record_vote(
    session: Session,
    voter: User,
    winner: Profile,
    loser: Profile,
    *,
    draw: bool = False,
    subject_id: str | None = None,
    shown_first_id: str | None = None,
    response_ms: int | None = None,
    charge: bool = True,
    created_at: datetime | None = None,
    cast_at: datetime | None = None,
) -> Comparison:
    """Count a checked vote, without committing. The caller has called
    app.db.begin_write, and checked the voter hasn't compared this pair
    before. Updates both ratings and the voter's information about each
    profile, gives the voter their karma, charges the subject's allocation if
    charge (and the vote is worth paying for), and writes the Comparison. A held vote is applied with
    charge=False, created_at the moment it's applied (replays go in that
    order) and cast_at the moment it was cast."""
    winner_information = _voter_information(session, winner.id, voter.id)
    loser_information = _voter_information(session, loser.id, voter.id)
    new_winner, new_loser = update_ratings_voter_aware(
        VoterAwareSide(winner.elo, winner.rating_deviation, winner_information.information),
        VoterAwareSide(loser.elo, loser.rating_deviation, loser_information.information),
        score_a=0.5 if draw else 1.0,
    )

    comparison = Comparison(
        voter_id=voter.id,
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
        draw=draw,
        subject_id=subject_id,
        response_ms=response_ms,
        shown_first_id=shown_first_id,
        cast_at=cast_at,
    )
    if created_at is not None:
        comparison.created_at = created_at
    sides = {
        winner.id: (winner, loser, winner_information.information),
        loser.id: (loser, winner, loser_information.information),
    }
    subject, opponent, subject_information = sides.get(subject_id, (None, None, 0.0))
    if not charge:
        # Only earns the voter their karma.
        subject = opponent = None
    comparison.karma_charged, comparison.credits_charged = settle_vote(
        session, voter, subject, opponent, subject_information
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
    return comparison
