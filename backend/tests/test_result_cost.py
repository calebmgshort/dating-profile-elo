import json
from datetime import date, datetime, timedelta, timezone

from app import result_cost
from app.models import DELETED, SUBMITTED, Comparison, Profile, User

START = datetime(2026, 11, 1, tzinfo=timezone.utc)


def _profile(session, owner: User, status: str = SUBMITTED) -> Profile:
    profile = Profile(owner_id=owner.id, label="", status=status)
    session.add(profile)
    session.commit()
    return profile


def _vote(session, voter: User, winner: Profile, loser: Profile, minutes: int, winner_rd: float, loser_rd: float):
    session.add(
        Comparison(
            voter_id=voter.id, winner_id=winner.id, loser_id=loser.id,
            winner_elo_before=1500, loser_elo_before=1500, winner_elo_after=1510, loser_elo_after=1490,
            winner_rd_before=350, loser_rd_before=350, winner_rd_after=winner_rd, loser_rd_after=loser_rd,
            created_at=START + timedelta(minutes=minutes),
        )
    )
    session.commit()


def _user(session) -> User:
    user = User(gender="male", birth_date=date(1990, 1, 1))
    session.add(user)
    session.commit()
    return user


def test_counts_the_votes_each_profile_was_in_until_it_was_ready(session, monkeypatch):
    monkeypatch.setattr(result_cost, "ready_target", lambda profile, active_voters: 100.0)
    owner, voter = _user(session), _user(session)
    quick, slow, never = (_profile(session, owner) for _ in range(3))
    gone = _profile(session, owner, DELETED)
    # quick is ready on its 2nd vote (as the loser), slow on its 3rd.
    _vote(session, voter, quick, slow, 1, winner_rd=200, loser_rd=300)
    _vote(session, voter, slow, quick, 2, winner_rd=250, loser_rd=90)
    _vote(session, voter, slow, never, 3, winner_rd=80, loser_rd=300)
    # Votes after a profile is ready, and deleted profiles, don't count.
    _vote(session, voter, quick, slow, 4, winner_rd=70, loser_rd=60)
    _vote(session, voter, gone, never, 5, winner_rd=50, loser_rd=200)

    assert sorted(result_cost.votes_to_ready(session)) == [2, 3]


def test_quotes_the_simulation_until_there_are_enough_real_results(anon_client):
    estimate = json.loads(result_cost.ESTIMATE_FILE.read_text())
    assert anon_client.get("/karma/result-cost").json() == {
        "median_votes": estimate["median_votes"],
        "p80_votes": estimate["p80_votes"],
        "source": "simulation",
        "results_counted": 0,
    }


def test_quotes_real_results_once_there_are_enough(anon_client, monkeypatch):
    monkeypatch.setattr(result_cost, "votes_to_ready", lambda session: [10, 20, 30, 40, 50])
    monkeypatch.setattr(result_cost, "MIN_REAL_RESULTS", 5)
    assert anon_client.get("/karma/result-cost").json() == {
        "median_votes": 30,
        "p80_votes": 48,
        "source": "real",
        "results_counted": 5,
    }
