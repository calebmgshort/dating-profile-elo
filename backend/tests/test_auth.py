import io
from datetime import date, timedelta

import pytest

from app.models import age_on
from tests.helpers import TINY_PNG, signup_body


@pytest.fixture(name="client")
def client_fixture(anon_client):
    # These tests manage their own login state.
    return anon_client


def test_signup_creates_account_and_returns_token(client):
    response = client.post(
        "/auth/signup", json=signup_body("new@example.com")
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "new@example.com"
    assert body["access_token"]


def test_signup_rejects_duplicate_email(client):
    client.post("/auth/signup", json=signup_body("dupe@example.com"))
    response = client.post(
        "/auth/signup", json=signup_body("dupe@example.com")
    )
    assert response.status_code == 400


def test_signup_rejects_invalid_email(client):
    response = client.post(
        "/auth/signup", json=signup_body("not-an-email")
    )
    assert response.status_code == 400


def test_signup_rejects_short_password(client):
    response = client.post(
        "/auth/signup", json=signup_body("short@example.com", "short")
    )
    assert response.status_code == 400


def test_signup_rejects_password_over_72_bytes(client):
    response = client.post(
        "/auth/signup", json=signup_body("long@example.com", "a" * 73)
    )
    assert response.status_code == 400


def test_login_with_oversized_password_is_rejected_not_500(client):
    client.post("/auth/signup", json=signup_body("login3@example.com"))
    response = client.post(
        "/auth/login", json={"email": "login3@example.com", "password": "a" * 100}
    )
    assert response.status_code == 401


def test_login_with_correct_credentials_returns_token(client):
    client.post("/auth/signup", json=signup_body("login@example.com"))
    response = client.post(
        "/auth/login", json={"email": "login@example.com", "password": "password123"}
    )
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "login@example.com"


def test_login_with_wrong_password_is_rejected(client):
    client.post("/auth/signup", json=signup_body("login2@example.com"))
    response = client.post(
        "/auth/login", json={"email": "login2@example.com", "password": "wrongpassword"}
    )
    assert response.status_code == 401


def test_login_with_unknown_email_is_rejected(client):
    response = client.post(
        "/auth/login", json={"email": "ghost@example.com", "password": "password123"}
    )
    assert response.status_code == 401


def test_me_returns_current_user_when_authenticated(client):
    signup = client.post(
        "/auth/signup", json=signup_body("me@example.com")
    )
    token = signup.json()["access_token"]
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == "me@example.com"


def test_me_without_token_is_unauthorized(client):
    response = client.get("/auth/me")
    assert response.status_code == 401


def test_upload_without_token_is_unauthorized(client):
    response = client.post(
        "/photos",
        files={"file": ("photo.png", io.BytesIO(TINY_PNG), "image/png")},
    )
    assert response.status_code == 401


def test_uploaded_photo_lands_in_the_uploaders_library_only(client):
    owner = client.post(
        "/auth/signup", json=signup_body("owner@example.com")
    ).json()["access_token"]
    other = client.post(
        "/auth/signup", json=signup_body("other@example.com")
    ).json()["access_token"]

    response = client.post(
        "/photos",
        files={"file": ("photo.png", io.BytesIO(TINY_PNG), "image/png")},
        headers={"Authorization": f"Bearer {owner}"},
    )
    assert response.status_code == 201
    photo_id = response.json()["id"]

    owner_library = client.get("/photos", headers={"Authorization": f"Bearer {owner}"}).json()
    other_library = client.get("/photos", headers={"Authorization": f"Bearer {other}"}).json()
    assert [p["id"] for p in owner_library] == [photo_id]
    assert other_library == []


def test_signup_needs_only_email_password_and_the_checkbox(client, no_details):
    response = client.post(
        "/auth/signup", json={"email": "new@example.com", "password": "password123", "adult_and_agrees": True}
    )
    assert response.status_code == 200, response.text
    user = response.json()["user"]
    # Asked later (app.about_you), or a default changed on /account.
    assert (user["gender"], user["birth_date"]) == (None, None)
    assert (user["is_public"], user["email_notifications"]) == (True, True)
    assert user["username"]


@pytest.mark.parametrize("checkbox", [False, None])
def test_signup_refuses_without_the_checkbox(client, checkbox):
    body = {"email": "kid@example.com", "password": "password123"}
    if checkbox is not None:
        body["adult_and_agrees"] = checkbox
    response = client.post("/auth/signup", json=body)
    assert response.status_code == 400
    assert "18 or older" in response.json()["detail"]
    assert client.post(
        "/auth/login", json={"email": "kid@example.com", "password": "password123"}
    ).status_code == 401


def test_signup_ignores_the_fields_it_used_to_ask_for(client, no_details):
    body = signup_body("old@example.com", username="chosen_name", gender="female", birth_date="1990-01-01",
                       is_public=False, email_notifications=False)
    user = client.post("/auth/signup", json=body).json()["user"]
    assert user["username"] != "chosen_name"
    assert (user["gender"], user["birth_date"], user["is_public"], user["email_notifications"]) == (
        None, None, True, True
    )


def _years_ago(years: int) -> date:
    today = date.today()
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # today is Feb 29
        return date(today.year - years, 2, 28)


def _new_token(client) -> str:
    return client.post("/auth/signup", json=signup_body("new@example.com")).json()["access_token"]


def _about_you(client, token, **fields):
    return client.patch("/auth/me", json=fields, headers={"Authorization": f"Bearer {token}"})


def test_about_you_records_gender_and_birth_date(client, no_details):
    response = _about_you(client, _new_token(client), gender="non-binary", birth_date="2000-02-29")
    assert (response.json()["gender"], response.json()["birth_date"]) == ("non-binary", "2000-02-29")


def test_about_you_rejects_unknown_gender(client, no_details):
    assert _about_you(client, _new_token(client), gender="other").status_code == 422


def test_about_you_rejects_anyone_under_18(client, no_details):
    turns_18_tomorrow = (_years_ago(18) + timedelta(days=1)).isoformat()
    assert _about_you(client, _new_token(client), birth_date=turns_18_tomorrow).status_code == 403


def test_about_you_accepts_someone_turning_18_today(client, no_details):
    assert _about_you(client, _new_token(client), birth_date=_years_ago(18).isoformat()).status_code == 200


def test_age_on_counts_whole_years():
    assert age_on(date(2000, 6, 15), date(2018, 6, 14)) == 17
    assert age_on(date(2000, 6, 15), date(2018, 6, 15)) == 18
    assert age_on(date(2000, 2, 29), date(2018, 2, 28)) == 17
    assert age_on(date(2000, 2, 29), date(2018, 3, 1)) == 18
