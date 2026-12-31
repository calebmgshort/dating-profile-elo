import io
from datetime import date
from uuid import uuid4

from PIL import Image


def _tiny_png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1, 1), "red").save(buffer, format="PNG")
    return buffer.getvalue()


# A 1x1 red PNG, used as a stand-in upload file across tests.
TINY_PNG = _tiny_png()


# What the conftest about_you fixture gives every new account, as if it had
# answered "Tell us about you".
DEFAULT_GENDER = "male"
DEFAULT_BIRTH_DATE = date(1995, 6, 15)


def signup_body(email: str, password: str = "password123", **overrides) -> dict:
    """The sign-up form: email, password and the 18+ checkbox. Account
    choices come after, through account()."""
    return {"email": email, "password": password, "adult_and_agrees": True, **overrides}


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def account(client, token: str, **changes) -> dict:
    """Change account settings (PATCH /auth/me): username, is_public,
    email_notifications, as a new user would after signing up."""
    response = client.patch("/auth/me", json=changes, headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()


def signup(client, email: str, password: str = "password123", **changes) -> dict:
    """Sign up, then make any account changes. Returns the signup response
    (token and user), with the user as it is after the changes."""
    response = client.post("/auth/signup", json=signup_body(email, password))
    assert response.status_code == 200, response.text
    body = response.json()
    if changes:
        body["user"] = account(client, body["access_token"], **changes)
    return body


def fresh_token(client, **changes) -> str:
    return signup(client, f"user-{uuid4().hex}@example.com", **changes)["access_token"]


def upload_photo(client, token: str) -> dict:
    response = client.post(
        "/photos",
        files={"file": ("photo.png", io.BytesIO(TINY_PNG), "image/png")},
        headers=auth(token),
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_draft(client, token: str, *, photos: int = 1, **fields) -> dict:
    """A draft that's ready to submit: named, aged, with `photos` new photos."""
    body = {"label": "variant", "display_name": "Sam", "age": 30, **fields}
    response = client.post("/profiles", json=body, headers=auth(token))
    assert response.status_code == 201, response.text
    profile = response.json()
    if photos:
        photo_ids = [upload_photo(client, token)["id"] for _ in range(photos)]
        response = client.put(
            f"/profiles/{profile['id']}/photos",
            json={"photos": [{"photo_id": photo_id} for photo_id in photo_ids]},
            headers=auth(token),
        )
        assert response.status_code == 200, response.text
        profile = response.json()
    return profile


def create_profile(client, *, token: str | None = None, **fields) -> dict:
    """A submitted profile, in the comparison pool. Owned by a throwaway user
    by default, so the client fixture's own user stays a pure voter - never
    blocked from a pair by the "can't vote on your own profile" rule."""
    token = token or fresh_token(client)
    draft = create_draft(client, token, **fields)
    response = client.post(f"/profiles/{draft['id']}/submit", headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()


def win_a_vote(client, profile: dict) -> None:
    """One vote for a submitted profile, over a new opponent. Profiles
    without a vote stay off the leaderboard and hidden from other people."""
    opponent = create_profile(client)
    response = client.post(
        "/comparisons",
        json={"winner_id": profile["id"], "loser_id": opponent["id"]},
        headers=auth(fresh_token(client)),
    )
    assert response.status_code == 200, response.text
