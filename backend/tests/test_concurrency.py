"""Requests that arrive at the same moment mustn't overwrite each other's
changes to ratings and balances (app.db.begin_write). These need a database
file, as on the server: the other tests' in-memory database is one shared
connection."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlmodel import SQLModel, create_engine, func, select

from app import guest_votes
from app.models import KARMA_PER_VOTE_CAST, STARTING_KARMA, VOTE_COST, Comparison, HeldVote, Profile, User
from tests.helpers import auth, create_profile, fresh_token, signup_body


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



# Held votes (app.guest_votes) are counted all together, once the account can
# vote, by whichever request makes that so.


@pytest.fixture(name="held")
def held_fixture(anon_client, auto_verify, verification_emails):
    """An account that isn't confirmed yet, holding votes for one profile
    against five others."""
    guest_votes.reset_limits()
    winner, *losers = [create_profile(anon_client) for _ in range(6)]
    auto_verify["on"] = False
    guest = {"X-Guest-Token": uuid4().hex}
    for loser in losers:
        vote = {"winner_id": winner["id"], "loser_id": loser["id"]}
        assert anon_client.post("/comparisons", json=vote, headers=guest).status_code == 200
    token = anon_client.post("/auth/signup", json=signup_body("late@example.com"), headers=guest).json()["access_token"]
    link = re.search(r"token=(\S+)", verification_emails[-1]["body"]).group(1)
    return {"winner": winner, "token": token, "link": link}


def _assert_counted_once(client, session, held):
    assert session.exec(select(func.count()).select_from(Comparison)).one() == 5
    assert session.exec(select(func.count()).select_from(HeldVote)).one() == 0
    assert session.get(Profile, held["winner"]["id"]).games_played == 5
    karma = client.get("/auth/me", headers=auth(held["token"])).json()["karma"]
    assert karma == STARTING_KARMA + 5 * KARMA_PER_VOTE_CAST


def test_opening_the_confirmation_link_twice_at_once_counts_held_votes_once(anon_client, session, held):
    statuses = _at_once([lambda: anon_client.post("/auth/verify-email", json={"token": held["link"]})] * 6)
    assert statuses == [200] * 6
    _assert_counted_once(anon_client, session, held)


def test_logging_in_twice_at_once_counts_held_votes_once(anon_client, session, held):
    user = session.exec(select(User).where(User.email == "late@example.com")).one()
    user.email_verified_at = datetime.now(timezone.utc)
    session.add(user)
    session.commit()
    login = {"email": "late@example.com", "password": "password123"}
    assert _at_once([lambda: anon_client.post("/auth/login", json=login)] * 6) == [200] * 6
    _assert_counted_once(anon_client, session, held)


def test_held_votes_and_live_votes_at_once_all_count(anon_client, session, held, auto_verify):
    auto_verify["on"] = True
    opponent = create_profile(anon_client)
    vote = {"winner_id": held["winner"]["id"], "loser_id": opponent["id"]}
    voters = [fresh_token(anon_client) for _ in range(8)]
    calls = [lambda token=token: anon_client.post("/comparisons", json=vote, headers=auth(token)) for token in voters]
    calls.insert(4, lambda: anon_client.post("/auth/verify-email", json={"token": held["link"]}))
    assert _at_once(calls) == [200] * 9
    assert session.get(Profile, held["winner"]["id"]).games_played == 5 + 8


def test_the_same_guest_vote_sent_many_times_at_once_is_held_once(anon_client, session):
    guest_votes.reset_limits()
    first, second = create_profile(anon_client), create_profile(anon_client)
    vote = {"winner_id": first["id"], "loser_id": second["id"]}
    guest = {"X-Guest-Token": uuid4().hex}
    statuses = _at_once([lambda: anon_client.post("/comparisons", json=vote, headers=guest)] * 8)
    assert sorted(statuses) == [200] + [409] * 7
    assert session.exec(select(func.count()).select_from(HeldVote)).one() == 1
