"""Allocating karma or credits from a user's wallet to one of their
profiles. Each vote the profile then receives as the subject is paid from
that allocation (settle_vote), so an owner decides exactly where their
karma and credits go, and a funded vote can never fail for lack of funds.

A profile is funded in one currency at a time. Unspent allocation can be
taken back at any time, and goes back automatically when the profile is
deleted."""
from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlmodel import Session, col, select

from app.models import (
    CREDITS,
    KARMA,
    KARMA_PER_VOTE_CAST,
    KARMA_TEST_LIMIT,
    PAID_VOTES_PER_VOTER,
    SUBMITTED,
    VOTE_COST,
    Comparison,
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
    """Allocating karma would go over KARMA_TEST_LIMIT."""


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

    if currency == KARMA and profile.funding != KARMA:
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


def paid_votes_by(session: Session, voter_id: str, profile_ids: list[str]) -> dict[str, int]:
    """How many of each profile's paid votes this voter has cast."""
    if not profile_ids:
        return {}
    return dict(
        session.exec(
            select(Comparison.subject_id, func.count())
            .where(
                Comparison.voter_id == voter_id,
                col(Comparison.subject_id).in_(profile_ids),
                or_(col(Comparison.karma_charged) > 0, col(Comparison.credits_charged) > 0),
            )
            .group_by(Comparison.subject_id)
        ).all()
    )


def pays_for_vote_by(profile: Profile, paid_by_this_voter: int) -> bool:
    """Whether the profile's allocation pays for this voter's next vote on
    it: it has enough left, and the voter hasn't used up their
    PAID_VOTES_PER_VOTER on it."""
    return can_pay_for_a_vote(profile) and paid_by_this_voter < PAID_VOTES_PER_VOTER


def settle_vote(session: Session, voter: User, subject: Profile | None) -> tuple[int, int]:
    """The voter earns karma; the subject's allocation, if it pays for this
    voter's vote, is charged. Returns (karma_charged, credits_charged)."""
    voter.karma += KARMA_PER_VOTE_CAST
    session.add(voter)
    if subject is None or not can_pay_for_a_vote(subject):
        return 0, 0
    if not pays_for_vote_by(subject, paid_votes_by(session, voter.id, [subject.id]).get(subject.id, 0)):
        return 0, 0
    currency = subject.funding
    cost = VOTE_COST[currency]
    subject.allocation_remaining -= cost
    if subject.allocation_remaining == 0:
        subject.funding = None
    session.add(subject)
    return (cost, 0) if currency == KARMA else (0, cost)
