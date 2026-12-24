import random
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app import usernames
from app.models import UsernameHold
from app.usernames import (
    ADJECTIVES,
    MAX_LENGTH,
    NOUNS,
    RESERVED,
    RESERVED_PARTS,
    USERNAME_HOLD,
    made_up_username,
)
from tests.helpers import auth, signup


@pytest.fixture(name="client")
def client_fixture(anon_client):
    # These tests sign up their own users.
    return anon_client


def _claim(client, email, username):
    """Sign up as email, then try to take username: the rename's response."""
    token = signup(client, email)["access_token"]
    return client.patch("/auth/me", json={"username": username}, headers=auth(token))


def _token(client, email, username):
    response = _claim(client, email, username)
    assert response.status_code == 200, response.text
    return response.request.headers["Authorization"].removeprefix("Bearer ")


def _rename(client, token, username):
    return client.patch("/auth/me", json={"username": username}, headers=auth(token))


def test_signup_makes_up_a_username(client):
    username = signup(client, "sam@example.com")["user"]["username"]
    adjective, noun, digits = username.split("_")
    assert adjective in ADJECTIVES and noun in NOUNS and 10 <= int(digits) <= 99


def test_a_username_is_kept_as_typed_less_the_spaces(client):
    assert _claim(client, "sam@example.com", "  Sam_Rivers  ").json()["username"] == "Sam_Rivers"


@pytest.mark.parametrize("username", ["ab", "x" * 21, "sam rivers", "sam-rivers", "sám", ""])
def test_badly_formed_usernames_are_refused(client, username):
    assert _claim(client, "sam@example.com", username).status_code == 400


@pytest.mark.parametrize("username", ["admin", "Moderator", "support", "deleted_user", "sam_admin", "TheModerator"])
def test_reserved_usernames_are_refused(client, username):
    assert _claim(client, "sam@example.com", username).status_code == 400


def test_usernames_are_unique_ignoring_case(client):
    _token(client, "first@example.com", "Sam")
    assert _claim(client, "second@example.com", "sAM").status_code == 409


def test_rename(client):
    token = _token(client, "sam@example.com", "sam")
    response = _rename(client, token, "samuel")
    assert response.status_code == 200
    assert response.json()["username"] == "samuel"
    assert client.get("/auth/me", headers=auth(token)).json()["username"] == "samuel"


def test_changing_only_the_case_is_allowed(client):
    token = _token(client, "sam@example.com", "sam")
    assert _rename(client, token, "Sam").json()["username"] == "Sam"


def test_cant_rename_to_someone_elses_name(client):
    _token(client, "first@example.com", "taken")
    token = _token(client, "second@example.com", "mine")
    assert _rename(client, token, "TAKEN").status_code == 409


def test_an_old_name_is_held_from_others(client):
    token = _token(client, "first@example.com", "original")
    _rename(client, token, "renamed")
    assert _claim(client, "second@example.com", "original").status_code == 409


def test_the_previous_owner_can_take_their_old_name_back(client):
    token = _token(client, "first@example.com", "original")
    _rename(client, token, "renamed")
    assert _rename(client, token, "original").status_code == 200


def test_a_held_name_is_free_once_the_hold_is_over(client, session):
    token = _token(client, "first@example.com", "original")
    _rename(client, token, "renamed")
    hold = session.get(UsernameHold, "original")
    hold.released_at = datetime.now(timezone.utc) - USERNAME_HOLD - timedelta(minutes=1)
    session.add(hold)
    session.commit()

    assert _claim(client, "second@example.com", "original").status_code == 200
    assert session.get(UsernameHold, "original") is None


def test_a_deleted_accounts_name_is_held(client):
    token = _token(client, "leaver@example.com", "leaver")
    client.request("DELETE", "/auth/me", json={"password": "password123"}, headers=auth(token))
    assert _claim(client, "other@example.com", "leaver").status_code == 409


def test_email_notifications_are_on_by_default_and_can_be_turned_off_and_on(client):
    body = signup(client, "sam@example.com")
    assert body["user"]["email_notifications"] is True
    token = body["access_token"]
    for on in (False, True):
        response = client.patch("/auth/me", json={"email_notifications": on}, headers=auth(token))
        assert response.json()["email_notifications"] is on


def test_updating_one_setting_leaves_the_other(client):
    token = _token(client, "sam@example.com", "sam")
    response = client.patch("/auth/me", json={"email_notifications": False}, headers=auth(token))
    assert response.json()["username"] == "sam"


def test_update_needs_a_login(client):
    assert client.patch("/auth/me", json={"username": "someone"}).status_code == 401


# ---- the names made up at signup ----


class _Fixed(random.Random):
    """Picks the first word each time, and digits from a list."""

    def __init__(self, digits):
        super().__init__()
        self.digits = list(digits)

    def choice(self, seq):
        return seq[0]

    def randrange(self, start, stop):
        return self.digits.pop(0)


def test_every_made_up_name_is_a_valid_one():
    longest = max(map(len, ADJECTIVES)) + max(map(len, NOUNS)) + len("__123")
    assert longest <= MAX_LENGTH
    for word in (*ADJECTIVES, *NOUNS):
        assert word not in RESERVED and not any(part in word for part in RESERVED_PARTS)


def test_a_clash_tries_again(client, session):
    _token(client, "first@example.com", f"{ADJECTIVES[0]}_{NOUNS[0]}_42")
    assert made_up_username(session, _Fixed([42, 43])) == f"{ADJECTIVES[0]}_{NOUNS[0]}_43"


def test_many_clashes_move_to_three_digits(session, monkeypatch):
    taken = {f"{ADJECTIVES[0]}_{NOUNS[0]}_{n}" for n in range(10, 100)}

    def check(session, username, user=None):
        if username in taken:
            raise HTTPException(status_code=409)
        return username

    monkeypatch.setattr(usernames, "check_username", check)
    assert made_up_username(session, _Fixed([*range(10, 20), 500])) == f"{ADJECTIVES[0]}_{NOUNS[0]}_500"


def test_it_gives_up_rather_than_loop_forever(session, monkeypatch):
    def always_taken(session, username, user=None):
        raise HTTPException(status_code=409)

    monkeypatch.setattr(usernames, "check_username", always_taken)
    with pytest.raises(RuntimeError):
        made_up_username(session, _Fixed([*range(10, 20), *range(100, 110)]))
