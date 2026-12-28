"""Allocating karma or credits from a user's wallet to one of their
profiles. Each vote the profile then receives as the subject is paid from
that allocation (settle_vote), so an owner decides exactly where their
karma and credits go, and a funded vote can never fail for lack of funds.

A profile is funded in one currency at a time. Unspent allocation can be
taken back at any time, and goes back automatically when the profile is
deleted."""
from fastapi import HTTPException
from sqlmodel import Session, select

from app.matchmaking import Candidate, pays_for

from app.models import (
    CREDITS,
    KARMA,
    KARMA_PER_VOTE_CAST,
    KARMA_TEST_LIMIT,
    SUBMITTED,
    VOTE_COST,
    Profile,
    User,
)


def _balance(user: User, currency: str) -> int:
    return user.karma if currency == KARMA else user.credits


def _add(user: User, currency: str, amount: int) -> None:
    if currency == KARMA:
        user.karma += amount
    else:
        user.credits += amount


def take_back(session: Session, user: User, profile: Profile) -> None:
    """Return the profile's unspent allocation to its owner's wallet."""
    if profile.funding is not None and profile.allocation_remaining:
        _add(user, profile.funding, profile.allocation_remaining)
        session.add(user)
    profile.funding = None
    profile.allocation_remaining = 0
    session.add(profile)


class KarmaTestLimitHit(HTTPException):
    """Allocating karma would go over KARMA_TEST_LIMIT (when there is one)."""


def karma_tests(session: Session, user: User) -> list[Profile]:
    return list(
        session.exec(
            select(Profile).where(
                Profile.owner_id == user.id, Profile.status == SUBMITTED, Profile.funding == KARMA
            )
        ).all()
    )


def allocate(session: Session, user: User, profile: Profile, currency: str, votes: int) -> None:
    """Move `votes` votes' worth of `currency` from the wallet to the
    profile, adding to what's left of the same currency. Switching currency
    returns the other one's unspent allocation first. Raises 4xx without
    changing anything if the allocation isn't allowed."""
    if profile.status != SUBMITTED:
        raise HTTPException(status_code=409, detail="Only a submitted profile can get votes")
    if currency not in VOTE_COST:
        raise HTTPException(status_code=400, detail="Unknown currency")
    if votes < 1:
        raise HTTPException(status_code=400, detail="Allocate at least 1 vote")

    if KARMA_TEST_LIMIT is not None and currency == KARMA and profile.funding != KARMA:
        others = [p for p in karma_tests(session, user) if p.id != profile.id]
        if len(others) >= KARMA_TEST_LIMIT:
            raise KarmaTestLimitHit(
                status_code=409,
                detail=f'Karma can fund {KARMA_TEST_LIMIT} profile at a time, and "{others[0].label}" '
                "is using it. Take its karma back first, or use credits for this one.",
            )

    cost = votes * VOTE_COST[currency]
    available = _balance(user, currency)
    if cost > available:
        if currency == CREDITS and available == 0:
            detail = "You have no credits"
        else:
            detail = f"That needs {cost} {currency}, and you have {available}"
        raise HTTPException(status_code=409, detail=detail)

    if profile.funding not in (None, currency):
        take_back(session, user, profile)
    _add(user, currency, -cost)
    profile.funding = currency
    profile.allocation_remaining += cost
    session.add(user)
    session.add(profile)


def can_pay_for_a_vote(profile: Profile) -> bool:
    return profile.funding is not None and profile.allocation_remaining >= VOTE_COST[profile.funding]


def settle_vote(
    session: Session, voter: User, subject: Profile | None, opponent: Profile | None = None,
    subject_voter_information: float = 0.0,
) -> tuple[int, int]:
    """The voter earns karma; the subject's allocation is charged if it has
    enough left and the vote is worth paying for (app.matchmaking.pays_for:
    owners only pay for votes that count). Call it with the ratings from
    before the vote; subject_voter_information is how much this voter had
    already told us about the subject. Returns (karma_charged, credits_charged)."""
    voter.karma += KARMA_PER_VOTE_CAST
    session.add(voter)
    if subject is None or opponent is None or not can_pay_for_a_vote(subject):
        return 0, 0
    as_candidate = Candidate(
        subject.id, subject.elo, subject.rating_deviation, subject_voter_information, funding=subject.funding
    )
    if not pays_for(as_candidate, Candidate(opponent.id, opponent.elo, opponent.rating_deviation)):
        return 0, 0
    currency = subject.funding
    cost = VOTE_COST[currency]
    subject.allocation_remaining -= cost
    if subject.allocation_remaining == 0:
        subject.funding = None
    session.add(subject)
    return (cost, 0) if currency == KARMA else (0, cost)


def refund_vote(session: Session, subject: Profile, karma_charged: int, credits_charged: int) -> None:
    """Give back what settle_vote charged the subject for a vote that was
    taken back (app.voting.undo_vote): to its allocation, as if the vote had
    never happened, or to its owner's wallet if the allocation has since
    switched currency or karma can't fund it again (KARMA_TEST_LIMIT)."""
    if karma_charged:
        currency, cost = KARMA, karma_charged
    elif credits_charged:
        currency, cost = CREDITS, credits_charged
    else:
        return
    owner = session.get(User, subject.owner_id)
    back_to_allocation = subject.status == SUBMITTED and subject.funding in (None, currency)
    if back_to_allocation and subject.funding is None and currency == KARMA and KARMA_TEST_LIMIT is not None:
        others = [p for p in karma_tests(session, owner) if p.id != subject.id]
        back_to_allocation = len(others) < KARMA_TEST_LIMIT
    if back_to_allocation:
        subject.funding = currency
        subject.allocation_remaining += cost
        session.add(subject)
    else:
        _add(owner, currency, cost)
        session.add(owner)
