"""Voting before your votes can count (app.guest_votes,
docs/design/guest-voting.md)."""
from datetime import datetime, timedelta, timezone
from itertools import combinations
from uuid import uuid4

import pytest
from sqlmodel import Session, col, select

from app import guest_votes
from app.models import STARTING_KARMA, Comparison, Event, GuestVoter, HeldVote, Profile
from app.replay import recompute_ratings
from tests.helpers import auth, create_profile, fresh_token, signup_body

ADMIN_EMAIL = "admin@example.com"


@pytest.fixture(autouse=True)
def fresh_limits():
    guest_votes.reset_limits()
    yield
    guest_votes.reset_limits()


def _token() -> str:
    return uuid4().hex


def _guest(token: str) -> dict:
    return {"X-Guest-Token": token}


def _vote(client, headers: dict, winner: dict, loser: dict, **extra):
    body = {"winner_id": winner["id"], "loser_id": loser["id"], **extra}
    return client.post("/comparisons", json=body, headers=headers)


def _profile(client, session: Session, profile: dict) -> Profile:
    session.expire_all()
    return session.get(Profile, profile["id"])


def _signup(client, email: str, token: str | None = None) -> dict:
    headers = _guest(token) if token else {}
    response = client.post("/auth/signup", json=signup_body(email), headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_guest_can_vote_and_the_vote_is_held(anon_client, session):
    a, b = create_profile(anon_client), create_profile(anon_client)
    headers = _guest(_token())

    pair = anon_client.get("/comparisons/next", headers=headers).json()
    assert pair["held_votes"] == 0
    assert pair["max_held_votes"] == guest_votes.MAX_HELD_VOTES
    assert pair["voter_karma"] == 0

    response = _vote(anon_client, headers, a, b, subject_id=a["id"], shown_first_id=b["id"], response_ms=4000)
    assert response.status_code == 200
    assert response.json() == {"held": True, "held_votes": 1}
    assert _profile(anon_client, session, a).games_played == 0
    assert session.exec(select(Comparison)).all() == []
    held = session.exec(select(HeldVote)).one()
    assert (held.winner_id, held.subject_id, held.shown_first_id, held.response_ms) == (a["id"], a["id"], b["id"], 4000)
    event = session.exec(select(Event).where(Event.name == "vote")).one()
    assert event.properties == {"draw": False, "held": True}


def test_without_an_account_or_a_guest_token_voting_needs_logging_in(anon_client):
    create_profile(anon_client), create_profile(anon_client)
    assert anon_client.get("/comparisons/next").status_code == 401
    assert anon_client.get("/comparisons/next", headers=_guest("not-a-token")).status_code == 401


def test_only_a_hash_of_the_token_is_stored(anon_client, session):
    a, b = create_profile(anon_client), create_profile(anon_client)
    token = _token()
    _vote(anon_client, _guest(token), a, b)
    guest = session.exec(select(GuestVoter)).one()
    assert guest.token_hash == guest_votes.hash_token(token) != token


def test_a_guest_is_never_shown_or_allowed_a_pair_twice(anon_client):
    a, b = create_profile(anon_client), create_profile(anon_client)
    headers = _guest(_token())
    assert _vote(anon_client, headers, a, b).status_code == 200
    response = anon_client.get("/comparisons/next", headers=headers)
    assert response.status_code == 404
    assert "already compared" in response.json()["detail"]
    assert _vote(anon_client, headers, b, a).status_code == 409


def test_a_guest_can_hold_only_so_many_votes(anon_client, monkeypatch):
    monkeypatch.setattr(guest_votes, "MAX_HELD_VOTES", 2)
    monkeypatch.setattr("app.routers.comparisons.MAX_HELD_VOTES", 2)
    a, b, c = (create_profile(anon_client) for _ in range(3))
    headers = _guest(_token())
    assert _vote(anon_client, headers, a, b).status_code == 200
    assert _vote(anon_client, headers, a, c).status_code == 200
    response = _vote(anon_client, headers, b, c)
    assert (response.status_code, response.json()["detail"]) == (403, guest_votes.GUEST_VOTE_LIMIT)
    response = anon_client.get("/comparisons/next", headers=headers)
    assert (response.status_code, response.json()["detail"]) == (403, guest_votes.GUEST_VOTE_LIMIT)


def test_one_ip_can_only_start_so_many_guests_an_hour(anon_client, monkeypatch):
    monkeypatch.setattr(guest_votes, "NEW_GUESTS_PER_IP", 2)
    a, b = create_profile(anon_client), create_profile(anon_client)
    assert _vote(anon_client, _guest(_token()), a, b).status_code == 200
    assert _vote(anon_client, _guest(_token()), a, b).status_code == 200
    assert _vote(anon_client, _guest(_token()), a, b).status_code == 429


def test_signing_up_applies_held_votes_in_cast_order_with_karma(anon_client, session):
    profiles = [create_profile(anon_client) for _ in range(3)]
    token = _token()
    pairs = list(combinations(profiles, 2))
    for winner, loser in pairs:
        assert _vote(anon_client, _guest(token), winner, loser).status_code == 200
    cast_times = [vote.cast_at for vote in session.exec(select(HeldVote).order_by(col(HeldVote.cast_at))).all()]

    # Tests' accounts start verified and with their details, so they can
    # vote at once (conftest).
    user = _signup(anon_client, "new@example.com", token)["user"]
    assert user["held_votes"] == {"applied": 3, "dropped": 0, "in_review": 0}
    assert user["votes_cast"] == 3
    assert user["karma"] == STARTING_KARMA + 3

    session.expire_all()
    comparisons = session.exec(select(Comparison).order_by(col(Comparison.created_at))).all()
    assert [(c.winner_id, c.loser_id) for c in comparisons] == [(w["id"], l["id"]) for w, l in pairs]
    assert [c.cast_at for c in comparisons] == cast_times
    assert all(c.karma_charged == 0 and c.credits_charged == 0 for c in comparisons)
    assert session.exec(select(HeldVote)).all() == []
    assert session.exec(select(GuestVoter)).all() == []
    applied = session.exec(select(Event).where(Event.name == "held_votes_applied")).one()
    assert applied.properties == {"applied": 3, "dropped": 0}


def test_a_replay_reproduces_ratings_after_held_votes_are_applied(anon_client, engine):
    profiles = [create_profile(anon_client) for _ in range(4)]
    # A live voter, then a guest's votes applied, then more live votes.
    live = fresh_token(anon_client)
    token = _token()
    pairs = list(combinations(profiles, 2))
    for winner, loser in pairs[:2]:
        _vote(anon_client, auth(live), winner, loser)
    for winner, loser in pairs:
        _vote(anon_client, _guest(token), loser, winner)
    _signup(anon_client, "late@example.com", token)
    for winner, loser in pairs[2:]:
        _vote(anon_client, auth(live), winner, loser)

    with Session(engine) as session:
        before = {p.id: (p.elo, p.rating_deviation) for p in session.exec(select(Profile)).all()}
        stored = [
            (c.winner_elo_before, c.winner_elo_after, c.loser_elo_before, c.loser_elo_after)
            for c in session.exec(select(Comparison).order_by(col(Comparison.created_at))).all()
        ]
        assert recompute_ratings(session) == len(pairs) * 2
    with Session(engine) as session:
        after = {p.id: (p.elo, p.rating_deviation) for p in session.exec(select(Profile)).all()}
        replayed = [
            (c.winner_elo_before, c.winner_elo_after, c.loser_elo_before, c.loser_elo_after)
            for c in session.exec(select(Comparison).order_by(col(Comparison.created_at))).all()
        ]
    assert after == pytest.approx(before)
    assert replayed == pytest.approx(stored)


def test_votes_that_cant_count_are_dropped(anon_client, session):
    owner = fresh_token(anon_client)
    gone = create_profile(anon_client, token=owner)
    a, b, c = (create_profile(anon_client) for _ in range(3))
    voter = _signup(anon_client, "voter@example.com")
    own = create_profile(anon_client, token=voter["access_token"])
    # Already compared by the account itself.
    assert _vote(anon_client, auth(voter["access_token"]), a, b).status_code == 200

    token = _token()  # the same person, logged out in another browser
    for winner, loser in ((a, b), (own, c), (gone, c), (a, c)):
        assert _vote(anon_client, _guest(token), winner, loser).status_code == 200
    assert anon_client.delete(f"/profiles/{gone['id']}", headers=auth(owner)).status_code == 204

    response = anon_client.post(
        "/auth/login", json={"email": "voter@example.com", "password": "password123"}, headers=_guest(token)
    )
    assert response.json()["user"]["held_votes"] == {"applied": 1, "dropped": 3, "in_review": 0}
    session.expire_all()
    assert session.exec(select(HeldVote)).all() == []


def test_votes_on_a_suspended_owners_profiles_are_dropped(anon_client, session, engine):
    owner = _signup(anon_client, "owner@example.com")
    a = create_profile(anon_client, token=owner["access_token"])
    b = create_profile(anon_client)
    token = _token()
    _vote(anon_client, _guest(token), a, b)
    with Session(engine) as other:
        from app.models import User
        user = other.get(User, owner["user"]["id"])
        user.suspended_at = datetime.now(timezone.utc)
        other.add(user)
        other.commit()
    assert _signup(anon_client, "voter@example.com", token)["user"]["held_votes"] == {
        "applied": 0, "dropped": 1, "in_review": 0,
    }


def test_held_votes_wait_for_a_confirmed_email_and_details(anon_client, session, auto_verify, about_you):
    a, b = create_profile(anon_client), create_profile(anon_client)
    auto_verify["on"] = about_you["on"] = False
    token = _token()
    signed_up = _signup(anon_client, "slow@example.com", token)
    assert signed_up["user"]["held_votes"] is None
    headers = {**auth(signed_up["access_token"]), **_guest(token)}
    assert _vote(anon_client, headers, a, b).json() == {"held": True, "held_votes": 1}

    from app.models import User
    user = session.exec(select(User).where(User.email == "slow@example.com")).one()
    user.email_verified_at = datetime.now(timezone.utc)
    session.add(user)
    session.commit()
    # Confirmed but no gender or birth date yet: asked for them, as before.
    assert anon_client.get("/comparisons/next", headers=headers).status_code == 409

    response = anon_client.patch(
        "/auth/me", json={"gender": "female", "birth_date": "1990-01-01"}, headers=auth(signed_up["access_token"])
    )
    assert response.json()["held_votes"] == {"applied": 1, "dropped": 0, "in_review": 0}
    assert _profile(anon_client, session, a).games_played == 1


def test_a_guest_already_someones_isnt_taken_over(anon_client, session, auto_verify):
    a, b = create_profile(anon_client), create_profile(anon_client)
    auto_verify["on"] = False
    token = _token()
    first = _signup(anon_client, "first@example.com", token)
    assert _vote(anon_client, {**auth(first["access_token"]), **_guest(token)}, a, b).status_code == 200

    second = _signup(anon_client, "second@example.com", token)
    response = anon_client.get("/comparisons/next", headers={**auth(second["access_token"]), **_guest(token)})
    assert (response.status_code, response.json()["detail"]) == (409, "guest_token_taken")
    # Logged out in that browser, too.
    response = anon_client.get("/comparisons/next", headers=_guest(token))
    assert (response.status_code, response.json()["detail"]) == (409, "guest_token_taken")
    guest = session.exec(select(GuestVoter)).one()
    assert guest.user_id == first["user"]["id"]


def test_held_votes_are_never_charged(anon_client, session):
    owner = fresh_token(anon_client)
    funded = create_profile(anon_client, token=owner)
    other = create_profile(anon_client)
    response = anon_client.post(
        f"/profiles/{funded['id']}/allocation", json={"currency": "karma", "votes": 2}, headers=auth(owner)
    )
    assert response.status_code == 200, response.text
    remaining = _profile(anon_client, session, funded).allocation_remaining

    token = _token()
    _vote(anon_client, _guest(token), funded, other, subject_id=funded["id"])
    _signup(anon_client, "voter@example.com", token)
    assert _profile(anon_client, session, funded).allocation_remaining == remaining
    assert session.exec(select(Comparison)).one().karma_charged == 0


def _shown_first_troll(client, count: int) -> tuple[str, list[dict]]:
    """A guest who picks whichever profile was shown first, on every pair of
    `count` profiles."""
    profiles = [create_profile(client) for _ in range(count)]
    token = _token()
    for winner, loser in combinations(profiles, 2):
        assert _vote(client, _guest(token), winner, loser, shown_first_id=winner["id"]).status_code == 200
    return token, profiles


@pytest.fixture
def admin(anon_client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", ADMIN_EMAIL)
    return auth(_signup(anon_client, ADMIN_EMAIL)["access_token"])


def test_a_trolling_batch_waits_for_an_admin_who_can_apply_it(anon_client, session, admin):
    token, _ = _shown_first_troll(anon_client, 7)  # 21 votes
    user = _signup(anon_client, "troll@example.com", token)["user"]
    assert user["held_votes"] == {"applied": 0, "dropped": 0, "in_review": 21}
    assert user["karma"] == STARTING_KARMA

    rows = anon_client.get("/admin/held-votes", headers=admin).json()
    assert len(rows) == 1
    assert rows[0]["held_votes"] == 21
    assert rows[0]["shown_first_share"] == 1.0
    assert rows[0]["reasons"] == ["picks the profile shown first 100% of the time"]
    assert anon_client.get("/admin/held-votes", headers=auth(fresh_token(anon_client))).status_code == 403

    # Logging in again doesn't apply them.
    response = anon_client.post(
        "/auth/login", json={"email": "troll@example.com", "password": "password123"}, headers=_guest(token)
    )
    assert response.json()["user"]["held_votes"] == {"applied": 0, "dropped": 0, "in_review": 21}

    response = anon_client.post(f"/admin/held-votes/{rows[0]['guest_id']}", json={"action": "apply"}, headers=admin)
    assert response.json() == {"applied": 21, "dropped": 0}
    session.expire_all()
    assert len(session.exec(select(Comparison)).all()) == 21
    assert anon_client.get("/admin/held-votes", headers=admin).json() == []


def test_an_admin_can_discard_a_trolling_batch(anon_client, session, admin):
    token, _ = _shown_first_troll(anon_client, 7)
    _signup(anon_client, "troll@example.com", token)
    guest_id = anon_client.get("/admin/held-votes", headers=admin).json()[0]["guest_id"]
    response = anon_client.post(f"/admin/held-votes/{guest_id}", json={"action": "discard"}, headers=admin)
    assert response.json() == {"applied": 0, "dropped": 21}
    session.expire_all()
    assert session.exec(select(Comparison)).all() == []
    assert session.exec(select(HeldVote)).all() == []
    event = session.exec(select(Event).where(Event.name == "held_votes_reviewed")).one()
    assert event.properties["action"] == "discard"


def test_fast_votes_are_flagged(anon_client):
    profiles = [create_profile(anon_client) for _ in range(5)]
    token = _token()
    for winner, loser in combinations(profiles, 2):  # 10 votes
        _vote(anon_client, _guest(token), winner, loser, response_ms=300)
    user = _signup(anon_client, "quick@example.com", token)["user"]
    assert user["held_votes"]["in_review"] == 10


def test_ordinary_votes_pass_the_checks(anon_client):
    profiles = [create_profile(anon_client) for _ in range(7)]
    token = _token()
    for index, (winner, loser) in enumerate(combinations(profiles, 2)):
        shown_first = winner if index % 2 else loser
        _vote(anon_client, _guest(token), winner, loser, shown_first_id=shown_first["id"], response_ms=3500)
    assert _signup(anon_client, "fair@example.com", token)["user"]["held_votes"]["applied"] == 21


def test_the_account_s_other_guests_still_apply(anon_client):
    troll_token, profiles = _shown_first_troll(anon_client, 7)
    voter = _signup(anon_client, "both@example.com")
    # The flagged batch is linked when they log in in that browser...
    anon_client.post("/auth/login", json={"email": "both@example.com", "password": "password123"},
                     headers=_guest(troll_token))
    # ... and a fair vote from another browser still counts.
    extra = create_profile(anon_client)
    other_token = _token()
    _vote(anon_client, _guest(other_token), extra, profiles[0], shown_first_id=profiles[0]["id"])
    response = anon_client.post(
        "/auth/login", json={"email": "both@example.com", "password": "password123"}, headers=_guest(other_token)
    )
    assert response.json()["user"]["held_votes"] == {"applied": 1, "dropped": 0, "in_review": 21}
    assert voter["user"]["held_votes"] is None


def test_old_guests_expire_unless_under_review(session):
    now = datetime.now(timezone.utc)
    old = GuestVoter(token_hash="old", last_vote_at=now - timedelta(days=31))
    recent = GuestVoter(token_hash="recent", last_vote_at=now - timedelta(days=29))
    reviewed = GuestVoter(token_hash="reviewed", last_vote_at=now - timedelta(days=90), review_since=now)
    session.add_all([old, recent, reviewed])
    session.commit()
    assert guest_votes.delete_expired_guests(session, now) == 1
    session.commit()
    assert {g.token_hash for g in session.exec(select(GuestVoter)).all()} == {"recent", "reviewed"}


def test_deleting_the_account_deletes_its_held_votes(anon_client, session, auto_verify):
    a, b = create_profile(anon_client), create_profile(anon_client)
    auto_verify["on"] = False
    token = _token()
    signed_up = _signup(anon_client, "leaving@example.com", token)
    _vote(anon_client, {**auth(signed_up["access_token"]), **_guest(token)}, a, b)
    response = anon_client.request(
        "DELETE", "/auth/me", json={"password": "password123"}, headers=auth(signed_up["access_token"])
    )
    assert response.status_code == 204
    session.expire_all()
    assert session.exec(select(GuestVoter)).all() == []
    assert session.exec(select(HeldVote)).all() == []

