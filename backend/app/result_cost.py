"""What a ready result typically costs, in votes, for the store to quote:
"Profiles have needed a median of N votes to reach a reliable rating (80%
needed at most M)." From the site's own profiles once enough of them have
got there, and until then from the simulator (sim.result_cost), saying so.

A vote here is any vote a profile was in, as the subject or the opponent,
since both move its rating. Only votes as the subject are paid for, so a
result usually costs its owner fewer votes than this."""
import json
import statistics
from pathlib import Path

from sqlmodel import Session, col, or_, select

from app.models import SUBMITTED, Comparison, Profile
from app.pairing import active_voter_ids, ready_target

# Below this many ready results, real numbers are too few to quote.
MIN_REAL_RESULTS = 20

ESTIMATE_FILE = Path(__file__).resolve().parent / "result_cost_estimate.json"


def votes_to_ready(session: Session) -> list[int]:
    """For each submitted profile whose result has been ready, how many
    votes it had been in when it first was."""
    profiles = session.exec(select(Profile).where(Profile.status == SUBMITTED)).all()
    if not profiles:
        return []
    active_voters = active_voter_ids(session)
    targets = {profile.id: ready_target(profile, active_voters) for profile in profiles}
    ids = list(targets)
    comparisons = session.exec(
        select(Comparison)
        .where(or_(col(Comparison.winner_id).in_(ids), col(Comparison.loser_id).in_(ids)))
        .order_by(Comparison.created_at, Comparison.id)
    ).all()

    seen = {profile_id: 0 for profile_id in ids}
    ready_at: dict[str, int] = {}
    for comparison in comparisons:
        for profile_id, rd_after in (
            (comparison.winner_id, comparison.winner_rd_after),
            (comparison.loser_id, comparison.loser_rd_after),
        ):
            if profile_id not in seen or profile_id in ready_at:
                continue
            seen[profile_id] += 1
            if rd_after <= targets[profile_id]:
                ready_at[profile_id] = seen[profile_id]
    return list(ready_at.values())


def result_cost(session: Session) -> dict:
    votes = votes_to_ready(session)
    if len(votes) >= MIN_REAL_RESULTS:
        return {
            "median_votes": round(statistics.median(votes)),
            "p80_votes": round(statistics.quantiles(votes, n=5)[3]),
            "source": "real",
            "results_counted": len(votes),
        }
    estimate = json.loads(ESTIMATE_FILE.read_text())
    return {
        "median_votes": estimate["median_votes"],
        "p80_votes": estimate["p80_votes"],
        "source": "simulation",
        "results_counted": 0,
    }
