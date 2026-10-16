from collections import Counter

import pytest
from sqlmodel import Session

from app.models import STARTING_KARMA, User
from tests.helpers import auth, create_profile, fresh_token


def _me(client, token: str | None = None) -> dict:
    headers = auth(token) if token else {}
    return client.get("/auth/me", headers=headers).json()


def _set_karma(engine, user_id: str, karma: int) -> None:
    with Session(engine) as session:
        user = session.get(User, user_id)
        user.karma = karma
        session.add(user)
        session.commit()


def _owned_profile(client) -> tuple[str, dict, str]:
    """(owner's token, a submitted profile of theirs, owner's user id)."""
    token = fresh_token(client)
    return token, create_profile(client, token=token), _me(client, token)["id"]


def _vote(client, winner: dict, loser: dict, **extra):
    return client.post("/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"], **extra})


def test_new_users_start_with_some_karma(client):
    assert _me(client)["karma"] == STARTING_KARMA


def test_voting_earns_karma_and_the_subject_s_owner_pays(client):
    owner_token, subject, _ = _owned_profile(client)
    opponent_token, opponent, _ = _owned_profile(client)

    response = _vote(client, opponent, subject, subject_id=subject["id"])
    assert response.status_code == 200
    assert response.json()["karma_charged"] is True
    assert response.json()["subject_id"] == subject["id"]

    assert _me(client)["karma"] == STARTING_KARMA + 1
    assert _me(client, owner_token)["karma"] == STARTING_KARMA - 1
    # Only the subject pays; the opponent's owner is untouched.
    assert _me(client, opponent_token)["karma"] == STARTING_KARMA


def test_inactive_subject_is_not_charged(client):
    owner_token, subject, _ = _owned_profile(client)
    opponent = create_profile(client)
    client.patch(f"/profiles/{subject['id']}", json={"is_active": False}, headers=auth(owner_token))

    assert _vote(client, subject, opponent, subject_id=subject["id"]).json()["karma_charged"] is False
    assert _me(client, owner_token)["karma"] == STARTING_KARMA
    assert _me(client)["karma"] == STARTING_KARMA + 1


def test_owner_out_of_karma_is_not_charged_below_zero(client, engine):
    owner_token, subject, owner_id = _owned_profile(client)
    opponent = create_profile(client)
    _set_karma(engine, owner_id, 0)

    assert _vote(client, subject, opponent, subject_id=subject["id"]).json()["karma_charged"] is False
    assert _me(client, owner_token)["karma"] == 0


def test_vote_without_a_subject_still_earns_karma(client):
    a, b = create_profile(client), create_profile(client)
    response = _vote(client, a, b)
    assert response.status_code == 200
    assert response.json()["karma_charged"] is False
    assert _me(client)["karma"] == STARTING_KARMA + 1


@pytest.mark.parametrize("field", ["subject_id", "shown_first_id"])
def test_subject_and_shown_first_must_be_one_of_the_pair(client, field):
    a, b, other = create_profile(client), create_profile(client), create_profile(client)
    assert _vote(client, a, b, **{field: other["id"]}).status_code == 400


def test_vote_records_response_time_and_display_order(client):
    a, b = create_profile(client), create_profile(client)
    comparison = _vote(client, a, b, response_ms=1234, shown_first_id=b["id"]).json()
    assert comparison["response_ms"] == 1234
    assert comparison["shown_first_id"] == b["id"]


def test_next_comparison_names_the_subject_and_the_voter_s_karma(client):
    a, b = create_profile(client), create_profile(client)
    pair = client.get("/comparisons/next").json()
    shown = {pair["profile_a"]["id"], pair["profile_b"]["id"]}
    assert shown == {a["id"], b["id"]}
    assert pair["subject_id"] in shown
    assert pair["voter_karma"] == STARTING_KARMA


def test_karma_tier_profiles_are_shown_first(client, engine):
    _, paying, _ = _owned_profile(client)
    for _ in range(4):
        _, _, broke_owner_id = _owned_profile(client)
        _set_karma(engine, broke_owner_id, 0)

    subjects = Counter(client.get("/comparisons/next").json()["subject_id"] for _ in range(30))
    assert subjects == {paying["id"]: 30}


def test_inactive_profiles_fall_back_to_the_free_tier(client):
    owner_token, inactive, _ = _owned_profile(client)
    client.patch(f"/profiles/{inactive['id']}", json={"is_active": False}, headers=auth(owner_token))
    _, active, _ = _owned_profile(client)
    create_profile(client)

    subjects = {client.get("/comparisons/next").json()["subject_id"] for _ in range(30)}
    assert inactive["id"] not in subjects


def test_active_flag_can_change_after_submitting(client):
    owner_token, profile, _ = _owned_profile(client)
    assert profile["is_active"] is True
    response = client.patch(f"/profiles/{profile['id']}", json={"is_active": False}, headers=auth(owner_token))
    assert response.status_code == 200
    assert response.json()["is_active"] is False
