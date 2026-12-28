"""Checking a vote and counting it: shared by votes cast live
(app.routers.comparisons) and held votes applied later
(app.guest_votes.apply_held_votes), so the two can't drift apart."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlmodel import Session, col, or_, select

from app.allocation import refund_vote, settle_vote
from app.elo import VoterAwareSide, expected_score, game_information, update_ratings_voter_aware
from app.models import KARMA_PER_VOTE_CAST, SUBMITTED, Comparison, Profile, User, VoterProfileInformation

# How long after voting a voter can take the vote back (undo_vote).
UNDO_WINDOW = timedelta(minutes=2)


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


# ---- taking a vote back ----


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def latest_vote(session: Session, voter_id: str) -> Comparison | None:
    """The voter's most recent vote, if they can still take it back: cast
    within UNDO_WINDOW and counted as it was cast (an applied held vote
    can't be taken back)."""
    comparison = session.exec(
        select(Comparison).where(Comparison.voter_id == voter_id).order_by(col(Comparison.created_at).desc())
    ).first()
    if comparison is None or comparison.cast_at is not None:
        return None
    if datetime.now(timezone.utc) - _utc(comparison.created_at) > UNDO_WINDOW:
        return None
    return comparison


def _information_added(rating: float, opponent_rating: float, opponent_rating_deviation: float) -> float:
    """The 1/d^2 a vote added to the voter's information about a profile,
    from the ratings before it (as app.elo's _update_one_side worked it out)."""
    return game_information(opponent_rating_deviation, expected_score(rating, opponent_rating, opponent_rating_deviation))


def _take_back_information(
    session: Session, comparison: Comparison, profile_id: str, added: float
) -> None:
    row = session.get(VoterProfileInformation, (profile_id, comparison.voter_id))
    if row is None:
        return
    others = session.exec(
        select(Comparison.id).where(
            Comparison.voter_id == comparison.voter_id,
            Comparison.id != comparison.id,
            or_(Comparison.winner_id == profile_id, Comparison.loser_id == profile_id),
        )
    ).first()
    if others is None:
        # This was their only vote on it: back to knowing nothing, exactly.
        session.delete(row)
    else:
        row.information = max(0.0, row.information - added)
        session.add(row)


def undo_vote(session: Session, voter: User, comparison: Comparison) -> tuple[Profile, Profile]:
    """Take back a vote, without committing: everything record_vote did,
    undone exactly. The caller has called app.db.begin_write and got the
    vote from latest_vote. Possible only while neither profile has been
    voted on since, since every later vote's update started from this one's
    ratings; raises VoteRejected (409) otherwise, or if either profile can no
    longer be voted on. Returns (winner, loser)."""
    winner = session.get(Profile, comparison.winner_id)
    loser = session.get(Profile, comparison.loser_id)
    if winner is None or loser is None or winner.status != SUBMITTED or loser.status != SUBMITTED:
        raise VoteRejected(status_code=409, detail="One of those profiles is gone, so that vote can't be undone")
    ids = (winner.id, loser.id)
    later = session.exec(
        select(Comparison.id).where(
            Comparison.id != comparison.id,
            Comparison.created_at >= comparison.created_at,
            or_(col(Comparison.winner_id).in_(ids), col(Comparison.loser_id).in_(ids)),
        )
    ).first()
    if later is not None:
        raise VoteRejected(
            status_code=409, detail="Someone else has voted on one of those profiles since, so it's too late to undo"
        )

    _take_back_information(
        session, comparison, winner.id,
        _information_added(comparison.winner_elo_before, comparison.loser_elo_before, comparison.loser_rd_before),
    )
    _take_back_information(
        session, comparison, loser.id,
        _information_added(comparison.loser_elo_before, comparison.winner_elo_before, comparison.winner_rd_before),
    )
    winner.elo, winner.rating_deviation = comparison.winner_elo_before, comparison.winner_rd_before
    loser.elo, loser.rating_deviation = comparison.loser_elo_before, comparison.loser_rd_before
    winner.games_played -= 1
    loser.games_played -= 1
    session.add(winner)
    session.add(loser)

    # If they've spent the karma it earned, they keep what's left.
    voter.karma = max(0, voter.karma - KARMA_PER_VOTE_CAST)
    session.add(voter)
    subject = {winner.id: winner, loser.id: loser}.get(comparison.subject_id)
    if subject is not None:
        refund_vote(session, subject, comparison.karma_charged, comparison.credits_charged)
    session.delete(comparison)
    return winner, loser
