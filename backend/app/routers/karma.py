from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.db import get_session

from app.models import (
    CREDITS,
    KARMA,
    KARMA_PER_VOTE_CAST,
    KARMA_TEST_LIMIT,
    PAID_VOTES_PER_VOTER,
    STARTING_KARMA,
    VOTE_COST,
)
from app.result_cost import result_cost
from app.schemas import KarmaRules, ResultCost

router = APIRouter(prefix="/karma", tags=["karma"])


@router.get("/rules", response_model=KarmaRules)
def get_rules():
    return KarmaRules(
        karma_per_vote_cast=KARMA_PER_VOTE_CAST,
        karma_per_vote_received=VOTE_COST[KARMA],
        credits_per_vote_received=VOTE_COST[CREDITS],
        karma_test_limit=KARMA_TEST_LIMIT,
        paid_votes_per_voter=PAID_VOTES_PER_VOTER,
        starting_karma=STARTING_KARMA,
    )


@router.get("/result-cost", response_model=ResultCost)
def get_result_cost(session: Session = Depends(get_session)):
    return result_cost(session)
