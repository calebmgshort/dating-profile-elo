import random
from collections import Counter

import pytest
from sqlmodel import Session

import app.pairing
from app.models import KARMA_PER_VOTE_CAST, STARTING_KARMA, VOTE_COST, User
from tests.helpers import auth, create_draft, create_profile, fresh_token, win_a_vote

KARMA_COST = VOTE_COST["karma"]


def _me(client, token: str | None = None) -> dict:
    headers = auth(token) if token else {}
    return client.get("/auth/me", headers=headers).json()


def _set_wallet(engine, user_id: str, *, karma: int | None = None, credits: int | None = None) -> None:
    with Session(engine) as session:
        user = session.get(User, user_id)
        if karma is not None:
            user.karma = karma
        if credits is not None:
            user.credits = credits
        session.add(user)
        session.commit()


def _owned_profile(client) -> tuple[str, dict, str]:
    """(owner's token, a submitted profile of theirs, owner's user id)."""
    token = fresh_token(client)
    return token, create_profile(client, token=token), _me(client, token)["id"]


def _allocate(client, token: str, profile: dict, currency: str, votes: int):
    return client.post(
        f"/profiles/{profile['id']}/allocation", json={"currency": currency, "votes": votes}, headers=auth(token)
    )


def _vote(client, winner: dict, loser: dict, **extra):
    return client.post("/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"], **extra})


# ---- the wallet ----


def test_new_users_start_with_some_karma_and_no_credits(client):
    me = _me(client)
    assert (me["karma"], me["credits"]) == (STARTING_KARMA, 0)


def test_rules_endpoint_reports_the_numbers(anon_client):
    rules = anon_client.get("/karma/rules").json()
    assert rules == {
        "karma_per_vote_cast": KARMA_PER_VOTE_CAST,
        "karma_per_vote_received": KARMA_COST,
        "credits_per_vote_received": VOTE_COST["credits"],
        "karma_test_limit": None,
        "starting_karma": STARTING_KARMA,
        "checkout_open": False,
    }


# ---- allocating ----


def test_allocating_karma_moves_it_from_the_wallet_to_the_profile(client):
    token, profile, _ = _owned_profile(client)
    response = _allocate(client, token, profile, "karma", 3)
    assert response.status_code == 200
    assert (response.json()["funding"], response.json()["votes_remaining"]) == ("karma", 3)
    assert _me(client, token)["karma"] == STARTING_KARMA - 3 * KARMA_COST

    # Topping up adds to what's left.
    assert _allocate(client, token, profile, "karma", 2).json()["votes_remaining"] == 5


def test_allocation_is_private_to_the_owner(client):
    token, profile, _ = _owned_profile(client)
    win_a_vote(client, profile)
    _allocate(client, token, profile, "karma", 1)
    seen = client.get(f"/profiles/{profile['id']}").json()
    assert (seen["funding"], seen["votes_remaining"]) == (None, 0)


def test_cannot_allocate_more_than_the_wallet_holds(client):
    token, profile, _ = _owned_profile(client)
    response = _allocate(client, token, profile, "karma", STARTING_KARMA // KARMA_COST + 1)
    assert response.status_code == 409
    assert _me(client, token)["karma"] == STARTING_KARMA

    response = _allocate(client, token, profile, "credits", 1)
    assert response.status_code == 409
    assert response.json()["detail"] == "You have no credits"


def test_allocation_needs_a_positive_number_of_votes_and_a_known_currency(client):
    token, profile, _ = _owned_profile(client)
    assert _allocate(client, token, profile, "karma", 0).status_code == 400
    assert _allocate(client, token, profile, "gold", 1).status_code == 422


def test_only_the_owner_can_allocate_and_only_to_a_submitted_profile(client):
    _, profile, _ = _owned_profile(client)
    assert _allocate(client, fresh_token(client), profile, "karma", 1).status_code == 404

    token = fresh_token(client)
    draft = create_draft(client, token)
    assert _allocate(client, token, draft, "karma", 1).status_code == 409


def test_karma_can_fund_any_number_of_profiles_while_there_is_no_limit(client):
    token, first, _ = _owned_profile(client)
    second = create_profile(client, token=token, label="second")
    assert _allocate(client, token, first, "karma", 1).status_code == 200
    assert _allocate(client, token, second, "karma", 1).status_code == 200


def _submit(client, token: str, draft: dict, **body):
    response = client.post(f"/profiles/{draft['id']}/submit", json=body or None, headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()


def test_submitting_with_use_karma_puts_the_whole_wallet_on_the_profile(client, engine):
    token = fresh_token(client)
    _set_wallet(engine, _me(client, token)["id"], karma=11)
    profile = _submit(client, token, create_draft(client, token), use_karma=True)
    assert (profile["funding"], profile["votes_remaining"]) == ("karma", 11 // KARMA_COST)
    assert _me(client, token)["karma"] == 11 % KARMA_COST


def test_submitting_without_use_karma_leaves_the_wallet_alone(client):
    token = fresh_token(client)
    profile = _submit(client, token, create_draft(client, token))
    assert profile["funding"] is None
    assert _me(client, token)["karma"] == STARTING_KARMA
    profile = _submit(client, token, create_draft(client, token), use_karma=False)
    assert profile["funding"] is None
    assert _me(client, token)["karma"] == STARTING_KARMA


def test_submitting_with_use_karma_and_too_little_karma_still_submits(client, engine):
    token = fresh_token(client)
    _set_wallet(engine, _me(client, token)["id"], karma=KARMA_COST - 1)
    profile = _submit(client, token, create_draft(client, token), use_karma=True)
    assert (profile["status"], profile["funding"]) == ("submitted", None)
    assert _me(client, token)["karma"] == KARMA_COST - 1


def test_submitting_with_use_karma_past_the_limit_still_submits(client, engine, monkeypatch):
    monkeypatch.setattr("app.allocation.KARMA_TEST_LIMIT", 1)
    token = fresh_token(client)
    first = _submit(client, token, create_draft(client, token), use_karma=True)
    assert first["funding"] == "karma"
    # The first took the whole wallet; refill it so the second has karma to try.
    _set_wallet(engine, _me(client, token)["id"], karma=STARTING_KARMA)
    second = _submit(client, token, create_draft(client, token), use_karma=True)
    assert (second["status"], second["funding"]) == ("submitted", None)
    assert _me(client, token)["karma"] == STARTING_KARMA


def test_karma_can_fund_only_one_profile_at_a_time_with_a_limit_of_1(client, engine, monkeypatch):
    monkeypatch.setattr("app.allocation.KARMA_TEST_LIMIT", 1)
    token, first, user_id = _owned_profile(client)
    second = create_profile(client, token=token, label="second")
    _allocate(client, token, first, "karma", 1)

    response = _allocate(client, token, second, "karma", 1)
    assert response.status_code == 409
    assert "variant" in response.json()["detail"]  # names the profile using it

    # Credits have no such limit.
    _set_wallet(engine, user_id, credits=5)
    assert _allocate(client, token, second, "credits", 5).status_code == 200
    assert _me(client, token)["credits"] == 0

    # Once the first's karma is taken back, the second can use karma.
    client.delete(f"/profiles/{first['id']}/allocation", headers=auth(token))
    assert _allocate(client, token, second, "karma", 1).status_code == 200


def test_switching_currency_returns_the_unspent_allocation(client, engine):
    token, profile, user_id = _owned_profile(client)
    _set_wallet(engine, user_id, credits=4)
    _allocate(client, token, profile, "karma", 2)

    response = _allocate(client, token, profile, "credits", 4)
    assert (response.json()["funding"], response.json()["votes_remaining"]) == ("credits", 4)
    me = _me(client, token)
    assert (me["karma"], me["credits"]) == (STARTING_KARMA, 0)


def test_taking_back_returns_the_unspent_allocation(client):
    token, profile, _ = _owned_profile(client)
    _allocate(client, token, profile, "karma", 2)
    response = client.delete(f"/profiles/{profile['id']}/allocation", headers=auth(token))
    assert (response.json()["funding"], response.json()["votes_remaining"]) == (None, 0)
    assert _me(client, token)["karma"] == STARTING_KARMA


def test_deleting_a_profile_returns_its_allocation(client):
    token, profile, _ = _owned_profile(client)
    _allocate(client, token, profile, "karma", 2)
    client.delete(f"/profiles/{profile['id']}", headers=auth(token))
    assert _me(client, token)["karma"] == STARTING_KARMA


# ---- paying for votes ----


def test_voting_earns_karma_and_the_subject_s_allocation_pays(client):
    owner_token, subject, _ = _owned_profile(client)
    opponent_token, opponent, _ = _owned_profile(client)
    _allocate(client, owner_token, subject, "karma", 2)
    _allocate(client, opponent_token, opponent, "karma", 2)

    response = _vote(client, opponent, subject, subject_id=subject["id"])
    assert response.status_code == 200
    assert (response.json()["karma_charged"], response.json()["credits_charged"]) == (KARMA_COST, 0)

    assert _me(client)["karma"] == STARTING_KARMA + KARMA_PER_VOTE_CAST
    owned = client.get(f"/profiles/{subject['id']}", headers=auth(owner_token)).json()
    assert owned["votes_remaining"] == 1
    # The wallet was charged when allocating, not again now; the opponent pays nothing.
    assert _me(client, owner_token)["karma"] == STARTING_KARMA - 2 * KARMA_COST
    opponent_now = client.get(f"/profiles/{opponent['id']}", headers=auth(opponent_token)).json()
    assert opponent_now["votes_remaining"] == 2


def test_credits_pay_one_per_vote(client, engine):
    owner_token, subject, owner_id = _owned_profile(client)
    _set_wallet(engine, owner_id, credits=1)
    _allocate(client, owner_token, subject, "credits", 1)
    opponent = create_profile(client)

    response = _vote(client, subject, opponent, subject_id=subject["id"])
    assert (response.json()["karma_charged"], response.json()["credits_charged"]) == (0, 1)
    owned = client.get(f"/profiles/{subject['id']}", headers=auth(owner_token)).json()
    # Spent: the profile is unfunded again.
    assert (owned["funding"], owned["votes_remaining"]) == (None, 0)


def test_unfunded_subject_gets_the_vote_free(client):
    owner_token, subject, _ = _owned_profile(client)
    opponent = create_profile(client)
    response = _vote(client, subject, opponent, subject_id=subject["id"])
    assert (response.json()["karma_charged"], response.json()["credits_charged"]) == (0, 0)
    assert _me(client, owner_token)["karma"] == STARTING_KARMA
    assert _me(client)["karma"] == STARTING_KARMA + KARMA_PER_VOTE_CAST


def test_vote_without_a_subject_still_earns_karma(client):
    a, b = create_profile(client), create_profile(client)
    response = _vote(client, a, b)
    assert response.status_code == 200
    assert response.json()["karma_charged"] == 0
    assert _me(client)["karma"] == STARTING_KARMA + KARMA_PER_VOTE_CAST


def test_me_counts_the_votes_you_have_cast(client):
    assert _me(client)["votes_cast"] == 0
    a, b, c = create_profile(client), create_profile(client), create_profile(client)
    _vote(client, a, b)
    _vote(client, a, c)
    assert _me(client)["votes_cast"] == 2


@pytest.mark.parametrize("field", ["subject_id", "shown_first_id"])
def test_subject_and_shown_first_must_be_one_of_the_pair(client, field):
    a, b, other = create_profile(client), create_profile(client), create_profile(client)
    assert _vote(client, a, b, **{field: other["id"]}).status_code == 400


def test_vote_records_response_time_and_display_order(client):
    a, b = create_profile(client), create_profile(client)
    comparison = _vote(client, a, b, response_ms=1234, shown_first_id=b["id"]).json()
    assert comparison["response_ms"] == 1234
    assert comparison["shown_first_id"] == b["id"]


# ---- who gets shown ----


def test_next_comparison_names_the_subject_and_the_voter_s_karma(client):
    a, b = create_profile(client), create_profile(client)
    pair = client.get("/comparisons/next").json()
    shown = {pair["profile_a"]["id"], pair["profile_b"]["id"]}
    assert shown == {a["id"], b["id"]}
    assert pair["subject_id"] in shown
    assert pair["voter_karma"] == STARTING_KARMA


def test_funded_profiles_are_shown_more_often_credits_most(client, engine, monkeypatch):
    monkeypatch.setattr(app.pairing, "_rng", random.Random(0))
    karma_token, karma_funded, _ = _owned_profile(client)
    _allocate(client, karma_token, karma_funded, "karma", 1)
    free = [create_profile(client) for _ in range(3)]

    subjects = Counter(client.get("/comparisons/next").json()["subject_id"] for _ in range(60))
    assert subjects[karma_funded["id"]] > max(subjects[profile["id"]] for profile in free)

    credits_token, credit_funded, credits_owner = _owned_profile(client)
    _set_wallet(engine, credits_owner, credits=1)
    _allocate(client, credits_token, credit_funded, "credits", 1)
    subjects = Counter(client.get("/comparisons/next").json()["subject_id"] for _ in range(60))
    assert subjects[credit_funded["id"]] > subjects[karma_funded["id"]] > max(subjects[p["id"]] for p in free)


def _vote_as(client, token: str, winner: dict, loser: dict, subject: dict):
    return client.post(
        "/comparisons",
        json={"winner_id": winner["id"], "loser_id": loser["id"], "subject_id": subject["id"]},
        headers=auth(token),
    ).json()


def test_votes_from_different_people_are_charged_until_the_allocation_runs_out(client, engine):
    owner_token, subject, owner_id = _owned_profile(client)
    _set_wallet(engine, owner_id, credits=3)
    _allocate(client, owner_token, subject, "credits", 3)
    opponent = create_profile(client)

    charged = [_vote_as(client, fresh_token(client), subject, opponent, subject)["credits_charged"] for _ in range(4)]
    assert charged == [1, 1, 1, 0]
    owned = client.get(f"/profiles/{subject['id']}", headers=auth(owner_token)).json()
    assert (owned["funding"], owned["votes_remaining"]) == (None, 0)


def test_a_vote_worth_too_little_to_the_profile_is_free(client, engine):
    # One voter's repeat opinions on a profile count less and less (app.elo),
    # so after a few of them a vote isn't worth paying for: the owner keeps
    # the allocation for votes that count, and the voter still earns karma.
    owner_token, subject, owner_id = _owned_profile(client)
    _set_wallet(engine, owner_id, credits=10)
    _allocate(client, owner_token, subject, "credits", 10)
    voter = fresh_token(client)
    opponents = [create_profile(client) for _ in range(8)]

    charged = [_vote_as(client, voter, subject, opponent, subject)["credits_charged"] for opponent in opponents]
    assert charged[0] == 1
    assert charged[-1] == 0
    assert charged == sorted(charged, reverse=True)  # once free, stays free for this voter
    assert _me(client, voter)["karma"] == STARTING_KARMA + len(opponents) * KARMA_PER_VOTE_CAST
    owned = client.get(f"/profiles/{subject['id']}", headers=auth(owner_token)).json()
    assert (owned["funding"], owned["votes_remaining"]) == ("credits", 10 - sum(charged))
