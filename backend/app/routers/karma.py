from fastapi import APIRouter

from app.models import (
    CREDITS,
    KARMA,
    KARMA_PER_VOTE_CAST,
    KARMA_TEST_LIMIT,
    PAID_VOTES_PER_VOTER,
    STARTING_KARMA,
    VOTE_COST,
)
from app.schemas import KarmaRules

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
