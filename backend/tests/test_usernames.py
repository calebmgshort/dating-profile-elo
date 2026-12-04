from datetime import datetime, timedelta, timezone

import pytest

from app.models import UsernameHold
from app.usernames import USERNAME_HOLD
from tests.helpers import auth, signup_body


@pytest.fixture(name="client")
def client_fixture(anon_client):
    # These tests sign up their own users.
    return anon_client


def _signup(client, email, username, **fields):
    return client.post("/auth/signup", json=signup_body(email, username=username, **fields))


def _token(client, email, username):
    response = _signup(client, email, username)
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _rename(client, token, username):
    return client.patch("/auth/me", json={"username": username}, headers=auth(token))


def test_signup_sets_the_username_as_typed(client):
    response = _signup(client, "sam@example.com", "  Sam_Rivers  ")
    assert response.status_code == 200
    assert response.json()["user"]["username"] == "Sam_Rivers"


def test_signup_requires_a_username(client):
    body = signup_body("sam@example.com")
    del body["username"]
    assert client.post("/auth/signup", json=body).status_code == 422


@pytest.mark.parametrize("username", ["ab", "x" * 21, "sam rivers", "sam-rivers", "sám", ""])
def test_badly_formed_usernames_are_refused(client, username):
    assert _signup(client, "sam@example.com", username).status_code == 400


@pytest.mark.parametrize("username", ["admin", "Moderator", "support", "deleted_user", "sam_admin", "TheModerator"])
def test_reserved_usernames_are_refused(client, username):
    assert _signup(client, "sam@example.com", username).status_code == 400


def test_usernames_are_unique_ignoring_case(client):
    _token(client, "first@example.com", "Sam")
    assert _signup(client, "second@example.com", "sAM").status_code == 409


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
    assert _signup(client, "second@example.com", "original").status_code == 409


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

    assert _signup(client, "second@example.com", "original").status_code == 200
    assert session.get(UsernameHold, "original") is None


def test_a_deleted_accounts_name_is_held(client):
    token = _token(client, "leaver@example.com", "leaver")
    client.request("DELETE", "/auth/me", json={"password": "password123"}, headers=auth(token))
    assert _signup(client, "other@example.com", "leaver").status_code == 409


def test_email_notifications_are_on_by_default(client):
    assert _signup(client, "sam@example.com", "sam").json()["user"]["email_notifications"] is True


def test_email_notifications_can_be_turned_off_at_signup_and_back_on(client):
    response = _signup(client, "sam@example.com", "sam", email_notifications=False)
    assert response.json()["user"]["email_notifications"] is False

    token = response.json()["access_token"]
    response = client.patch("/auth/me", json={"email_notifications": True}, headers=auth(token))
    assert response.json()["email_notifications"] is True


def test_updating_one_setting_leaves_the_other(client):
    token = _token(client, "sam@example.com", "sam")
    response = client.patch("/auth/me", json={"email_notifications": False}, headers=auth(token))
    assert response.json()["username"] == "sam"


def test_update_needs_a_login(client):
    assert client.patch("/auth/me", json={"username": "someone"}).status_code == 401
