"""Taking back your latest vote (POST /comparisons/undo, app.voting.undo_vote)."""
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlmodel import Session, select

from app import guest_votes
from app.models import (
    KARMA_PER_VOTE_CAST,
    STARTING_KARMA,
    VOTE_COST,
    Comparison,
    Event,
    HeldVote,
    Profile,
    User,
    VoterProfileInformation,
)
from app.voting import UNDO_WINDOW
from tests.helpers import auth, create_profile, fresh_token

KARMA_COST = VOTE_COST["karma"]


@pytest.fixture(autouse=True)
def fresh_limits():
    guest_votes.reset_limits()
    yield
    guest_votes.reset_limits()


def _me(client, token: str | None = None) -> dict:
    headers = auth(token) if token else {}
    return client.get("/auth/me", headers=headers).json()


def _vote(client, winner: dict, loser: dict, headers: dict | None = None, **extra):
    body = {"winner_id": winner["id"], "loser_id": loser["id"], **extra}
    response = client.post("/comparisons", json=body, headers=headers or {})
    assert response.status_code == 200, response.text
    return response.json()


def _undo(client, headers: dict | None = None):
    return client.post("/comparisons/undo", headers=headers or {})


def _profile(session: Session, profile: dict) -> Profile:
    session.expire_all()
    return session.get(Profile, profile["id"])


def _owned(client) -> tuple[str, dict]:
    token = fresh_token(client)
    return token, create_profile(client, token=token)


def _allocate(client, token: str, profile: dict, currency: str, votes: int) -> None:
    response = client.post(
        f"/profiles/{profile['id']}/allocation", json={"currency": currency, "votes": votes}, headers=auth(token)
    )
    assert response.status_code == 200, response.text


def test_undo_puts_everything_back_and_returns_the_pair(client, session):
    a, b = create_profile(client), create_profile(client)
    before_a, before_b = _profile(session, a), _profile(session, b)
    rating_a, rd_a, rating_b, rd_b = before_a.elo, before_a.rating_deviation, before_b.elo, before_b.rating_deviation

    _vote(client, a, b, subject_id=b["id"], shown_first_id=b["id"])
    assert _me(client)["karma"] == STARTING_KARMA + KARMA_PER_VOTE_CAST

    response = _undo(client)
    assert response.status_code == 200, response.text
    pair = response.json()
    # In the order it was shown, with the same subject.
    assert (pair["profile_a"]["id"], pair["profile_b"]["id"], pair["subject_id"]) == (b["id"], a["id"], b["id"])
    assert pair["voter_karma"] == STARTING_KARMA

    after_a, after_b = _profile(session, a), _profile(session, b)
    assert (after_a.elo, after_a.rating_deviation, after_a.games_played) == (rating_a, rd_a, 0)
    assert (after_b.elo, after_b.rating_deviation, after_b.games_played) == (rating_b, rd_b, 0)
    assert session.exec(select(Comparison)).all() == []
    assert session.exec(select(VoterProfileInformation)).all() == []
    assert _me(client)["karma"] == STARTING_KARMA
    event = session.exec(select(Event).where(Event.name == "vote_undone")).one()
    assert event.properties == {"draw": False, "held": False}

    # And the pair can be voted on again, the other way.
    _vote(client, b, a, subject_id=b["id"])
    assert _profile(session, b).games_played == 1


def test_undo_takes_back_only_this_vote_s_information(client, session):
    a, b, c = create_profile(client), create_profile(client), create_profile(client)
    _vote(client, a, b)
    me = _me(client)["id"]
    session.expire_all()
    earlier = session.get(VoterProfileInformation, (a["id"], me)).information

    _vote(client, a, c)
    assert _undo(client).status_code == 200
    session.expire_all()
    assert session.get(VoterProfileInformation, (a["id"], me)).information == pytest.approx(earlier)
    assert session.get(VoterProfileInformation, (c["id"], me)) is None


def test_undo_gives_the_subject_back_what_it_paid(client, session):
    owner, subject = _owned(client)
    opponent = create_profile(client)
    _allocate(client, owner, subject, "karma", 1)

    assert _vote(client, subject, opponent, subject_id=subject["id"])["karma_charged"] == KARMA_COST
    # That spent the allocation, so the profile went unfunded.
    assert _profile(session, subject).funding is None

    assert _undo(client).status_code == 200
    refunded = _profile(session, subject)
    assert (refunded.funding, refunded.allocation_remaining) == ("karma", KARMA_COST)
    assert _me(client, owner)["karma"] == STARTING_KARMA - KARMA_COST


def test_a_refund_in_a_currency_the_profile_no_longer_uses_goes_to_the_wallet(client, session, engine):
    owner, subject = _owned(client)
    opponent = create_profile(client)
    _allocate(client, owner, subject, "karma", 2)
    _vote(client, subject, opponent, subject_id=subject["id"])

    owner_id = _me(client, owner)["id"]
    with Session(engine) as other:
        user = other.get(User, owner_id)
        user.credits = 1
        other.add(user)
        other.commit()
    _allocate(client, owner, subject, "credits", 1)  # returns the karma left first
    karma_before = _me(client, owner)["karma"]

    assert _undo(client).status_code == 200
    assert _me(client, owner)["karma"] == karma_before + KARMA_COST
    assert _profile(session, subject).funding == "credits"


def test_too_late_once_someone_else_has_voted_on_either_profile(client, session):
    a, b, c = create_profile(client), create_profile(client), create_profile(client)
    _vote(client, a, b)
    _vote(client, c, b, headers=auth(fresh_token(client)))

    response = _undo(client)
    assert response.status_code == 409
    assert "too late" in response.json()["detail"]
    assert len(session.exec(select(Comparison)).all()) == 2


def test_nothing_to_undo(client):
    assert _undo(client).status_code == 404


def test_too_late_after_the_window(client, session):
    a, b = create_profile(client), create_profile(client)
    _vote(client, a, b)
    comparison = session.exec(select(Comparison)).one()
    comparison.created_at -= UNDO_WINDOW + timedelta(seconds=1)
    session.add(comparison)
    session.commit()
    assert _undo(client).status_code == 404


def test_cant_undo_once_a_profile_is_deleted(client):
    owner, mine = _owned(client)
    other = create_profile(client)
    _vote(client, mine, other)
    client.delete(f"/profiles/{mine['id']}", headers=auth(owner))
    assert _undo(client).status_code == 409


def test_karma_already_spent_doesnt_go_below_zero(client, engine):
    a, b = create_profile(client), create_profile(client)
    _vote(client, a, b)
    me = _me(client)["id"]
    with Session(engine) as other:
        user = other.get(User, me)
        user.karma = 0
        other.add(user)
        other.commit()
    assert _undo(client).status_code == 200
    assert _me(client)["karma"] == 0


def test_a_guest_can_undo_a_held_vote(anon_client, session):
    a, b = create_profile(anon_client), create_profile(anon_client)
    headers = {"X-Guest-Token": uuid4().hex}
    _vote(anon_client, a, b, headers=headers, subject_id=a["id"], shown_first_id=a["id"])
    assert len(session.exec(select(HeldVote)).all()) == 1

    response = _undo(anon_client, headers)
    assert response.status_code == 200, response.text
    pair = response.json()
    assert (pair["profile_a"]["id"], pair["subject_id"], pair["held_votes"]) == (a["id"], a["id"], 0)
    session.expire_all()
    assert session.exec(select(HeldVote)).all() == []
    # The same pair can be voted on again.
    _vote(anon_client, b, a, headers=headers)


def test_a_guest_with_nothing_held_has_nothing_to_undo(anon_client):
    assert _undo(anon_client, {"X-Guest-Token": uuid4().hex}).status_code == 404
