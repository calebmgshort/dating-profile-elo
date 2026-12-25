"""Requests that arrive at the same moment mustn't overwrite each other's
changes to ratings and balances (app.db.begin_write). These need a database
file, as on the server: the other tests' in-memory database is one shared
connection."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlmodel import SQLModel, create_engine, func, select

from app.models import KARMA_PER_VOTE_CAST, STARTING_KARMA, VOTE_COST, Comparison, Profile, User
from tests.helpers import auth, create_profile, fresh_token


@pytest.fixture(name="engine")
def engine_fixture(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


def _at_once(calls):
    with ThreadPoolExecutor(8) as pool:
        return [future.result().status_code for future in [pool.submit(call) for call in calls]]


def test_simultaneous_votes_all_count(anon_client, session):
    first, second = create_profile(anon_client), create_profile(anon_client)
    voters = [fresh_token(anon_client) for _ in range(16)]
    vote = {"winner_id": first["id"], "loser_id": second["id"]}

    statuses = _at_once(
        [lambda token=token: anon_client.post("/comparisons", json=vote, headers=auth(token)) for token in voters]
    )

    assert statuses == [200] * 16
    winner = session.get(Profile, first["id"])
    assert winner.games_played == 16
    # Each vote started from the rating the one before it left.
    votes = session.exec(select(Comparison).order_by(Comparison.winner_elo_after)).all()
    assert [v.winner_elo_before for v in votes[1:]] == [v.winner_elo_after for v in votes[:-1]]
    assert winner.elo == votes[-1].winner_elo_after


def test_the_same_vote_sent_many_times_at_once_counts_once(anon_client, session):
    first, second = create_profile(anon_client), create_profile(anon_client)
    token = fresh_token(anon_client)
    vote = {"winner_id": first["id"], "loser_id": second["id"]}

    statuses = _at_once([lambda: anon_client.post("/comparisons", json=vote, headers=auth(token))] * 8)

    assert sorted(statuses) == [200] + [409] * 7
    assert session.exec(select(func.count()).select_from(Comparison)).one() == 1
    assert anon_client.get("/auth/me", headers=auth(token)).json()["karma"] == STARTING_KARMA + KARMA_PER_VOTE_CAST


def test_simultaneous_allocations_cannot_overspend_the_wallet(anon_client, session):
    token = fresh_token(anon_client)
    profile = create_profile(anon_client, token=token)
    allocate = {"currency": "karma", "votes": 1}

    statuses = _at_once(
        [lambda: anon_client.post(f"/profiles/{profile['id']}/allocation", json=allocate, headers=auth(token))] * 8
    )

    affordable = STARTING_KARMA // VOTE_COST["karma"]
    assert statuses.count(200) == affordable
    assert session.get(Profile, profile["id"]).allocation_remaining == affordable * VOTE_COST["karma"]
    owner = session.exec(select(User).join(Profile).where(Profile.id == profile["id"])).one()
    assert owner.karma == STARTING_KARMA - affordable * VOTE_COST["karma"]
