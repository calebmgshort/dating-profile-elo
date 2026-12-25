from datetime import date

import pytest
from sqlmodel import select

from app.models import Comparison, Photo, Profile, User, VoterProfileInformation
from app.storage import PHOTOS_DIR
from tests.helpers import auth, create_draft, create_profile, signup_body, upload_photo


@pytest.fixture(name="client")
def client_fixture(anon_client):
    # These tests manage their own login state.
    return anon_client


def _signup(client, email: str = "leaver@example.com", **fields) -> tuple[str, str]:
    body = client.post("/auth/signup", json=signup_body(email, **fields)).json()
    return body["access_token"], body["user"]["id"]


def _delete(client, token: str, password: str = "password123"):
    return client.request("DELETE", "/auth/me", json={"password": password}, headers=auth(token))


def test_deleted_account_cant_log_in_or_use_old_tokens(client):
    token, _ = _signup(client)
    assert _delete(client, token).status_code == 204

    assert client.get("/auth/me", headers=auth(token)).status_code == 401
    assert client.post(
        "/auth/login", json={"email": "leaver@example.com", "password": "password123"}
    ).status_code == 401


def test_email_is_free_to_sign_up_with_again(client):
    token, old_id = _signup(client)
    _delete(client, token)

    # A new username: the old one is held for a while (test_usernames).
    response = client.post("/auth/signup", json=signup_body("leaver@example.com", username="leaver_again"))
    assert response.status_code == 200
    assert response.json()["user"]["id"] != old_id


def test_deleted_account_lets_go_of_its_username(client, session):
    token, old_id = _signup(client)
    _delete(client, token)

    user = session.get(User, old_id)
    assert user.username is None
    assert user.username_key is None


def test_wrong_password_blocks_deletion(client):
    token, _ = _signup(client)
    assert _delete(client, token, password="wrongpassword").status_code == 403
    assert client.get("/auth/me", headers=auth(token)).status_code == 200


def test_deletion_requires_login(client):
    response = client.request("DELETE", "/auth/me", json={"password": "password123"})
    assert response.status_code == 401


def test_account_keeps_only_gender_and_birth_month(client, session):
    token, user_id = _signup(client)
    user = session.get(User, user_id)
    user.gender, user.birth_date = "female", date(1995, 6, 15)
    session.add(user)
    session.commit()
    _delete(client, token)

    user = session.get(User, user_id)
    assert user.email is None and user.password_hash is None
    assert user.deleted_at is not None
    assert user.gender == "female"
    assert user.birth_date == date(1995, 6, 1)
    assert user.karma == 0


def test_an_account_that_never_gave_its_details_can_be_deleted(client, session):
    token, user_id = _signup(client)
    user = session.get(User, user_id)
    user.gender = None
    user.birth_date = None
    session.add(user)
    session.commit()

    assert _delete(client, token).status_code == 204
    session.refresh(user)
    assert user.deleted_at is not None and user.birth_date is None and user.gender is None


def test_drafts_are_deleted_and_rated_profiles_stripped(client, session):
    token, _ = _signup(client)
    draft = create_draft(client, token)
    rated = create_profile(
        client, token=token, gender="male", age=31, height_cm=183, city="Leeds",
        bio="hello", religion="Buddhist", languages=["Thai"], label="private label",
    )
    _delete(client, token)

    assert session.get(Profile, draft["id"]) is None
    profile = session.get(Profile, rated["id"])
    assert (profile.gender, profile.age, profile.height_cm) == ("male", 31, 183)
    assert (profile.label, profile.display_name, profile.bio) == ("", "", "")
    assert profile.city is None and profile.religion is None and profile.languages == []
    assert profile.status == "deleted"
    assert profile.funding is None


def test_stripped_profiles_leave_the_leaderboard_and_voting_pool(client):
    token, _ = _signup(client)
    rated = create_profile(client, token=token)
    _delete(client, token)

    assert rated["id"] not in [p["id"] for p in client.get("/profiles").json()]
    assert client.get(f"/profiles/{rated['id']}").status_code == 404


def test_photos_and_their_files_are_deleted(client, session):
    token, user_id = _signup(client)
    unused = upload_photo(client, token)
    rated = create_profile(client, token=token)
    photo_ids = [unused["id"], rated["photos"][0]["photo_id"]]
    filenames = [session.get(Photo, photo_id).filename for photo_id in photo_ids]
    _delete(client, token)

    session.expire_all()
    assert session.exec(select(Photo).where(Photo.owner_id == user_id)).all() == []
    assert not any((PHOTOS_DIR / filename).exists() for filename in filenames)
    for photo_id in photo_ids:
        assert client.get(f"/photos/{photo_id}/image").status_code == 404


def test_votes_and_other_ratings_are_untouched(client, session):
    leaver_token, leaver_id = _signup(client)
    voter_token, _ = _signup(client, "stayer@example.com")
    leavers_profile = create_profile(client, token=leaver_token)
    first, second = create_profile(client), create_profile(client)

    for token, winner, loser in [
        (leaver_token, first, second),
        (voter_token, leavers_profile, first),
    ]:
        response = client.post(
            "/comparisons", json={"winner_id": winner["id"], "loser_id": loser["id"]},
            headers=auth(token),
        )
        assert response.status_code == 200
    before = {p["id"]: p["elo"] for p in client.get("/profiles").json()}
    _delete(client, leaver_token)

    session.expire_all()
    assert len(session.exec(select(Comparison)).all()) == 2
    assert session.exec(
        select(VoterProfileInformation).where(VoterProfileInformation.voter_id == leaver_id)
    ).all() == []
    for profile in client.get("/profiles").json():
        assert profile["elo"] == before[profile["id"]]
    assert session.get(Profile, leavers_profile["id"]).elo == before[leavers_profile["id"]]
